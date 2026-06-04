import os
import pickle
import numpy as np

import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import TensorDataset, DataLoader

from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import classification_report, accuracy_score

import onnxruntime as rt

import config


class Greenhouse1DCNN(nn.Module):
    """
    1D-CNN model:
      input : (batch, 4, L)
      output: logits (batch, 3)

    Channel order:
      0 = T
      1 = H
      2 = UV
      3 = VPD
    """

    def __init__(self, num_channels, seq_len, num_classes):
        super().__init__()

        self.features = nn.Sequential(
            nn.Conv1d(num_channels, 16, kernel_size=5, padding=2),
            nn.ReLU(),
            nn.MaxPool1d(kernel_size=2),

            nn.Conv1d(16, 32, kernel_size=5, padding=2),
            nn.ReLU(),
            nn.MaxPool1d(kernel_size=2),

            nn.Conv1d(32, 32, kernel_size=3, padding=1),
            nn.ReLU(),
        )

        reduced_len = seq_len // 4

        self.classifier = nn.Sequential(
            nn.Flatten(),
            nn.Linear(32 * reduced_len, 64),
            nn.ReLU(),
            nn.Linear(64, num_classes),
        )

    def forward(self, x):
        x = self.features(x)
        x = self.classifier(x)
        return x


def load_dataset_npz(path):
    data = np.load(path)
    ts = data["ts"]
    X = data["X"]
    y = data["y"]
    return ts, X, y


def fit_scaler_on_train_windows(X_train):
    N, L, C = X_train.shape

    if C != config.CNN_INPUT_CHANNELS:
        raise ValueError(
            f"Expected {config.CNN_INPUT_CHANNELS} channels, got {C}"
        )

    scaler = StandardScaler()
    scaler.fit(X_train.reshape(N * L, C))

    return scaler


def transform_windows_with_scaler(X, scaler):
    N, L, C = X.shape

    X2 = X.reshape(N * L, C)
    X2s = scaler.transform(X2)

    return X2s.reshape(N, L, C).astype(np.float32)


def windows_to_cnn_features(Xw):
    return np.transpose(Xw, (0, 2, 1)).astype(np.float32)


def compute_class_weights(y_train):
    """
    根据训练集类别数量自动计算 class weights。

    核心思想：
      样本越少的类别，权重越大。
    """
    counts = np.bincount(y_train, minlength=config.NUM_CLASSES).astype(np.float32)
    total = counts.sum()

    weights = total / (config.NUM_CLASSES * counts)

    # 为避免极端情况，做一个轻微裁剪
    weights = np.clip(weights, 0.5, 5.0)

    return weights.astype(np.float32)


def export_onnx_for_stm32(model, seq_len, onnx_path):
    model.eval()
    model_cpu = model.to("cpu")

    dummy = torch.randn(
        1,
        config.CNN_INPUT_CHANNELS,
        seq_len,
        dtype=torch.float32
    )

    opset = 11

    torch.onnx.export(
        model_cpu,
        dummy,
        onnx_path,
        export_params=True,
        opset_version=opset,
        do_constant_folding=True,
        input_names=["input"],
        output_names=["logits"],
    )

    size_kb = os.path.getsize(onnx_path) / 1024.0

    print("[OK] Exported STM32-compatible 1D-CNN ONNX:")
    print(f"     path  = {onnx_path}")
    print(f"     opset = {opset}")
    print(f"     size  = {size_kb:.2f} KB")
    print(f"     input = (1, {config.CNN_INPUT_CHANNELS}, {seq_len})")

    return model_cpu


def softmax_np(x, axis=1):
    x = x - np.max(x, axis=axis, keepdims=True)
    e = np.exp(x)
    return e / np.sum(e, axis=axis, keepdims=True)


def run_onnx_single_by_single(sess, in_name, out_name, X_test_cnn):
    logits_list = []

    for i in range(len(X_test_cnn)):
        x_one = X_test_cnn[i:i + 1].astype(np.float32)
        logits_one = sess.run([out_name], {in_name: x_one})[0]
        logits_list.append(logits_one[0])

    return np.asarray(logits_list, dtype=np.float32)


def main():
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"[Device] Using device: {device}")

    if torch.cuda.is_available():
        print(f"[Device] GPU: {torch.cuda.get_device_name(0)}")

    if not os.path.exists(config.DATASET_NPZ):
        raise FileNotFoundError(
            f"Dataset not found: {config.DATASET_NPZ}. "
            f"Please run make_dataset.py first."
        )

    ts, X, y = load_dataset_npz(config.DATASET_NPZ)

    print("[Data]")
    print(f"  ts = {ts.shape}")
    print(
        f"  X  = {X.shape}  # (N, L, {config.CNN_INPUT_CHANNELS}) "
        f"= [T, H, UV, VPD]"
    )
    print(f"  y  = {y.shape}")
    print(f"  labels = {np.bincount(y, minlength=config.NUM_CLASSES)}")

    if X.shape[1] != config.LOOKBACK_STEPS:
        raise ValueError(
            f"Expected LOOKBACK_STEPS={config.LOOKBACK_STEPS}, "
            f"got {X.shape[1]}"
        )

    if X.shape[2] != config.CNN_INPUT_CHANNELS:
        raise ValueError(
            f"Expected channels={config.CNN_INPUT_CHANNELS}, "
            f"got {X.shape[2]}"
        )

    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y,
        test_size=0.2,
        random_state=config.SEED,
        stratify=y
    )

    print("[Split]")
    print(f"  train labels = {np.bincount(y_train, minlength=config.NUM_CLASSES)}")
    print(f"  test labels  = {np.bincount(y_test, minlength=config.NUM_CLASSES)}")

    scaler = fit_scaler_on_train_windows(X_train)

    with open(config.SCALER_PKL, "wb") as f:
        pickle.dump(scaler, f)

    print(f"[OK] Saved scaler: {config.SCALER_PKL}")
    print(f"[Scaler] mean  = {scaler.mean_}  # [T, H, UV, VPD]")
    print(f"[Scaler] scale = {scaler.scale_}  # [T, H, UV, VPD]")

    X_train_s = transform_windows_with_scaler(X_train, scaler)
    X_test_s = transform_windows_with_scaler(X_test, scaler)

    X_train_cnn = windows_to_cnn_features(X_train_s)
    X_test_cnn = windows_to_cnn_features(X_test_s)

    print("[Info]")
    print(f"  CNN train input = {X_train_cnn.shape}")
    print(f"  CNN test input  = {X_test_cnn.shape}")
    print(
        f"  STM32 ONNX input shape = "
        f"(1, {config.CNN_INPUT_CHANNELS}, {config.LOOKBACK_STEPS})"
    )

    X_train_t = torch.from_numpy(X_train_cnn)
    y_train_t = torch.from_numpy(y_train.astype(np.int64))

    X_test_t = torch.from_numpy(X_test_cnn)
    y_test_t = torch.from_numpy(y_test.astype(np.int64))

    train_loader = DataLoader(
        TensorDataset(X_train_t, y_train_t),
        batch_size=64,
        shuffle=True
    )

    model = Greenhouse1DCNN(
        num_channels=config.CNN_INPUT_CHANNELS,
        seq_len=config.CNN_INPUT_LENGTH,
        num_classes=config.NUM_CLASSES
    ).to(device)

    class_weights_np = compute_class_weights(y_train)
    class_weights_t = torch.tensor(
        class_weights_np,
        dtype=torch.float32,
        device=device
    )

    print("[Class Weights]")
    for i, name in enumerate(config.CLASS_NAMES):
        print(f"  {i} {name:12s}: weight={class_weights_np[i]:.4f}")

    criterion = nn.CrossEntropyLoss(weight=class_weights_t)
    optimizer = optim.Adam(model.parameters(), lr=1e-3)

    model.train()

    for epoch in range(1, 31):
        running_loss = 0.0

        for xb, yb in train_loader:
            xb = xb.to(device)
            yb = yb.to(device)

            optimizer.zero_grad()

            logits = model(xb)
            loss = criterion(logits, yb)

            loss.backward()
            optimizer.step()

            running_loss += loss.item()

        if epoch % 5 == 0 or epoch == 1:
            avg_loss = running_loss / len(train_loader)
            print(f"[Train] epoch={epoch:02d}, weighted_loss={avg_loss:.4f}")

    model.eval()

    with torch.no_grad():
        logits_test = model(X_test_t.to(device)).cpu().numpy()

    pred_test = np.argmax(logits_test, axis=1)
    acc = accuracy_score(y_test, pred_test)

    print(f"\n[Eval] PyTorch 1D-CNN accuracy = {acc:.4f}")
    print(classification_report(
        y_test,
        pred_test,
        target_names=config.CLASS_NAMES
    ))

    model = export_onnx_for_stm32(
        model=model,
        seq_len=config.LOOKBACK_STEPS,
        onnx_path=config.ONNX_MODEL
    )

    sess = rt.InferenceSession(config.ONNX_MODEL)

    in_name = sess.get_inputs()[0].name
    out_name = sess.get_outputs()[0].name

    print("[ONNX]")
    print(f"  input name  = {in_name}")
    print(f"  output name = {out_name}")
    print("  verifying sample-by-sample...")

    logits_onnx = run_onnx_single_by_single(
        sess,
        in_name,
        out_name,
        X_test_cnn
    )

    pred_onnx = np.argmax(logits_onnx, axis=1)

    acc_onnx = accuracy_score(y_test, pred_onnx)
    agree = float(np.mean(pred_onnx == pred_test))

    print(f"[Eval] ONNX accuracy = {acc_onnx:.4f}")
    print(f"[Check] ONNX vs PyTorch agreement = {agree:.4f}")

    probs = softmax_np(logits_onnx[:5], axis=1)

    print("\n[Samples] first 5 ONNX probabilities:")

    for i in range(min(5, len(probs))):
        p = probs[i]
        k = int(np.argmax(p))
        print(f"  #{i}: pred={k}({config.CLASS_NAMES[k]}), p={p}")

    print("\n[OK] Done.")
    print(f"[Next] Import {config.ONNX_MODEL} into STM32 Cube.AI.")


if __name__ == "__main__":
    main()
import os
import pickle
import numpy as np
import matplotlib.pyplot as plt
import onnxruntime as rt

from sklearn.metrics import confusion_matrix, accuracy_score, classification_report

import config


OUT_DIR = "visual_results_uv_vpd"


def ensure_out_dir():
    os.makedirs(OUT_DIR, exist_ok=True)


def load_timeseries_csv(path):
    data = np.genfromtxt(path, delimiter=",", skip_header=1)
    ts = data[:, 0].astype(np.int64)
    X = data[:, 1:1 + config.CNN_INPUT_CHANNELS].astype(np.float32)
    return ts, X


def load_dataset_npz(path):
    data = np.load(path)
    ts = data["ts"]
    X = data["X"]
    y = data["y"]
    return ts, X, y


def load_scaler(path):
    with open(path, "rb") as f:
        return pickle.load(f)


def softmax_np(x, axis=1):
    x = x - np.max(x, axis=axis, keepdims=True)
    e = np.exp(x)
    return e / np.sum(e, axis=axis, keepdims=True)


def transform_windows_with_scaler(X, scaler):
    N, L, C = X.shape
    X2 = X.reshape(N * L, C)
    X2s = scaler.transform(X2)
    return X2s.reshape(N, L, C).astype(np.float32)


def windows_to_cnn_features(Xw):
    return np.transpose(Xw, (0, 2, 1)).astype(np.float32)


def run_onnx_predict(X_cnn):
    sess = rt.InferenceSession(config.ONNX_MODEL)

    in_name = sess.get_inputs()[0].name
    out_name = sess.get_outputs()[0].name

    logits_list = []

    for i in range(len(X_cnn)):
        x_one = X_cnn[i:i + 1].astype(np.float32)
        logits_one = sess.run([out_name], {in_name: x_one})[0]
        logits_list.append(logits_one[0])

    logits = np.asarray(logits_list, dtype=np.float32)
    probs = softmax_np(logits, axis=1)
    pred = np.argmax(probs, axis=1)

    return logits, probs, pred


def plot_timeseries_with_risk(ts, X):
    minutes = (ts - ts[0]) / 60.0

    T = X[:, 0]
    H = X[:, 1]
    UV = X[:, 2]
    VPD = X[:, 3]

    n = min(len(ts), 60 * 60)

    minutes = minutes[:n]
    T = T[:n]
    H = H[:n]
    UV = UV[:n]
    VPD = VPD[:n]

    fig, axes = plt.subplots(4, 1, figsize=(13, 10), sharex=True)

    axes[0].plot(minutes, T, linewidth=1)
    axes[0].axhline(config.T_HIGH_C, linestyle="--", linewidth=1)
    axes[0].set_ylabel("T (°C)")
    axes[0].set_title("Simulated Greenhouse T/H/UV/VPD Time Series with Risk Thresholds")

    axes[1].plot(minutes, H, linewidth=1)
    axes[1].axhline(config.H_HIGH_RH, linestyle="--", linewidth=1)
    axes[1].set_ylabel("H (%RH)")

    axes[2].plot(minutes, UV, linewidth=1)
    axes[2].axhline(config.UV_HIGH_UVI, linestyle="--", linewidth=1)
    axes[2].set_ylabel("UV Index")

    axes[3].plot(minutes, VPD, linewidth=1)
    axes[3].axhline(config.VPD_LOW_KPA, linestyle="--", linewidth=1)
    axes[3].axhline(config.VPD_HIGH_KPA, linestyle="--", linewidth=1)
    axes[3].set_ylabel("VPD (kPa)")
    axes[3].set_xlabel("Time (minutes)")

    for ax in axes:
        ax.grid(True, alpha=0.3)

    fig.tight_layout()

    out_path = os.path.join(OUT_DIR, "01_timeseries_with_uv_vpd_risk.png")
    fig.savefig(out_path, dpi=200)
    plt.close(fig)

    print(f"[OK] Saved {out_path}")


def plot_label_distribution(y):
    counts = np.bincount(y, minlength=config.NUM_CLASSES)

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.bar(config.CLASS_NAMES, counts)
    ax.set_title("Window-Level Label Distribution")
    ax.set_ylabel("Number of Samples")
    ax.grid(axis="y", alpha=0.3)

    for i, v in enumerate(counts):
        ax.text(i, v, str(v), ha="center", va="bottom")

    fig.tight_layout()

    out_path = os.path.join(OUT_DIR, "02_label_distribution.png")
    fig.savefig(out_path, dpi=200)
    plt.close(fig)

    print(f"[OK] Saved {out_path}")


def plot_confusion_matrix(y_true, y_pred):
    cm = confusion_matrix(
        y_true,
        y_pred,
        labels=list(range(config.NUM_CLASSES))
    )

    fig, ax = plt.subplots(figsize=(7, 6))
    im = ax.imshow(cm)

    ax.set_title("Confusion Matrix: 1D-CNN ONNX Model")
    ax.set_xlabel("Predicted Label")
    ax.set_ylabel("True Label")

    ax.set_xticks(range(config.NUM_CLASSES))
    ax.set_yticks(range(config.NUM_CLASSES))
    ax.set_xticklabels(config.CLASS_NAMES, rotation=30, ha="right")
    ax.set_yticklabels(config.CLASS_NAMES)

    for i in range(config.NUM_CLASSES):
        for j in range(config.NUM_CLASSES):
            ax.text(j, i, cm[i, j], ha="center", va="center")

    fig.colorbar(im, ax=ax)
    fig.tight_layout()

    out_path = os.path.join(OUT_DIR, "03_confusion_matrix.png")
    fig.savefig(out_path, dpi=200)
    plt.close(fig)

    print(f"[OK] Saved {out_path}")


def plot_probability_examples(probs, y_true, y_pred):
    selected = []

    for cls in range(config.NUM_CLASSES):
        idx_candidates = np.where(y_pred == cls)[0]

        if len(idx_candidates) > 0:
            best_idx = idx_candidates[np.argmax(probs[idx_candidates, cls])]
            selected.append(best_idx)

    if len(selected) == 0:
        print("[Warning] No probability examples found.")
        return

    fig, axes = plt.subplots(len(selected), 1, figsize=(8, 4 * len(selected)))

    if len(selected) == 1:
        axes = [axes]

    for ax, idx in zip(axes, selected):
        ax.bar(config.CLASS_NAMES, probs[idx])
        ax.set_ylim(0, 1.0)
        ax.set_ylabel("Probability")
        ax.set_title(
            f"Example Prediction: pred={config.CLASS_NAMES[y_pred[idx]]}, "
            f"true={config.CLASS_NAMES[y_true[idx]]}"
        )
        ax.grid(axis="y", alpha=0.3)

        for i, v in enumerate(probs[idx]):
            ax.text(i, v, f"{v:.2f}", ha="center", va="bottom")

    fig.tight_layout()

    out_path = os.path.join(OUT_DIR, "04_probability_examples.png")
    fig.savefig(out_path, dpi=200)
    plt.close(fig)

    print(f"[OK] Saved {out_path}")


def plot_accuracy_summary(acc_onnx):
    labels = ["1D-CNN ONNX Accuracy"]
    values = [acc_onnx * 100]

    fig, ax = plt.subplots(figsize=(6, 5))
    ax.bar(labels, values)
    ax.set_ylim(0, 100)
    ax.set_ylabel("Accuracy (%)")
    ax.set_title("Model Accuracy Summary")
    ax.grid(axis="y", alpha=0.3)

    for i, v in enumerate(values):
        ax.text(i, v, f"{v:.2f}%", ha="center", va="bottom")

    fig.tight_layout()

    out_path = os.path.join(OUT_DIR, "05_1dcnn_onnx_accuracy.png")
    fig.savefig(out_path, dpi=200)
    plt.close(fig)

    print(f"[OK] Saved {out_path}")


def write_metrics_summary(y_true, y_pred, acc):
    out_path = os.path.join(OUT_DIR, "metrics_summary.txt")

    report = classification_report(
        y_true,
        y_pred,
        target_names=config.CLASS_NAMES,
        digits=4
    )

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("Greenhouse UV + VPD AI Model Visualization Summary\n")
        f.write("=" * 60 + "\n\n")
        f.write(f"Sampling period: {config.DT_S} s\n")
        f.write(f"Input window: {config.LOOKBACK_MIN} min\n")
        f.write(f"Prediction horizon: {config.HORIZON_MIN} min\n")
        f.write(f"Input shape: (1, {config.CNN_INPUT_CHANNELS}, {config.LOOKBACK_STEPS})\n")
        f.write("Channels: [T, H, UV, VPD]\n")
        f.write(f"UV high threshold: UVI >= {config.UV_HIGH_UVI}\n")
        f.write(f"VPD low threshold: VPD <= {config.VPD_LOW_KPA} kPa\n")
        f.write(f"VPD high threshold: VPD >= {config.VPD_HIGH_KPA} kPa\n")
        f.write(f"Classes: {config.CLASS_NAMES}\n\n")
        f.write(f"ONNX Accuracy: {acc:.4f}\n\n")
        f.write(report)

    print(f"[OK] Saved {out_path}")


def main():
    ensure_out_dir()

    required_files = [
        config.SIM_TIMESERIES_CSV,
        config.DATASET_NPZ,
        config.SCALER_PKL,
        config.ONNX_MODEL,
    ]

    for f in required_files:
        if not os.path.exists(f):
            raise FileNotFoundError(f"Missing required file: {f}")

    print("[Info] Loading data...")

    ts_raw, X_raw = load_timeseries_csv(config.SIM_TIMESERIES_CSV)
    ts_win, X_win, y = load_dataset_npz(config.DATASET_NPZ)
    scaler = load_scaler(config.SCALER_PKL)

    print("[Info] Creating visualizations...")

    plot_timeseries_with_risk(ts_raw, X_raw)
    plot_label_distribution(y)

    print("[Info] Running ONNX inference...")

    X_s = transform_windows_with_scaler(X_win, scaler)
    X_cnn = windows_to_cnn_features(X_s)

    logits, probs, y_pred = run_onnx_predict(X_cnn)
    acc = accuracy_score(y, y_pred)

    plot_confusion_matrix(y, y_pred)
    plot_probability_examples(probs, y, y_pred)
    plot_accuracy_summary(acc)
    write_metrics_summary(y, y_pred, acc)

    print("\n[OK] All visual results exported.")
    print(f"[Output folder] {OUT_DIR}")


if __name__ == "__main__":
    main()
import os
import json
import time
import pickle
from datetime import datetime

import numpy as np
import onnxruntime as rt
import paho.mqtt.client as mqtt

import config


BROKER = "broker.emqx.io"
PORT = 1883
TOPIC = "greenhouse/stm32/prediction"
DEVICE_ID = "STM32_AI_SIM_UV_VPD_001"

# 可选: "normal", "humid", "dryheat"
SCENARIO = "dryheat"

PLAY_STEPS = 300
PUBLISH_INTERVAL = 2


def load_csv_timeseries(path):
    if not os.path.exists(path):
        raise FileNotFoundError(f"CSV not found: {path}")

    data = np.genfromtxt(path, delimiter=",", skip_header=1)

    ts = data[:, 0].astype(np.int64)
    X = data[:, 1:1 + config.CNN_INPUT_CHANNELS].astype(np.float32)

    return ts, X


def load_scaler(path):
    if not os.path.exists(path):
        raise FileNotFoundError(f"Scaler not found: {path}")

    with open(path, "rb") as f:
        return pickle.load(f)


def softmax_np(x, axis=1):
    x = x - np.max(x, axis=axis, keepdims=True)
    e = np.exp(x)
    return e / np.sum(e, axis=axis, keepdims=True)


def window_to_cnn_input(window_LC):
    x = np.transpose(window_LC, (1, 0))

    x = x.reshape(
        1,
        config.CNN_INPUT_CHANNELS,
        config.LOOKBACK_STEPS
    )

    return x.astype(np.float32)


def predict_one_window(sess, in_name, out_name, window_raw, scaler):
    window_s = scaler.transform(window_raw).astype(np.float32)
    x_in = window_to_cnn_input(window_s)

    logits = sess.run([out_name], {in_name: x_in})[0]
    probs = softmax_np(logits, axis=1)[0]

    pred = int(np.argmax(probs))
    p_max = float(np.max(probs))

    return pred, probs, p_max


def led_from_pred(pred):
    if pred == 0:
        return "GREEN"

    if pred == 1:
        return "YELLOW"

    return "RED"


def actions_from_prediction(pred, p_max, last_sample):
    T = float(last_sample[0])
    H = float(last_sample[1])
    UV = float(last_sample[2])
    VPD = float(last_sample[3])

    fan = 0
    shade = 0
    buzzer = 0

    if pred == 1:
        fan = 1

    elif pred == 2:
        fan = 1
        shade = 1

    if pred != 0 and p_max >= config.P_ALARM:
        buzzer = 1

    # hard safety overrides
    if H >= 88.0 or VPD <= config.VPD_LOW_KPA:
        fan = 1

    if T >= 34.0 or UV >= 10.0 or VPD >= 2.0:
        fan = 1
        shade = 1

    return {
        "LED": led_from_pred(pred),
        "FAN": fan,
        "SHADE": shade,
        "BUZZER": buzzer,
    }


def make_message(ts_value, last_sample, pred, probs, p_max, actions, demo_info):
    T = float(last_sample[0])
    H = float(last_sample[1])
    UV = float(last_sample[2])
    VPD = float(last_sample[3])

    return {
        "device_id": DEVICE_ID,
        "scenario": demo_info["scenario"],
        "scan_start_idx": int(demo_info["start_idx"]),
        "ts": int(ts_value),
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),

        "T": round(T, 2),
        "H": round(H, 2),
        "UV": round(UV, 2),
        "VPD": round(VPD, 3),

        "pred": int(pred),
        "state": config.CLASS_NAMES[pred],

        "p": [
            round(float(probs[0]), 4),
            round(float(probs[1]), 4),
            round(float(probs[2]), 4),
        ],
        "p_max": round(float(p_max), 4),

        "LED": actions["LED"],
        "FAN": actions["FAN"],
        "SHADE": actions["SHADE"],
        "BUZZER": actions["BUZZER"],
    }


def scan_best_windows(X, sess, in_name, out_name, scaler):
    Lb = config.LOOKBACK_STEPS

    best = {
        0: {"end": None, "prob": -1.0},
        1: {"end": None, "prob": -1.0},
        2: {"end": None, "prob": -1.0},
    }

    print("[Scan] Scanning windows to find best demo segments...")

    # 加速：每30秒扫描一次，不再逐秒扫全量窗口
    scan_step = 30

    for end in range(Lb, len(X), scan_step):
        window = X[end - Lb:end, :]

        pred, probs, p_max = predict_one_window(
            sess,
            in_name,
            out_name,
            window,
            scaler
        )

        for cls in range(config.NUM_CLASSES):
            prob_cls = float(probs[cls])

            if prob_cls > best[cls]["prob"]:
                best[cls] = {
                    "end": end,
                    "prob": prob_cls,
                    "pred": pred,
                    "p_max": p_max,
                    "probs": probs.copy(),
                    "last": window[-1].copy(),
                }

    print("\n[Scan result] Best segment for each class:")

    for cls in range(config.NUM_CLASSES):
        item = best[cls]
        last = item["last"]

        print(
            f"  {cls} {config.CLASS_NAMES[cls]:12s} | "
            f"best_prob={item['prob']:.4f} | "
            f"model_pred={item['pred']}({config.CLASS_NAMES[item['pred']]}) | "
            f"p_max={item['p_max']:.4f} | "
            f"end_idx={item['end']} | "
            f"T={last[0]:.2f}, H={last[1]:.2f}, "
            f"UV={last[2]:.2f}, VPD={last[3]:.3f}"
        )

    print("")
    return best


def choose_start_index(best):
    scenario_to_class = {
        "normal": 0,
        "humid": 1,
        "dryheat": 2,
    }

    target_class = scenario_to_class.get(SCENARIO, 0)
    item = best[target_class]

    if item["end"] is None:
        print("[Demo] No valid segment found. Fallback to normal start.")
        return config.LOOKBACK_STEPS, target_class

    start_idx = int(item["end"])

    print(
        f"[Demo] Selected scenario = {SCENARIO} "
        f"({target_class}: {config.CLASS_NAMES[target_class]})"
    )
    print(
        f"[Demo] Playback will start at idx={start_idx}, "
        f"best target probability={item['prob']:.4f}"
    )

    if item["pred"] != target_class:
        print(
            "[Warning] The selected class has the highest available probability, "
            "but the model argmax prediction at that point is still "
            f"{config.CLASS_NAMES[item['pred']]}."
        )

    return start_idx, target_class


def main():
    print("Loading greenhouse 1D-CNN UV + VPD AI model...")

    for path in [
        config.ONNX_MODEL,
        config.SCALER_PKL,
        config.SIM_TIMESERIES_CSV,
    ]:
        if not os.path.exists(path):
            raise FileNotFoundError(f"Missing required file: {path}")

    ts, X = load_csv_timeseries(config.SIM_TIMESERIES_CSV)
    scaler = load_scaler(config.SCALER_PKL)

    sess = rt.InferenceSession(config.ONNX_MODEL)
    in_name = sess.get_inputs()[0].name
    out_name = sess.get_outputs()[0].name

    print("[OK] Model loaded.")
    print(f"[ONNX] input  = {in_name}")
    print(f"[ONNX] output = {out_name}")
    print(
        f"[ONNX] shape  = "
        f"(1, {config.CNN_INPUT_CHANNELS}, {config.LOOKBACK_STEPS})"
    )
    print("[Channels] [T, H, UV, VPD]")

    best = scan_best_windows(X, sess, in_name, out_name, scaler)
    start_idx, target_class = choose_start_index(best)

    client = mqtt.Client(
        client_id=f"python_greenhouse_ai_uv_vpd_simulator_{int(time.time())}"
    )

    print("Connecting to EMQX broker...")
    client.connect(BROKER, PORT, 60)

    print("[OK] Connected.")
    print(f"Publishing to topic: {TOPIC}")

    Lb = config.LOOKBACK_STEPS
    idx = start_idx
    end_idx = min(start_idx + PLAY_STEPS, len(X))

    demo_info = {
        "scenario": SCENARIO,
        "target_class": target_class,
        "start_idx": start_idx,
    }

    try:
        while True:
            if idx >= end_idx or idx >= len(X):
                print("[Demo] Segment finished. Restarting selected segment...")
                idx = start_idx

            window = X[idx - Lb:idx, :]
            last_sample = window[-1]

            pred, probs, p_max = predict_one_window(
                sess,
                in_name,
                out_name,
                window,
                scaler
            )

            actions = actions_from_prediction(pred, p_max, last_sample)

            msg = make_message(
                ts_value=ts[idx - 1],
                last_sample=last_sample,
                pred=pred,
                probs=probs,
                p_max=p_max,
                actions=actions,
                demo_info=demo_info,
            )

            payload = json.dumps(msg, ensure_ascii=False)
            client.publish(TOPIC, payload, qos=0)

            print("Published:", payload)

            idx += 1
            time.sleep(PUBLISH_INTERVAL)

    except KeyboardInterrupt:
        print("\nStopped by user.")
        client.disconnect()


if __name__ == "__main__":
    main()
import os
import json
import pickle
import argparse

import numpy as np
import onnxruntime as rt

import config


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
        scaler = pickle.load(f)

    return scaler


def softmax_np(x, axis=1):
    x = x - np.max(x, axis=axis, keepdims=True)
    e = np.exp(x)
    return e / np.sum(e, axis=axis, keepdims=True)


def standardize_window(window_LC, scaler):
    return scaler.transform(window_LC).astype(np.float32)


def window_to_cnn_input(window_LC):
    """
    Convert:
      (L, 4) = [T, H, UV, VPD]
    to:
      (1, 4, L)
    """
    x = np.transpose(window_LC, (1, 0))

    x = x.reshape(
        1,
        config.CNN_INPUT_CHANNELS,
        config.LOOKBACK_STEPS
    )

    return x.astype(np.float32)


def predict_one_window(sess, in_name, out_name, window_raw, scaler):
    window_s = standardize_window(window_raw, scaler)
    x_in = window_to_cnn_input(window_s)

    logits = sess.run(
        [out_name],
        {in_name: x_in}
    )[0]

    probs = softmax_np(logits, axis=1)[0]

    pred = int(np.argmax(probs))
    p_max = float(np.max(probs))

    return pred, probs, p_max


def idx_to_hhmm(idx, dt_s):
    sec = idx * dt_s
    hh = (sec // 3600) % 24
    mm = (sec % 3600) // 60
    ss = sec % 60
    return f"{hh:02d}:{mm:02d}:{ss:02d}"


def desired_actions_from_pred(pred_class):
    actions = {
        "FAN": "OFF",
        "SHADE": "OFF",
    }

    if pred_class == 1:
        actions["FAN"] = "ON"

    elif pred_class == 2:
        actions["FAN"] = "ON"
        actions["SHADE"] = "ON"

    return actions


def led_from_pred(pred_class):
    if pred_class == 0:
        return "GREEN"

    if pred_class == 1:
        return "YELLOW"

    return "RED"


def apply_hard_overrides(actions, last_sample):
    """
    last_sample:
      [T, H, UV, VPD]
    """
    T = float(last_sample[0])
    H = float(last_sample[1])
    UV = float(last_sample[2])
    VPD = float(last_sample[3])

    if H >= 88.0 or VPD <= config.VPD_LOW_KPA:
        actions["FAN"] = "ON"

    if T >= 34.0 or UV >= 10.0 or VPD >= 2.0:
        actions["FAN"] = "ON"
        actions["SHADE"] = "ON"

    return actions


class HysteresisController:
    def __init__(self, p_on=0.70, p_off=0.55, hold_sec=300):
        self.p_on = p_on
        self.p_off = p_off
        self.hold_sec = hold_sec

        self.fan_on_until = -1
        self.shade_on_until = -1

        self.fan = "OFF"
        self.shade = "OFF"

    def step(self, idx, dt_s, desired, p_max):
        hold_steps = int(self.hold_sec // dt_s)

        if desired["FAN"] == "ON":
            if p_max >= self.p_on:
                self.fan = "ON"
                self.fan_on_until = max(
                    self.fan_on_until,
                    idx + hold_steps
                )
        else:
            if idx >= self.fan_on_until and p_max <= self.p_off:
                self.fan = "OFF"

        if desired["SHADE"] == "ON":
            if p_max >= self.p_on:
                self.shade = "ON"
                self.shade_on_until = max(
                    self.shade_on_until,
                    idx + hold_steps
                )
        else:
            if idx >= self.shade_on_until:
                self.shade = "OFF"

        return {
            "FAN": self.fan,
            "SHADE": self.shade,
        }


def actions_to_int(actions):
    return {
        "FAN": 1 if actions["FAN"] == "ON" else 0,
        "SHADE": 1 if actions["SHADE"] == "ON" else 0,
        "BUZZER": 1 if actions["BUZZER"] == "ON" else 0,
    }


def make_message(ts_value, last_sample, pred, probs, p_max, actions):
    T = float(last_sample[0])
    H = float(last_sample[1])
    UV = float(last_sample[2])
    VPD = float(last_sample[3])

    ints = actions_to_int(actions)

    return {
        "ts": int(ts_value),

        "T": round(T, 2),
        "H": round(H, 2),
        "UV": round(UV, 2),
        "VPD": round(VPD, 3),

        "pred": int(pred),
        "state": config.CLASS_NAMES[pred],

        "p": [
            float(probs[0]),
            float(probs[1]),
            float(probs[2]),
        ],

        "p_max": float(p_max),

        "LED": actions["LED"],
        "FAN": ints["FAN"],
        "SHADE": ints["SHADE"],
        "BUZZER": ints["BUZZER"],
    }


def run_replay_mode(ts, X, sess, in_name, out_name, scaler, step_sec=5):
    Lb = config.LOOKBACK_STEPS

    controller = HysteresisController()

    print("\n===== 1D-CNN UV + VPD Replay Demo =====")
    print(f"Sampling rate: {1 / config.DT_S:.1f} Hz")
    print(f"Window size  : {config.LOOKBACK_STEPS}")
    print(f"Predict next : {config.HORIZON_STEPS * config.DT_S} sec")
    print("Channels     : [T, H, UV, VPD]")
    print("")

    prev_key = None

    for end in range(Lb, len(X), step_sec):
        idx = end - 1
        window = X[end - Lb:end]
        last = window[-1]

        pred, probs, p_max = predict_one_window(
            sess,
            in_name,
            out_name,
            window,
            scaler
        )

        desired = desired_actions_from_pred(pred)

        core = controller.step(
            idx=idx,
            dt_s=config.DT_S,
            desired=desired,
            p_max=p_max
        )

        actions = {
            "LED": led_from_pred(pred),
            "FAN": core["FAN"],
            "SHADE": core["SHADE"],
            "BUZZER": (
                "ON"
                if pred != 0 and p_max >= config.P_ALARM
                else "OFF"
            ),
        }

        actions = apply_hard_overrides(actions, last)

        msg = make_message(
            ts[idx],
            last,
            pred,
            probs,
            p_max,
            actions
        )

        key = (
            pred,
            actions["FAN"],
            actions["SHADE"],
            actions["BUZZER"]
        )

        if key != prev_key:
            hhmm = idx_to_hhmm(idx, config.DT_S)

            print(
                f"[{hhmm}] "
                f"state={msg['state']:12s} "
                f"p_max={msg['p_max']:.3f} "
                f"T={msg['T']:.1f} "
                f"H={msg['H']:.1f} "
                f"UV={msg['UV']:.1f} "
                f"VPD={msg['VPD']:.3f} "
                f"actions={actions}"
            )

            print(json.dumps(msg, ensure_ascii=False))
            print("")

            prev_key = key


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--step-sec",
        type=int,
        default=5
    )

    args = parser.parse_args()

    required_files = [
        config.ONNX_MODEL,
        config.SCALER_PKL,
        config.SIM_TIMESERIES_CSV,
    ]

    for path in required_files:
        if not os.path.exists(path):
            raise FileNotFoundError(
                f"Missing required file: {path}"
            )

    ts, X = load_csv_timeseries(config.SIM_TIMESERIES_CSV)
    scaler = load_scaler(config.SCALER_PKL)

    sess = rt.InferenceSession(config.ONNX_MODEL)

    in_name = sess.get_inputs()[0].name
    out_name = sess.get_outputs()[0].name

    print("[ONNX]")
    print(f"  input  = {in_name}")
    print(f"  output = {out_name}")
    print(
        f"  shape  = "
        f"(1, {config.CNN_INPUT_CHANNELS}, {config.LOOKBACK_STEPS})"
    )
    print(f"  model  = {config.ONNX_MODEL}")

    run_replay_mode(
        ts,
        X,
        sess,
        in_name,
        out_name,
        scaler,
        step_sec=args.step_sec
    )


if __name__ == "__main__":
    main()
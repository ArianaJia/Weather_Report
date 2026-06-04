import os
import pickle
import numpy as np

import config


def main():
    if not os.path.exists(config.SCALER_PKL):
        raise FileNotFoundError(
            f"Scaler not found: {config.SCALER_PKL}. "
            f"Run train_greenhouse_model.py first."
        )

    with open(config.SCALER_PKL, "rb") as f:
        scaler = pickle.load(f)

    mean = np.asarray(scaler.mean_, dtype=np.float32).reshape(-1)
    scale = np.asarray(scaler.scale_, dtype=np.float32).reshape(-1)

    if mean.shape[0] != config.CNN_INPUT_CHANNELS or scale.shape[0] != config.CNN_INPUT_CHANNELS:
        raise ValueError(
            f"Expected {config.CNN_INPUT_CHANNELS}-channel scaler for [T, H, UV, VPD], "
            f"got mean={mean.shape}, scale={scale.shape}"
        )

    out_path = "scaler_params.h"

    def c_array(name, arr):
        values = ", ".join([f"{v:.9f}f" for v in arr])
        return f"static const float {name}[{config.CNN_INPUT_CHANNELS}] = {{ {values} }};"

    content = []

    content.append("#pragma once")
    content.append("")
    content.append("// Auto-generated from greenhouse_scaler_1hz_uv_vpd.pkl")
    content.append("// Project version: 1Hz + 5min window + 1D-CNN + UV Index + VPD")
    content.append("// Channel order: [T, H, UV, VPD]")
    content.append("// Standardization: x = (x - mean) / scale")
    content.append("")
    content.append(f"#define GH_LOOKBACK_STEPS {config.LOOKBACK_STEPS}")
    content.append(f"#define GH_INPUT_CHANNELS {config.CNN_INPUT_CHANNELS}")
    content.append("")
    content.append(c_array("GH_SCALER_MEAN", mean))
    content.append(c_array("GH_SCALER_SCALE", scale))
    content.append("")
    content.append("static inline void gh_standardize_4(float x[4]) {")
    content.append("  x[0] = (x[0] - GH_SCALER_MEAN[0]) / GH_SCALER_SCALE[0];  // T")
    content.append("  x[1] = (x[1] - GH_SCALER_MEAN[1]) / GH_SCALER_SCALE[1];  // H")
    content.append("  x[2] = (x[2] - GH_SCALER_MEAN[2]) / GH_SCALER_SCALE[2];  // UV")
    content.append("  x[3] = (x[3] - GH_SCALER_MEAN[3]) / GH_SCALER_SCALE[3];  // VPD")
    content.append("}")
    content.append("")
    content.append("// For STM32 1D-CNN input layout:")
    content.append("// PyTorch/ONNX input shape: (1, 4, 300)")
    content.append("// Recommended flattened buffer order:")
    content.append("// input[0 * L + t] = standardized T[t]")
    content.append("// input[1 * L + t] = standardized H[t]")
    content.append("// input[2 * L + t] = standardized UV[t]")
    content.append("// input[3 * L + t] = standardized VPD[t]")
    content.append("")
    content.append("static inline void gh_fill_cnn_input(")
    content.append("    float input[GH_INPUT_CHANNELS * GH_LOOKBACK_STEPS],")
    content.append("    const float window[GH_LOOKBACK_STEPS][4]) {")
    content.append("")
    content.append("  for (int t = 0; t < GH_LOOKBACK_STEPS; ++t) {")
    content.append("    float x[4] = { window[t][0], window[t][1], window[t][2], window[t][3] };")
    content.append("    gh_standardize_4(x);")
    content.append("")
    content.append("    input[0 * GH_LOOKBACK_STEPS + t] = x[0];")
    content.append("    input[1 * GH_LOOKBACK_STEPS + t] = x[1];")
    content.append("    input[2 * GH_LOOKBACK_STEPS + t] = x[2];")
    content.append("    input[3 * GH_LOOKBACK_STEPS + t] = x[3];")
    content.append("  }")
    content.append("}")
    content.append("")

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(content))

    print(f"[OK] Wrote: {out_path}")
    print("[Mean ]", mean, "  # [T, H, UV, VPD]")
    print("[Scale]", scale, "  # [T, H, UV, VPD]")
    print(f"[Info ] LOOKBACK_STEPS={config.LOOKBACK_STEPS}")
    print(f"[Info ] CNN input layout=(1, {config.CNN_INPUT_CHANNELS}, {config.LOOKBACK_STEPS})")


if __name__ == "__main__":
    main()
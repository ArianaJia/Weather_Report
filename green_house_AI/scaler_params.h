#pragma once

// Auto-generated from greenhouse_scaler_1hz_uv_vpd.pkl
// Project version: 1Hz + 5min window + 1D-CNN + UV Index + VPD
// Channel order: [T, H, UV, VPD]
// Standardization: x = (x - mean) / scale

#define GH_LOOKBACK_STEPS 300
#define GH_INPUT_CHANNELS 4

static const float GH_SCALER_MEAN[4] = { 28.437673569f, 67.960540771f, 2.288921595f, 1.598174572f };
static const float GH_SCALER_SCALE[4] = { 9.116671562f, 12.045269012f, 3.076922178f, 1.191377401f };

static inline void gh_standardize_4(float x[4]) {
  x[0] = (x[0] - GH_SCALER_MEAN[0]) / GH_SCALER_SCALE[0];  // T
  x[1] = (x[1] - GH_SCALER_MEAN[1]) / GH_SCALER_SCALE[1];  // H
  x[2] = (x[2] - GH_SCALER_MEAN[2]) / GH_SCALER_SCALE[2];  // UV
  x[3] = (x[3] - GH_SCALER_MEAN[3]) / GH_SCALER_SCALE[3];  // VPD
}

// For STM32 1D-CNN input layout:
// PyTorch/ONNX input shape: (1, 4, 300)
// Recommended flattened buffer order:
// input[0 * L + t] = standardized T[t]
// input[1 * L + t] = standardized H[t]
// input[2 * L + t] = standardized UV[t]
// input[3 * L + t] = standardized VPD[t]

static inline void gh_fill_cnn_input(
    float input[GH_INPUT_CHANNELS * GH_LOOKBACK_STEPS],
    const float window[GH_LOOKBACK_STEPS][4]) {

  for (int t = 0; t < GH_LOOKBACK_STEPS; ++t) {
    float x[4] = { window[t][0], window[t][1], window[t][2], window[t][3] };
    gh_standardize_4(x);

    input[0 * GH_LOOKBACK_STEPS + t] = x[0];
    input[1 * GH_LOOKBACK_STEPS + t] = x[1];
    input[2 * GH_LOOKBACK_STEPS + t] = x[2];
    input[3 * GH_LOOKBACK_STEPS + t] = x[3];
  }
}

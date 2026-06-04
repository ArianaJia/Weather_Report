"""
项目统一配置（v4：1Hz + 5min窗口 + 1D-CNN + UV Index + VPD）
- 采样：每秒 1 点
- 输入：过去 5min 的 T/H/UV/VPD 时序窗口
- 预测：未来 5min 的状态（3类）
- 模型：1D-CNN，输入形状为 (batch, 4, 300)
"""

# ========== 时间参数 ==========
DT_S = 1
LOOKBACK_MIN = 5
HORIZON_MIN = 5

LOOKBACK_STEPS = LOOKBACK_MIN * 60 // DT_S
HORIZON_STEPS = HORIZON_MIN * 60 // DT_S

# ========== 类别定义 ==========
# 0 = Optimal
# 1 = HumidRisk：低VPD / 高湿 / 病害风险
# 2 = DryHeatRisk：高VPD / 高温 / 强UV / 干热胁迫风险
CLASS_NAMES = ["Optimal", "HumidRisk", "DryHeatRisk"]
NUM_CLASSES = len(CLASS_NAMES)

# ========== 基础风险阈值 ==========
T_HIGH_C = 31.0
H_HIGH_RH = 80.0

# UV Index 国际常见分级：
# 0-2 Low
# 3-5 Moderate
# 6-7 High
# 8-10 Very High
# 11+ Extreme
UV_HIGH_UVI = 8.0
UV_EXTREME_UVI = 11.0

# ========== VPD 风险阈值 ==========
# 单位：kPa
# VPD偏低：空气过湿，蒸腾不足，霉菌/病害风险升高
# VPD适中：多数温室作物相对舒适
# VPD偏高：空气过干，蒸腾过强，干热胁迫风险升高
VPD_LOW_KPA = 0.40
VPD_OPT_LOW_KPA = 0.80
VPD_OPT_HIGH_KPA = 1.20
VPD_HIGH_KPA = 1.50

# 持续风险判定比例：
# 未来5分钟窗口中，超过一定比例的点处于风险区间，才判定为风险
RISK_FRACTION = 0.40

# ========== 推理后的报警策略 ==========
P_ALARM = 0.80

# ========== 模拟数据范围 ==========
T_RANGE_C = (18.0, 38.0)
H_RANGE_RH = (35.0, 98.0)
UV_RANGE_UVI = (0.0, 12.0)
VPD_RANGE_KPA = (0.0, 4.0)

# ========== 复现性 ==========
SEED = 42

# ========== 文件名约定 ==========
SIM_TIMESERIES_CSV = "sim_timeseries_7d_1hz_uv_vpd.csv"
DATASET_NPZ = "dataset_7d_L300_H300_uv_vpd.npz"
SCALER_PKL = "greenhouse_scaler_1hz_uv_vpd.pkl"
ONNX_MODEL = "greenhouse_1dcnn_uv_vpd_model.onnx"

# ========== 1D-CNN 输入约定 ==========
# PyTorch Conv1d 输入格式：(batch, channels, length)
# channel 0 = T
# channel 1 = H
# channel 2 = UV
# channel 3 = VPD
CNN_INPUT_CHANNELS = 4
CNN_INPUT_LENGTH = LOOKBACK_STEPS
CNN_INPUT_SHAPE = (1, CNN_INPUT_CHANNELS, CNN_INPUT_LENGTH)
import numpy as np
import matplotlib.pyplot as plt

import config


def _clip(x, lo, hi):
    return np.clip(x, lo, hi)


def compute_vpd_kpa(T_c, RH_percent):
    """
    根据温度和相对湿度计算 VPD。
    T_c: 摄氏度
    RH_percent: 相对湿度 %
    return: VPD, kPa
    """
    T_c = np.asarray(T_c, dtype=np.float32)
    RH_percent = np.asarray(RH_percent, dtype=np.float32)

    svp = 0.6108 * np.exp((17.27 * T_c) / (T_c + 237.3))
    avp = svp * (RH_percent / 100.0)
    vpd = svp - avp

    return vpd.astype(np.float32)


def generate_greenhouse_timeseries(days=7, dt_s=1, seed=42):
    rng = np.random.default_rng(seed)

    steps_per_day = int(24 * 3600 // dt_s)
    n_steps = int(days * steps_per_day)

    ts = np.arange(n_steps, dtype=np.int64) * dt_s
    minute_of_day = (np.arange(n_steps) % steps_per_day) * (dt_s / 60.0)
    day_frac = minute_of_day / (24 * 60)

    # ========== 1. UV / solar cycle ==========
    sunrise_min = 6 * 60
    sunset_min = 18 * 60

    is_day = (minute_of_day >= sunrise_min) & (minute_of_day <= sunset_min)

    day_pos = np.zeros(n_steps, dtype=np.float32)
    day_pos[is_day] = (
        (minute_of_day[is_day] - sunrise_min)
        / (sunset_min - sunrise_min)
    )

    UV_clear = np.zeros(n_steps, dtype=np.float32)
    UV_clear[is_day] = 9.5 * np.sin(np.pi * day_pos[is_day])

    daily_cloud = np.clip(
        rng.normal(0.85, 0.18, size=days),
        0.45,
        1.15
    )
    cloud_factor = np.repeat(daily_cloud, steps_per_day)[:n_steps]

    UV = UV_clear * cloud_factor

    # ========== 2. Temperature with thermal inertia ==========
    T_out_base = 23.0
    T_daily_amp = 5.5
    T_out = T_out_base + T_daily_amp * np.sin(2 * np.pi * (day_frac - 0.25))

    T = np.zeros(n_steps, dtype=np.float32)
    T[0] = 22.0

    thermal_gain = 0.020
    cooling_rate = 0.0015

    for i in range(1, n_steps):
        solar_heating = thermal_gain * UV[i]
        cooling = cooling_rate * (T[i - 1] - T_out[i])
        noise = rng.normal(0.0, 0.015)

        T[i] = T[i - 1] + solar_heating - cooling + noise

    # ========== 3. Humidity coupled with temperature and UV ==========
    H = np.zeros(n_steps, dtype=np.float32)
    H[0] = 70.0

    for i in range(1, n_steps):
        # night humidity rises; strong UV and high temp reduce RH
        night_gain = 0.010 if not is_day[i] else -0.002
        temp_effect = -0.018 * max(T[i] - T[i - 1], -0.2)
        uv_effect = -0.003 * UV[i]
        restore = 0.0015 * (68.0 - H[i - 1])
        noise = rng.normal(0.0, 0.045)

        H[i] = H[i - 1] + night_gain + temp_effect + uv_effect + restore + noise

    # ========== 4. Weather / greenhouse events ==========
    def add_cloud_patch(day_idx):
        start_min = rng.integers(8 * 60, 17 * 60)
        duration_min = int(rng.integers(5, 25))

        start = day_idx * steps_per_day + int(start_min * 60 // dt_s)
        end = min(start + int(duration_min * 60 // dt_s), (day_idx + 1) * steps_per_day)

        mult = rng.uniform(0.35, 0.75)
        UV[start:end] *= mult

        # cloud causes mild cooling and humidity rise
        T[start:end] -= rng.uniform(0.3, 1.2)
        H[start:end] += rng.uniform(1.0, 3.5)

    def add_dryheat_event(day_idx):
        start_min = rng.integers(10 * 60, 16 * 60)
        duration_min = int(rng.integers(8, 25))

        start = day_idx * steps_per_day + int(start_min * 60 // dt_s)
        end = min(start + int(duration_min * 60 // dt_s), (day_idx + 1) * steps_per_day)

        ramp = np.linspace(0, rng.uniform(2.0, 5.0), end - start)
        T[start:end] += ramp

        UV[start:end] += rng.uniform(1.0, 3.5)
        H[start:end] -= rng.uniform(3.0, 8.0)

    def add_humid_event(day_idx):
        if rng.random() < 0.5:
            start_min = rng.integers(4 * 60, 9 * 60)
        else:
            start_min = rng.integers(17 * 60, 23 * 60)

        duration_min = int(rng.integers(15, 60))

        start = day_idx * steps_per_day + int(start_min * 60 // dt_s)
        end = min(start + int(duration_min * 60 // dt_s), (day_idx + 1) * steps_per_day)

        H[start:end] += rng.uniform(8.0, 20.0)
        UV[start:end] *= rng.uniform(0.55, 0.85)

        # humid event often happens with weak cooling
        T[start:end] -= rng.uniform(0.2, 1.0)

    for d in range(days):
        for _ in range(int(rng.integers(6, 12))):
            add_cloud_patch(d)

        for _ in range(int(rng.integers(3, 6))):
            add_dryheat_event(d)

        for _ in range(int(rng.integers(4, 8))):
            add_humid_event(d)

    # ========== 5. Sensor-like noise ==========
    T += rng.normal(0.0, 0.10, size=n_steps)
    H += rng.normal(0.0, 0.45, size=n_steps)

    UV_noise = np.zeros(n_steps, dtype=np.float32)
    UV_noise[is_day] = rng.normal(0.0, 0.22, size=is_day.sum())
    UV_noise[~is_day] = rng.normal(0.0, 0.02, size=(~is_day).sum())
    UV += UV_noise

    # ========== 6. Clip and compute VPD ==========
    T = _clip(T, *config.T_RANGE_C)
    H = _clip(H, *config.H_RANGE_RH)
    UV = _clip(UV, *config.UV_RANGE_UVI)

    VPD = compute_vpd_kpa(T, H)
    VPD = _clip(VPD, *config.VPD_RANGE_KPA)

    X = np.column_stack([
        T.astype(np.float32),
        H.astype(np.float32),
        UV.astype(np.float32),
        VPD.astype(np.float32),
    ])

    return ts, X


def save_csv(path, ts, X):
    header = "ts,T,H,UV,VPD"
    data = np.column_stack([ts, X])

    np.savetxt(
        path,
        data,
        delimiter=",",
        header=header,
        comments="",
        fmt="%.6f"
    )

    print(f"[OK] Saved CSV: {path} (rows={len(ts)})")


def quick_plot(path_png, ts, X, dt_s=1, minutes_to_plot=60):
    n = min(len(ts), int(minutes_to_plot * 60 // dt_s))

    t_min = (ts[:n] - ts[0]) / 60.0

    T = X[:n, 0]
    H = X[:n, 1]
    UV = X[:n, 2]
    VPD = X[:n, 3]

    fig, axes = plt.subplots(4, 1, figsize=(12, 10), sharex=True)

    axes[0].plot(t_min, T, lw=1)
    axes[0].axhline(config.T_HIGH_C, linestyle="--", linewidth=1)
    axes[0].set_ylabel("T (°C)")
    axes[0].grid(True, alpha=0.3)

    axes[1].plot(t_min, H, lw=1)
    axes[1].axhline(config.H_HIGH_RH, linestyle="--", linewidth=1)
    axes[1].set_ylabel("H (%RH)")
    axes[1].grid(True, alpha=0.3)

    axes[2].plot(t_min, UV, lw=1)
    axes[2].axhline(config.UV_HIGH_UVI, linestyle="--", linewidth=1)
    axes[2].set_ylabel("UV Index")
    axes[2].grid(True, alpha=0.3)

    axes[3].plot(t_min, VPD, lw=1)
    axes[3].axhline(config.VPD_LOW_KPA, linestyle="--", linewidth=1)
    axes[3].axhline(config.VPD_HIGH_KPA, linestyle="--", linewidth=1)
    axes[3].set_ylabel("VPD (kPa)")
    axes[3].set_xlabel("time (minutes)")
    axes[3].grid(True, alpha=0.3)

    fig.suptitle(
        f"Simulated greenhouse T/H/UV/VPD timeseries "
        f"first {minutes_to_plot} minutes"
    )

    fig.tight_layout()
    fig.savefig(path_png, dpi=150)
    plt.close(fig)

    print(f"[OK] Saved plot: {path_png}")


def label_from_future_window(future_window):
    """
    future_window: (H, 4) = [T, H, UV, VPD]

    更真实的农业风险规则：
    - DryHeatRisk:
        未来窗口中，高VPD比例较高，并伴随高温或强UV
    - HumidRisk:
        未来窗口中，低VPD或高湿比例较高
    - Optimal:
        其他情况
    """
    T = future_window[:, 0]
    H = future_window[:, 1]
    UV = future_window[:, 2]
    VPD = future_window[:, 3]

    dry_fraction = np.mean(
        (VPD >= config.VPD_HIGH_KPA)
        & ((T >= config.T_HIGH_C) | (UV >= config.UV_HIGH_UVI))
    )

    humid_fraction = np.mean(
        (VPD <= config.VPD_LOW_KPA)
        | (H >= config.H_HIGH_RH)
    )

    if dry_fraction >= config.RISK_FRACTION:
        return 2

    if humid_fraction >= config.RISK_FRACTION:
        return 1

    return 0


def make_future_labels(ts, X):
    H = config.HORIZON_STEPS
    n = len(X)

    n_valid = n - H - 1

    if n_valid <= 0:
        raise ValueError("Timeseries too short for labeling with given horizon")

    y = np.zeros(n_valid, dtype=np.int64)

    for t in range(n_valid):
        future = X[t + 1:t + H + 1]
        y[t] = label_from_future_window(future)

    return ts[:n_valid], X[:n_valid], y


def build_windows_from_timeseries(ts, X, y):
    L = config.LOOKBACK_STEPS
    n = len(y)

    if n < L:
        raise ValueError("Not enough labeled points to build windows")

    n_samples = n - (L - 1)

    X_win = np.zeros((n_samples, L, config.CNN_INPUT_CHANNELS), dtype=np.float32)
    y_win = np.zeros((n_samples,), dtype=np.int64)
    ts_win = np.zeros((n_samples,), dtype=np.int64)

    out_i = 0

    for t in range(L - 1, n):
        X_win[out_i] = X[t - L + 1:t + 1]
        y_win[out_i] = y[t]
        ts_win[out_i] = ts[t]
        out_i += 1

    return ts_win, X_win, y_win


def save_npz(path, ts_win, X_win, y_win):
    np.savez_compressed(
        path,
        ts=ts_win,
        X=X_win,
        y=y_win
    )

    print(f"[OK] Saved NPZ: {path}")
    print(f"     ts: {ts_win.shape}")
    print(f"     X : {X_win.shape}")
    print(f"     y : {y_win.shape}")


def main():
    ts, X = generate_greenhouse_timeseries(
        days=7,
        dt_s=config.DT_S,
        seed=config.SEED,
    )

    T = X[:, 0]
    H = X[:, 1]
    UV = X[:, 2]
    VPD = X[:, 3]

    print("[Stats] T  : min/max/mean =", float(T.min()), float(T.max()), float(T.mean()))
    print("[Stats] H  : min/max/mean =", float(H.min()), float(H.max()), float(H.mean()))
    print("[Stats] UV : min/max/mean =", float(UV.min()), float(UV.max()), float(UV.mean()))
    print("[Stats] VPD: min/max/mean =", float(VPD.min()), float(VPD.max()), float(VPD.mean()))

    ts_l, X_l, y = make_future_labels(ts, X)

    counts = np.bincount(y, minlength=config.NUM_CLASSES)
    total = int(counts.sum())

    print("\n[Label stats] future-5min states, point-level:")
    for k, name in enumerate(config.CLASS_NAMES):
        pct = 100.0 * counts[k] / total
        print(f"  {k} {name:12s}: {counts[k]:7d} ({pct:5.1f}%)")

    ts_win, X_win, y_win = build_windows_from_timeseries(ts_l, X_l, y)

    counts_w = np.bincount(y_win, minlength=config.NUM_CLASSES)
    total_w = int(counts_w.sum())

    print("\n[Window label stats]:")
    for k, name in enumerate(config.CLASS_NAMES):
        pct = 100.0 * counts_w[k] / total_w
        print(f"  {k} {name:12s}: {counts_w[k]:7d} ({pct:5.1f}%)")

    save_csv(config.SIM_TIMESERIES_CSV, ts, X)

    quick_plot(
        "sim_timeseries_preview_1hz_uv_vpd.png",
        ts,
        X,
        dt_s=config.DT_S,
        minutes_to_plot=60
    )

    save_npz(config.DATASET_NPZ, ts_win, X_win, y_win)


if __name__ == "__main__":
    main()
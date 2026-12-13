"""Deterministic threshold anomaly baseline; not a protection controller."""


def detect_anomalies(cell_voltage_imbalance_v: float, temperature_c: float, current_a: float, *, max_imbalance_v: float = 0.05, min_temperature_c: float = -10.0, max_temperature_c: float = 55.0, max_current_a: float = 1000.0, temperature_rate_c_per_min: float = 0.0) -> list[str]:
    flags = []
    if cell_voltage_imbalance_v > max_imbalance_v:
        flags.append("cell_voltage_imbalance")
    if not min_temperature_c <= temperature_c <= max_temperature_c:
        flags.append("temperature_out_of_range")
    if temperature_c >= max_temperature_c - 5.0 or temperature_rate_c_per_min >= 1.0:
        flags.append("thermal_runaway_risk_warning")
    if abs(current_a) > max_current_a:
        flags.append("current_outlier")
    return flags

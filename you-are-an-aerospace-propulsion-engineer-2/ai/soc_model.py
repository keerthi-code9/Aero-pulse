"""Baseline battery SOC prediction helpers."""

from __future__ import annotations

from battery.soc_estimator import SOCState
from battery.chemistry import CellProfile


def coulomb_count_soc(current_a, dt_s, capacity_ah, initial_soc=1.0):
    """Return an SOC trajectory using signed current (positive discharges)."""
    state = SOCState(float(initial_soc), correction_gain=0.0)
    return [state.update(float(i), float(dt), float(capacity_ah), _PROFILE_NO_OCV) for i, dt in zip(current_a, dt_s)]


class _NoCorrectionProfile:
    # SOCState only consults the voltage curve when a measured voltage is supplied.
    voltage_soc_curve = ((0.0, 0.0), (1.0, 1.0))


_PROFILE_NO_OCV = _NoCorrectionProfile()


def predict_soc_from_ocv(voltage_v: float, profile: CellProfile) -> float:
    """Baseline OCV interpolation, intended for relaxed voltage only."""
    import numpy as np
    return float(np.interp(voltage_v, [v for _, v in profile.voltage_soc_curve], [s for s, _ in profile.voltage_soc_curve]))

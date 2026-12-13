"""Passive top-cell balancing model with explicit dissipative loss."""

from __future__ import annotations


def passive_balance(cell_socs: list[float], dt_s: float, capacity_ah: float, threshold_v: float, current_a: float, voltage_span_v: float) -> tuple[list[float], float, float]:
    """Bleed high cells above threshold; return adjusted SOCs, current and loss."""
    if len(cell_socs) < 2 or capacity_ah <= 0:
        return cell_socs, 0.0, 0.0
    spread = max(cell_socs) - min(cell_socs)
    voltage_spread = spread * voltage_span_v
    if voltage_spread <= threshold_v:
        return cell_socs, 0.0, 0.0
    highest = max(cell_socs)
    # Passive bleed current is capped at the configured balancing current by caller.
    bleed_ah = current_a * dt_s / 3600.0
    balanced = [max(0.0, s - bleed_ah / capacity_ah) if s >= highest - 1e-9 else s for s in cell_socs]
    return balanced, current_a, current_a * voltage_spread * dt_s

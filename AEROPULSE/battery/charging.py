"""Simple CC, CV and CC-CV charging current envelopes."""

from __future__ import annotations


def charging_current_a(mode: str, requested_current_a: float, pack_voltage_v: float, max_voltage_v: float, max_current_a: float) -> float:
    """Return safe charging current magnitude for the selected charger mode."""
    mode = mode.upper().replace("-", "")
    if mode not in {"CC", "CV", "CCCV"}:
        raise ValueError("Charging mode must be CC, CV or CC-CV")
    current = min(max(requested_current_a, 0.0), max_current_a)
    if mode == "CC":
        return current
    # CV taper proxy: proportional reduction as pack approaches voltage ceiling.
    taper = min(max((max_voltage_v - pack_voltage_v) / max(0.02 * max_voltage_v, 1e-9), 0.0), 1.0)
    return current * taper if mode in {"CV", "CCCV"} else current

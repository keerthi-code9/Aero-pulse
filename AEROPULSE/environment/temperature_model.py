"""Temperature-dependent battery and electronics limitations."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TemperatureEffects:
    battery_ambient_c: float
    battery_power_factor: float
    battery_capacity_factor: float
    battery_charge_factor: float
    thermal_warning: bool


def temperature_effects(ambient_temperature_c: float) -> TemperatureEffects:
    """Return conceptual generic-battery temperature effects.

    The battery-aware BMS uses its own chemistry-specific temperature model.
    This helper is used only for the legacy generic battery path so that
    environmental effects are not double-counted.
    """

    if ambient_temperature_c < 0.0:
        cold_severity = min(1.0, (-ambient_temperature_c) / 30.0)
        power_factor = 1.0 - 0.55 * cold_severity
        capacity_factor = 1.0 - 0.35 * cold_severity
        charge_factor = 1.0 - 0.80 * cold_severity
    elif ambient_temperature_c > 45.0:
        hot_severity = min(1.0, (ambient_temperature_c - 45.0) / 25.0)
        power_factor = 1.0 - 0.35 * hot_severity
        capacity_factor = 1.0 - 0.15 * hot_severity
        charge_factor = 1.0 - 0.25 * hot_severity
    else:
        power_factor = 1.0
        capacity_factor = 1.0
        charge_factor = 1.0

    return TemperatureEffects(
        battery_ambient_c=ambient_temperature_c,
        battery_power_factor=max(0.0, power_factor),
        battery_capacity_factor=max(0.0, capacity_factor),
        battery_charge_factor=max(0.0, charge_factor),
        thermal_warning=ambient_temperature_c > 45.0,
    )

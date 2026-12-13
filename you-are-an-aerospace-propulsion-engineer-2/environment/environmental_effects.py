"""Combine environmental effects with transparent model limitations."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List

from environment.altitude_model import standard_atmosphere
from environment.environment_models import EnvironmentConditions
from environment.icing_model import icing_effects
from environment.temperature_model import temperature_effects


@dataclass(frozen=True)
class EnvironmentalEffects:
    """Normalized factors applied by the mission simulator."""

    battery_ambient_temperature_c: float
    battery_power_factor: float
    battery_capacity_factor: float
    battery_charge_factor: float
    propeller_effectiveness_factor: float
    propulsion_demand_multiplier: float
    air_density_ratio: float
    limitations: List[str]


def evaluate_environment(environment: EnvironmentConditions) -> EnvironmentalEffects:
    """Combine temperature, altitude and icing effects."""

    temperature = temperature_effects(environment.ambient_temperature_c)
    altitude = standard_atmosphere(environment.altitude_m)
    icing = icing_effects(environment.icing_severity)

    density_factor = min(max(altitude.density_ratio, 0.50), 1.0)
    propeller_factor = density_factor * icing.propeller_effectiveness_factor
    demand_multiplier = icing.aerodynamic_drag_factor

    limitations = [
        "Battery-aware BMS uses the existing chemistry-specific temperature model.",
        "Generic battery temperature effects are conceptual and not supplier data.",
        "Altitude uses a simplified standard-atmosphere density estimate.",
        "No turbine altitude performance map is available.",
        "Icing is a conceptual propeller/drag penalty, not accretion or stall physics.",
    ]
    if environment.pressure_pa is not None:
        limitations.append("Configured pressure is recorded but the current density model uses altitude.")

    return EnvironmentalEffects(
        battery_ambient_temperature_c=temperature.battery_ambient_c,
        battery_power_factor=temperature.battery_power_factor,
        battery_capacity_factor=temperature.battery_capacity_factor,
        battery_charge_factor=temperature.battery_charge_factor,
        propeller_effectiveness_factor=max(0.0, propeller_factor),
        propulsion_demand_multiplier=max(1.0, demand_multiplier),
        air_density_ratio=altitude.density_ratio,
        limitations=limitations,
    )

"""Simplified standard-atmosphere and altitude effects."""

from __future__ import annotations

from dataclasses import dataclass
from math import pow


@dataclass(frozen=True)
class AltitudeEffects:
    temperature_c: float
    pressure_pa: float
    air_density_kg_m3: float
    density_ratio: float


def standard_atmosphere(altitude_m: float) -> AltitudeEffects:
    """Return a troposphere-only standard-atmosphere estimate.

    This is a conceptual density estimate, not a validated aircraft
    aerodynamic model. It is suitable only for scaling propeller effectiveness.
    """

    h = max(0.0, float(altitude_m))
    temperature_k = max(216.65, 288.15 - 0.0065 * h)
    pressure_pa = 101325.0 * pow(temperature_k / 288.15, 5.2561)
    density = pressure_pa / (287.05 * temperature_k)
    sea_level_density = 101325.0 / (287.05 * 288.15)
    return AltitudeEffects(
        temperature_c=temperature_k - 273.15,
        pressure_pa=pressure_pa,
        air_density_kg_m3=density,
        density_ratio=density / sea_level_density,
    )

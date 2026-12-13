"""Configurable environmental conditions and scenario presets."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class EnvironmentConditions:
    """Environmental inputs for a conceptual mission study."""

    ambient_temperature_c: float = 25.0
    altitude_m: float = 0.0
    pressure_pa: float | None = None
    relative_humidity: float = 0.50
    icing_severity: float = 0.0
    scenario: str = "standard"

    def __post_init__(self) -> None:
        if not -100.0 <= self.ambient_temperature_c <= 100.0:
            raise ValueError("ambient_temperature_c must be in [-100, 100] C")
        if self.altitude_m < 0.0:
            raise ValueError("altitude_m cannot be negative")
        if self.pressure_pa is not None and self.pressure_pa <= 0:
            raise ValueError("pressure_pa must be positive")
        if not 0.0 <= self.relative_humidity <= 1.0:
            raise ValueError("relative_humidity must be in [0, 1]")
        if not 0.0 <= self.icing_severity <= 1.0:
            raise ValueError("icing_severity must be in [0, 1]")


ENVIRONMENT_PRESETS: Dict[str, EnvironmentConditions] = {
    "standard": EnvironmentConditions(scenario="standard"),
    "cold_weather": EnvironmentConditions(
        ambient_temperature_c=-20.0,
        altitude_m=0.0,
        scenario="cold_weather",
    ),
    "hot_weather": EnvironmentConditions(
        ambient_temperature_c=50.0,
        altitude_m=0.0,
        scenario="hot_weather",
    ),
    "high_altitude": EnvironmentConditions(
        ambient_temperature_c=5.0,
        altitude_m=3000.0,
        scenario="high_altitude",
    ),
    "icing": EnvironmentConditions(
        ambient_temperature_c=-5.0,
        altitude_m=1000.0,
        relative_humidity=0.95,
        icing_severity=0.60,
        scenario="icing",
    ),
    "combined": EnvironmentConditions(
        ambient_temperature_c=-10.0,
        altitude_m=2500.0,
        relative_humidity=0.90,
        icing_severity=0.40,
        scenario="combined",
    ),
}


def environment_from_scenario(scenario: str) -> EnvironmentConditions:
    """Return a preset environment without mutating the preset."""

    try:
        return ENVIRONMENT_PRESETS[scenario]
    except KeyError as exc:
        choices = ", ".join(sorted(ENVIRONMENT_PRESETS))
        raise ValueError(f"Unknown environment scenario {scenario!r}; choose {choices}") from exc

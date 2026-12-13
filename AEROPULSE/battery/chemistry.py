"""Representative, configurable cell assumptions for conceptual studies.

Profiles are engineering placeholders based on broad commercial-cell ranges;
they are not guaranteed datasheets. Replace them with supplier data before
design release. Voltage curves and ageing coefficients are deliberately simple.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CellProfile:
    name: str
    chemistry: str
    format: str
    nominal_voltage_v: float
    max_charge_voltage_v: float
    min_discharge_voltage_v: float
    capacity_ah: float
    mass_kg: float
    specific_energy_wh_kg: float
    specific_power_w_kg: float
    resistance_ohm: float
    charge_efficiency: float
    discharge_efficiency: float
    max_charge_current_a: float
    max_discharge_current_a: float
    max_pulse_discharge_current_a: float
    min_temperature_c: float
    max_temperature_c: float
    reference_cycle_life: int
    reference_dod: float
    voltage_soc_curve: tuple[tuple[float, float], ...]
    resistance_temp_coefficient_per_c: float = 0.012
    capacity_temp_coefficient_per_c: float = 0.004
    ageing_temp_coefficient_per_c: float = 0.025

    def __post_init__(self) -> None:
        numeric_positive = ("nominal_voltage_v", "max_charge_voltage_v", "min_discharge_voltage_v", "capacity_ah", "mass_kg", "specific_energy_wh_kg", "specific_power_w_kg", "resistance_ohm", "max_charge_current_a", "max_discharge_current_a", "max_pulse_discharge_current_a", "reference_cycle_life")
        for field in numeric_positive:
            if getattr(self, field) <= 0:
                raise ValueError(f"{field} must be positive")
        if not (0 < self.min_discharge_voltage_v < self.nominal_voltage_v < self.max_charge_voltage_v):
            raise ValueError("Cell voltages must satisfy min < nominal < max")
        if not (0 < self.charge_efficiency <= 1 and 0 < self.discharge_efficiency <= 1):
            raise ValueError("Charge and discharge efficiencies must be in (0, 1]")
        if not self.min_temperature_c < self.max_temperature_c:
            raise ValueError("Temperature limits are inverted")
        if tuple(sorted(self.voltage_soc_curve)) != self.voltage_soc_curve:
            raise ValueError("Voltage/SOC curve must be ordered by SOC")
        if self.voltage_soc_curve[0][0] != 0 or self.voltage_soc_curve[-1][0] != 1:
            raise ValueError("Voltage/SOC curve must cover SOC 0 through 1")


_NMC_CURVE = ((0.0, 3.00), (0.1, 3.45), (0.2, 3.58), (0.5, 3.72), (0.8, 3.95), (0.9, 4.08), (1.0, 4.20))
_LFP_CURVE = ((0.0, 2.50), (0.1, 3.15), (0.2, 3.25), (0.5, 3.30), (0.8, 3.34), (0.9, 3.40), (1.0, 3.65))
_LIPO_CURVE = ((0.0, 3.00), (0.1, 3.45), (0.2, 3.58), (0.5, 3.72), (0.8, 3.95), (0.9, 4.08), (1.0, 4.20))

CELL_PROFILES: dict[str, CellProfile] = {
    "NMC_18650": CellProfile("NMC 18650 3.0Ah representative", "NMC", "18650", 3.6, 4.2, 2.8, 3.0, 0.048, 225, 650, 0.025, .98, .98, 1.5, 10, 15, -20, 60, 800, .80, _NMC_CURVE),
    "NMC_21700": CellProfile("NMC 21700 5.0Ah representative", "NMC", "21700", 3.6, 4.2, 2.8, 5.0, 0.070, 257, 900, 0.018, .98, .98, 2.5, 15, 35, -20, 60, 800, .80, _NMC_CURVE),
    "LFP_PRISMATIC": CellProfile("LFP prismatic 20Ah representative", "LFP", "prismatic", 3.2, 3.65, 2.5, 20.0, 0.320, 200, 400, 0.003, .98, .98, 10, 40, 80, -10, 55, 2500, .80, _LFP_CURVE),
    "LIPO_POUCH": CellProfile("LiPo pouch 10Ah representative", "LiPo", "pouch", 3.7, 4.2, 3.0, 10.0, 0.150, 247, 1800, 0.004, .97, .97, 5, 100, 200, 0, 50, 500, .80, _LIPO_CURVE),
}


def get_cell_profile(profile_id: str) -> CellProfile:
    """Return a known profile or raise a useful configuration error."""
    try:
        return CELL_PROFILES[profile_id]
    except KeyError as exc:
        raise ValueError(f"Unknown cell profile {profile_id!r}; choose from {', '.join(CELL_PROFILES)}") from exc


def cell_voltage_v(profile: CellProfile, soc: float) -> float:
    """Interpolate the representative open-circuit voltage curve."""
    x = min(max(float(soc), 0.0), 1.0)
    points = profile.voltage_soc_curve
    for (s0, v0), (s1, v1) in zip(points, points[1:]):
        if x <= s1:
            return v0 + (v1 - v0) * (x - s0) / (s1 - s0)
    return points[-1][1]

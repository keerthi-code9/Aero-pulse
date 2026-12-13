"""Series/parallel pack sizing and validation."""

from __future__ import annotations

from dataclasses import dataclass, replace
import math

from battery.chemistry import CellProfile, get_cell_profile


@dataclass(frozen=True)
class BatteryPackConfig:
    profile_id: str = "NMC_21700"
    series_cells: int = 28
    parallel_cells: int = 48
    enclosure_fraction: float = 0.08
    busbar_fraction: float = 0.01
    wiring_fraction: float = 0.02
    insulation_fraction: float = 0.02
    bms_fraction: float = 0.02
    max_pack_current_a: float | None = None
    max_discharge_c_rate: float = 3.0
    max_charge_c_rate: float = 1.0
    balancing_threshold_v: float = 0.015
    balancing_current_a: float = 0.05
    thermal_capacity_j_per_k: float = 120000.0
    thermal_resistance_k_per_w: float = 0.08
    cooling_power_w: float = 0.0
    ambient_temperature_c: float = 25.0
    short_circuit_fault: bool = False
    charging_mode: str = "CC-CV"
    initial_soh: float = 1.0
    initial_resistance_growth: float | None = None
    cell_spec_overrides: tuple[tuple[str, float], ...] = ()

    def __post_init__(self) -> None:
        if self.series_cells < 1 or self.parallel_cells < 1:
            raise ValueError("Series and parallel cell counts must be positive integers")
        for name in ("enclosure_fraction", "busbar_fraction", "wiring_fraction", "insulation_fraction", "bms_fraction"):
            if not 0 <= getattr(self, name) <= 1:
                raise ValueError(f"{name} must be between 0 and 1")
        if self.max_discharge_c_rate <= 0 or self.max_charge_c_rate <= 0:
            raise ValueError("Charge/discharge C-rates must be positive")
        if self.max_pack_current_a is not None and self.max_pack_current_a <= 0:
            raise ValueError("max_pack_current_a must be positive when specified")
        if self.balancing_threshold_v <= 0 or self.balancing_current_a <= 0:
            raise ValueError("Balancing threshold and current must be positive")
        if self.charging_mode.upper().replace("-", "") not in {"CC", "CV", "CCCV"}:
            raise ValueError("charging_mode must be CC, CV or CC-CV")
        if not 0 < self.initial_soh <= 1:
            raise ValueError("initial_soh must be in (0, 1]")
        if self.initial_resistance_growth is not None and self.initial_resistance_growth < 0:
            raise ValueError("initial_resistance_growth cannot be negative")
        if self.thermal_capacity_j_per_k <= 0 or self.thermal_resistance_k_per_w <= 0:
            raise ValueError("Thermal capacity and resistance must be positive")
        get_cell_profile(self.profile_id)
        allowed = {"nominal_voltage_v", "max_charge_voltage_v", "min_discharge_voltage_v", "capacity_ah", "mass_kg", "specific_energy_wh_kg", "specific_power_w_kg", "resistance_ohm", "charge_efficiency", "discharge_efficiency", "max_charge_current_a", "max_discharge_current_a", "max_pulse_discharge_current_a", "min_temperature_c", "max_temperature_c", "reference_cycle_life", "reference_dod", "resistance_temp_coefficient_per_c", "capacity_temp_coefficient_per_c", "ageing_temp_coefficient_per_c"}
        for key, value in self.cell_spec_overrides:
            if key not in allowed or not math.isfinite(float(value)):
                raise ValueError(f"Unsupported or non-finite cell profile override: {key!r}")


@dataclass(frozen=True)
class BatteryPackSummary:
    profile: CellProfile
    series_cells: int
    parallel_cells: int
    cell_count: int
    nominal_voltage_v: float
    max_voltage_v: float
    min_voltage_v: float
    capacity_ah: float
    energy_wh: float
    cell_mass_kg: float
    pack_mass_kg: float
    max_charge_current_a: float
    max_discharge_current_a: float
    max_pulse_current_a: float
    max_discharge_power_w: float

    @property
    def configuration(self) -> str:
        return f"{self.series_cells}S{self.parallel_cells}P"


def size_pack(config: BatteryPackConfig) -> BatteryPackSummary:
    """Calculate pack metrics from cell data and explicit mass allowances."""
    cell = replace(get_cell_profile(config.profile_id), **dict(config.cell_spec_overrides)) if config.cell_spec_overrides else get_cell_profile(config.profile_id)
    count = config.series_cells * config.parallel_cells
    capacity = config.parallel_cells * cell.capacity_ah
    cell_mass = count * cell.mass_kg
    pack_mass = cell_mass * (1 + config.enclosure_fraction + config.busbar_fraction + config.wiring_fraction + config.insulation_fraction + config.bms_fraction)
    max_discharge = config.parallel_cells * min(cell.max_discharge_current_a, config.max_discharge_c_rate * cell.capacity_ah)
    specific_power_current = count * cell.mass_kg * cell.specific_power_w_kg / max(config.series_cells * cell.nominal_voltage_v, 1e-9)
    max_discharge = min(max_discharge, specific_power_current)
    max_charge = config.parallel_cells * min(cell.max_charge_current_a, config.max_charge_c_rate * cell.capacity_ah)
    pulse = config.parallel_cells * cell.max_pulse_discharge_current_a
    return BatteryPackSummary(
        profile=cell, series_cells=config.series_cells, parallel_cells=config.parallel_cells,
        cell_count=count,
        nominal_voltage_v=config.series_cells * cell.nominal_voltage_v,
        max_voltage_v=config.series_cells * cell.max_charge_voltage_v,
        min_voltage_v=config.series_cells * cell.min_discharge_voltage_v,
        capacity_ah=capacity,
        energy_wh=config.series_cells * cell.nominal_voltage_v * capacity,
        cell_mass_kg=cell_mass, pack_mass_kg=pack_mass,
        max_charge_current_a=max_charge, max_discharge_current_a=max_discharge,
        max_pulse_current_a=pulse,
        max_discharge_power_w=min(config.series_cells * cell.nominal_voltage_v * max_discharge, count * cell.mass_kg * cell.specific_power_w_kg),
    )

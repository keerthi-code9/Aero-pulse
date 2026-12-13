"""Lumped first-order battery thermal model; not CFD or cell-level validation."""

from __future__ import annotations

from dataclasses import dataclass

from battery.chemistry import CellProfile


@dataclass
class ThermalState:
    temperature_c: float = 25.0


def resistance_at_temperature(cell: CellProfile, temperature_c: float) -> float:
    exponent = -cell.resistance_temp_coefficient_per_c * (temperature_c - 25.0)
    return cell.resistance_ohm * min(max(1.0 + exponent, 0.25), 3.0)


def thermal_step(state: ThermalState, current_a: float, cell: CellProfile, pack_parallel: int, config, dt_s: float) -> float:
    """Update lumped pack temperature using I²R heat and ambient cooling."""
    if dt_s <= 0:
        raise ValueError("dt_s must be positive")
    cell_current = abs(current_a) / pack_parallel
    generated_heat_w = cell_current**2 * resistance_at_temperature(cell, state.temperature_c) * (config.series_cells * config.parallel_cells)
    active_cooling_w = min(max(config.cooling_power_w, 0.0), generated_heat_w) if state.temperature_c > config.ambient_temperature_c else 0.0
    heat_w = generated_heat_w - active_cooling_w
    heat_w -= (state.temperature_c - config.ambient_temperature_c) / config.thermal_resistance_k_per_w
    state.temperature_c += heat_w * dt_s / config.thermal_capacity_j_per_k
    return state.temperature_c

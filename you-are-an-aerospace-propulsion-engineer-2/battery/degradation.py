"""Configurable empirical battery ageing surrogate."""

from __future__ import annotations

from dataclasses import dataclass

from battery.chemistry import CellProfile


@dataclass
class AgeingState:
    capacity_fade: float = 0.0
    resistance_growth: float = 0.0
    throughput_ah: float = 0.0
    elapsed_hours: float = 0.0

    @property
    def soh(self) -> float:
        return max(0.0, 1.0 - self.capacity_fade)


def update_ageing(state: AgeingState, current_a: float, dt_s: float, capacity_ah: float, dod: float, temperature_c: float, profile: CellProfile) -> AgeingState:
    """Accumulate throughput/cycle and calendar fade with transparent scaling."""
    if dt_s <= 0 or capacity_ah <= 0:
        raise ValueError("dt_s and capacity_ah must be positive")
    d_ah = abs(current_a) * dt_s / 3600.0
    state.throughput_ah += d_ah
    state.elapsed_hours += dt_s / 3600.0
    thermal_factor = 2.0 ** ((temperature_c - 25.0) / 10.0)
    cycle_increment = d_ah / (2.0 * capacity_ah * profile.reference_cycle_life)
    cycle_increment *= max(dod, 0.05) ** 1.2 * thermal_factor
    calendar_increment = (dt_s / (3600.0 * 24.0 * 365.0)) * 0.02 * thermal_factor
    state.capacity_fade = min(state.capacity_fade + cycle_increment + calendar_increment, 0.95)
    state.resistance_growth = min(state.resistance_growth + 1.5 * cycle_increment + 0.5 * calendar_increment, 4.0)
    return state


def estimated_cycle_life(profile: CellProfile, dod: float, temperature_c: float) -> float:
    thermal_factor = 2.0 ** ((temperature_c - 25.0) / 10.0)
    return profile.reference_cycle_life / max(dod, 0.05) ** 1.2 / thermal_factor

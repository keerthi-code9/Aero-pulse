"""Transparent coulomb-counting and OCV correction estimator."""

from __future__ import annotations

from dataclasses import dataclass

from battery.chemistry import CellProfile, cell_voltage_v


@dataclass
class SOCState:
    estimate: float = 1.0
    correction_gain: float = 0.05

    def update(self, current_a: float, dt_s: float, capacity_ah: float, profile: CellProfile, measured_voltage_v: float | None = None, charge_efficiency: float = 1.0, discharge_efficiency: float = 1.0) -> float:
        """Positive current discharges; voltage correction uses pack voltage."""
        if capacity_ah <= 0 or dt_s < 0:
            raise ValueError("capacity_ah must be positive and dt_s nonnegative")
        if not (0 < charge_efficiency <= 1 and 0 < discharge_efficiency <= 1):
            raise ValueError("Charge and discharge efficiencies must be in (0, 1]")
        eta = discharge_efficiency if current_a >= 0 else charge_efficiency
        self.estimate -= current_a * dt_s / (3600.0 * capacity_ah * eta)
        if measured_voltage_v is not None:
            per_cell = measured_voltage_v  # caller supplies a cell voltage
            curve = profile.voltage_soc_curve
            volts = [point[1] for point in curve]
            socs = [point[0] for point in curve]
            ocv_soc = float(__import__("numpy").interp(per_cell, volts, socs))
            self.estimate += self.correction_gain * (ocv_soc - self.estimate)
        self.estimate = min(max(self.estimate, 0.0), 1.0)
        return self.estimate

"""Parametric subsystem models for the HAL Aerothon hybrid UAV study.

Units are kW, kWh, kg, seconds, and fractions unless noted otherwise.

Default values follow the conceptual design document:
- Given/literature baseline data from Section 5.1: 60 kW turbine, 65 kW
  generator, 120 kW motor, 65 kW battery peak power, 1000 kg MTOW,
  200 kg fixed payload.
- Adjustable Section 5.2 assumptions: turbine SFC 0.35-0.45 kg/kWh,
  generator efficiency 92-95%, motor+inverter efficiency 90-94%,
  battery specific energy 200-260 Wh/kg, battery round-trip efficiency
  94-96%, and DC bus/wiring losses 1-2%.

The functions are deliberately map-like and side-effect free so that a HAL
engineer can replace the simple curve fits with test-derived maps later.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Mapping, Optional, Sequence, Tuple

import numpy as np


EPS = 1e-9


@dataclass(frozen=True)
class MotorConfig:
    """Configuration for one propulsion motor and its propeller."""

    motor_id: str = "M1"
    rated_power_kw: float = 120.0
    peak_power_kw: float = 120.0
    efficiency: Optional[float] = None
    max_rpm: float = 6000.0
    mass_kg: Optional[float] = None
    propeller_diameter_m: Optional[float] = None
    propeller_pitch_m: Optional[float] = None
    propeller_blade_count: int = 2

    def __post_init__(self) -> None:
        if not self.motor_id.strip():
            raise ValueError("motor_id must not be empty")
        if self.rated_power_kw <= 0.0:
            raise ValueError("rated_power_kw must be positive")
        if self.peak_power_kw < self.rated_power_kw - EPS:
            raise ValueError("peak_power_kw must be at least rated_power_kw")
        if self.efficiency is not None and not (0.0 < self.efficiency <= 1.0):
            raise ValueError("efficiency must be in the interval (0, 1]")
        if self.max_rpm <= 0.0:
            raise ValueError("max_rpm must be positive")
        if self.mass_kg is not None and self.mass_kg <= 0.0:
            raise ValueError("mass_kg must be positive")
        for name, value in (
            ("propeller_diameter_m", self.propeller_diameter_m),
            ("propeller_pitch_m", self.propeller_pitch_m),
        ):
            if value is not None and value <= 0.0:
                raise ValueError(f"{name} must be positive")
        if self.propeller_blade_count < 1:
            raise ValueError("propeller_blade_count must be at least 1")


@dataclass(frozen=True)
class ModelAssumptions:
    """Adjustable conceptual-level modeling assumptions.

    The numerical ranges are literature/design-team assumptions in Section 5.2
    of the PDR, not immutable requirements. Sensitivity studies should vary
    these values before any detailed-design conclusion is drawn.
    """

    sfc_ref_kg_per_kwh: float = 0.39
    sfc_part_load_k1: float = 0.32
    generator_eta_peak: float = 0.94
    generator_eta_min: float = 0.82
    generator_rolloff: float = 0.09
    motor_inv_eta_peak: float = 0.92
    motor_inv_eta_min: float = 0.82
    motor_inv_rolloff: float = 0.08
    battery_roundtrip_eta: float = 0.95
    bus_loss_frac: float = 0.015
    battery_specific_energy_wh_per_kg: float = 230.0
    fuel_lhv_kwh_per_kg: float = 11.9

    # Conceptual mass model assumptions.
    turbine_specific_power_kw_per_kg: float = 2.0
    generator_specific_power_kw_per_kg: float = 4.0
    motor_specific_power_kw_per_kg: float = 5.0
    battery_power_specific_kw_per_kg: float = 2.5
    power_electronics_specific_kw_per_kg: float = 8.0
    fixed_propulsion_accessory_mass_kg: float = 20.0

    # Battery degradation surrogate coefficients.
    degradation_dod_exponent: float = 1.35
    degradation_crate_exponent: float = 1.15
    degradation_scale: float = 1.0


@dataclass(frozen=True)
class HardwareConfig:
    """Candidate hardware design.

    Motor rating is fixed at 120 kW by the given baseline because the request
    keeps the motor outside the optimization variables. Other ratings are
    design variables in ``optimize.py``.
    """

    turbine_rating_kw: float = 60.0
    generator_rating_kw: float = 65.0
    motor_rating_kw: float = 120.0
    motors: Tuple[MotorConfig, ...] = ()
    battery_capacity_kwh: float = 24.0
    battery_peak_power_kw: float = 65.0
    fuel_mass_kg: float = 80.0

    def __post_init__(self) -> None:
        if not self.motors:
            object.__setattr__(
                self,
                "motors",
                (
                    MotorConfig(
                        motor_id="M1",
                        rated_power_kw=self.motor_rating_kw,
                        peak_power_kw=self.motor_rating_kw,
                    ),
                ),
            )
        else:
            object.__setattr__(
                self,
                "motor_rating_kw",
                float(sum(motor.rated_power_kw for motor in self.motors)),
            )

    @property
    def motor_count(self) -> int:
        return len(self.motors)

    @property
    def installed_motor_peak_power_kw(self) -> float:
        return float(sum(motor.peak_power_kw for motor in self.motors))


def clamp(value: float, low: float, high: float) -> float:
    return float(min(max(value, low), high))


def turbine_sfc_kg_per_kwh(power_kw: float, rated_kw: float, assumptions: ModelAssumptions) -> float:
    """Return turbine SFC for shaft power.

    Uses the requested conceptual equation:
    ``SFC(P) = SFC_ref * (1 + k1 * (1 - P/P_rated)^2)``.
    ``SFC_ref`` is an adjustable Section 5.2 assumption representative of
    small turboshaft/APU-derived units.
    """

    if power_kw <= EPS or rated_kw <= EPS:
        return 0.0
    part_load = clamp(power_kw / rated_kw, 0.05, 1.25)
    return assumptions.sfc_ref_kg_per_kwh * (
        1.0 + assumptions.sfc_part_load_k1 * (1.0 - part_load) ** 2
    )


def quadratic_efficiency(
    power_kw: float,
    rated_kw: float,
    eta_peak: float,
    eta_min: float,
    rolloff: float,
) -> float:
    """Generic quadratic roll-off around rated power."""

    if power_kw <= EPS or rated_kw <= EPS:
        return eta_min
    part_load = clamp(power_kw / rated_kw, 0.0, 1.25)
    eta = eta_peak - rolloff * (1.0 - part_load) ** 2
    return clamp(eta, eta_min, eta_peak)


def generator_efficiency(power_kw: float, rated_kw: float, assumptions: ModelAssumptions) -> float:
    """Permanent-magnet generator efficiency, default 92-95% near rating."""

    return quadratic_efficiency(
        power_kw,
        rated_kw,
        assumptions.generator_eta_peak,
        assumptions.generator_eta_min,
        assumptions.generator_rolloff,
    )


def motor_inverter_efficiency(power_kw: float, rated_kw: float, assumptions: ModelAssumptions) -> float:
    """Combined PMSM + SiC inverter efficiency, default 90-94%."""

    return quadratic_efficiency(
        power_kw,
        rated_kw,
        assumptions.motor_inv_eta_peak,
        assumptions.motor_inv_eta_min,
        assumptions.motor_inv_rolloff,
    )


@dataclass(frozen=True)
class MotorPowerState:
    motor_id: str
    rated_power_kw: float
    peak_power_kw: float
    efficiency: float
    mechanical_output_kw: float
    electrical_input_kw: float
    efficiency_loss_kw: float
    status: str
    available_peak_power_kw: float


@dataclass(frozen=True)
class PropulsionPowerAllocation:
    demand_kw: float
    motor_states: Tuple[MotorPowerState, ...]
    combined_output_kw: float
    total_electrical_input_kw: float
    combined_efficiency: float
    installed_rated_power_kw: float
    installed_peak_power_kw: float
    demand_satisfied: bool
    limit_exceeded: bool
    available_peak_power_kw: Dict[str, float]


def motor_efficiency(
    motor: MotorConfig,
    mechanical_output_kw: float,
    assumptions: ModelAssumptions,
    efficiency_override: Optional[float] = None,
) -> float:
    """Return a motor-specific efficiency, using the baseline curve by default."""

    if efficiency_override is not None:
        return float(efficiency_override)
    if motor.efficiency is not None:
        return float(motor.efficiency)
    return motor_inverter_efficiency(
        mechanical_output_kw,
        motor.rated_power_kw,
        assumptions,
    )


def distribute_propulsion_power(
    demand_kw: float,
    motors: Sequence[MotorConfig],
    assumptions: ModelAssumptions,
    available_peak_power_kw: Mapping[str, float] | None = None,
    efficiency_overrides: Mapping[str, float] | None = None,
) -> PropulsionPowerAllocation:
    """Distribute demand equally, respecting individual peak-power limits."""

    if not motors:
        raise ValueError("at least one motor is required")
    demand_kw = max(float(demand_kw), 0.0)
    outputs = [0.0] * len(motors)
    remaining = demand_kw
    available = list(range(len(motors)))
    available_peaks = {
        motor.motor_id: max(
            0.0,
            min(
                motor.peak_power_kw,
                float(
                    (available_peak_power_kw or {}).get(
                        motor.motor_id,
                        motor.peak_power_kw,
                    )
                ),
            ),
        )
        for motor in motors
    }

    while remaining > EPS and available:
        share = remaining / len(available)
        capped = [
            index
            for index in available
            if available_peaks[motors[index].motor_id] < share - EPS
        ]
        if not capped:
            for index in available:
                outputs[index] = share
            remaining = 0.0
            break
        for index in capped:
            outputs[index] = available_peaks[motors[index].motor_id]
            remaining -= outputs[index]
            available.remove(index)

    if remaining > EPS:
        for index in available:
            outputs[index] += remaining / len(available)
        remaining = 0.0

    states = []
    total_electrical_input = 0.0
    for motor, mechanical_output in zip(motors, outputs):
        efficiency = motor_efficiency(
            motor,
            mechanical_output,
            assumptions,
            (
                float(efficiency_overrides[motor.motor_id])
                if efficiency_overrides and motor.motor_id in efficiency_overrides
                else None
            ),
        )
        electrical_input = mechanical_output / max(efficiency, EPS)
        total_electrical_input += electrical_input
        if mechanical_output <= EPS:
            status = "Idle"
        elif (
            mechanical_output >= motor.peak_power_kw - EPS
            or mechanical_output > motor.rated_power_kw + EPS
        ):
            status = "Peak"
        else:
            status = "Normal"
        states.append(
            MotorPowerState(
                motor_id=motor.motor_id,
                rated_power_kw=motor.rated_power_kw,
                peak_power_kw=motor.peak_power_kw,
                efficiency=efficiency,
                mechanical_output_kw=mechanical_output,
                electrical_input_kw=electrical_input,
                efficiency_loss_kw=electrical_input - mechanical_output,
                status=status,
                available_peak_power_kw=available_peaks[motor.motor_id],
            )
        )

    combined_output = float(sum(outputs))
    installed_rated = float(sum(motor.rated_power_kw for motor in motors))
    installed_peak = float(sum(motor.peak_power_kw for motor in motors))
    return PropulsionPowerAllocation(
        demand_kw=demand_kw,
        motor_states=tuple(states),
        combined_output_kw=combined_output,
        total_electrical_input_kw=total_electrical_input,
        combined_efficiency=combined_output / max(total_electrical_input, EPS),
        installed_rated_power_kw=installed_rated,
        installed_peak_power_kw=installed_peak,
        demand_satisfied=abs(combined_output - demand_kw) <= EPS,
        limit_exceeded=demand_kw > installed_peak + EPS,
        available_peak_power_kw=available_peaks,
    )


def battery_charge_discharge_eta(assumptions: ModelAssumptions) -> tuple[float, float]:
    """Return symmetric charge/discharge efficiencies from round-trip value."""

    eta = float(np.sqrt(clamp(assumptions.battery_roundtrip_eta, 0.5, 1.0)))
    return eta, eta


def update_battery_soc(
    soc: float,
    battery_terminal_kw: float,
    dt_s: float,
    capacity_kwh: float,
    assumptions: ModelAssumptions,
) -> float:
    """Integrate battery SoC for terminal power.

    Positive terminal power discharges the battery. Negative terminal power
    charges it. The Section 5.2 round-trip efficiency assumption is split into
    separate charge and discharge efficiencies so replacements can use distinct
    values later.
    """

    if capacity_kwh <= EPS:
        return -np.inf
    eta_charge, eta_discharge = battery_charge_discharge_eta(assumptions)
    dt_h = dt_s / 3600.0
    if battery_terminal_kw >= 0.0:
        delta_kwh = battery_terminal_kw * dt_h / eta_discharge
        return soc - delta_kwh / capacity_kwh
    delta_kwh = (-battery_terminal_kw) * dt_h * eta_charge
    return soc + delta_kwh / capacity_kwh


def dc_bus_input_required(load_dc_kw: float, assumptions: ModelAssumptions) -> float:
    """Source-side DC bus power needed after 1-2% bus/wiring loss."""

    eta_bus = 1.0 - assumptions.bus_loss_frac
    return load_dc_kw / max(eta_bus, EPS)


def battery_degradation_proxy(
    dod: float,
    mean_c_rate: float,
    equivalent_cycles: float,
    assumptions: ModelAssumptions,
) -> float:
    """Conceptual degradation surrogate.

    This is a Section 5.2/15-style proxy because no cell-level test data is
    available at PDR. It increases with depth of discharge, C-rate, and
    equivalent full cycles. The value is dimensionless and intended only for
    relative comparison inside the optimizer.
    """

    dod_term = max(dod, 0.0) ** assumptions.degradation_dod_exponent
    c_term = (1.0 + max(mean_c_rate, 0.0)) ** assumptions.degradation_crate_exponent
    return assumptions.degradation_scale * dod_term * c_term * max(equivalent_cycles, 0.0)


def propulsion_mass_kg(config: HardwareConfig, assumptions: ModelAssumptions) -> Dict[str, float]:
    """Estimate propulsion mass from conceptual specific-power assumptions."""

    battery_energy_mass = (
        config.battery_capacity_kwh * 1000.0 / assumptions.battery_specific_energy_wh_per_kg
    )
    battery_power_mass = config.battery_peak_power_kw / assumptions.battery_power_specific_kw_per_kg
    battery_mass = max(battery_energy_mass, battery_power_mass)
    motor_mass = sum(
        motor.mass_kg
        if motor.mass_kg is not None
        else motor.rated_power_kw / assumptions.motor_specific_power_kw_per_kg
        for motor in config.motors
    )
    power_electronics_mass = sum(
        motor.rated_power_kw / assumptions.power_electronics_specific_kw_per_kg
        for motor in config.motors
    )
    masses = {
        "turbine": config.turbine_rating_kw / assumptions.turbine_specific_power_kw_per_kg,
        "generator": config.generator_rating_kw / assumptions.generator_specific_power_kw_per_kg,
        "motor": motor_mass,
        "battery": battery_mass,
        "power_electronics": power_electronics_mass,
        "accessories": assumptions.fixed_propulsion_accessory_mass_kg,
    }
    masses["total_propulsion"] = float(sum(masses.values()))
    return masses


def total_aircraft_mass_kg(
    config: HardwareConfig,
    assumptions: ModelAssumptions,
    payload_mass_kg: float = 200.0,
    allocated_structure_mass_kg: float = 430.0,
) -> float:
    """Return MTOW estimate for optimizer constraint accounting."""

    return (
        payload_mass_kg
        + allocated_structure_mass_kg
        + config.fuel_mass_kg
        + propulsion_mass_kg(config, assumptions)["total_propulsion"]
    )

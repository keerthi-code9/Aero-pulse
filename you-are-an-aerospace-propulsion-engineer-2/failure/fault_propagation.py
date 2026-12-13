"""Map active faults to effective component behaviour."""

from __future__ import annotations

from dataclasses import dataclass
from math import pi, sin
from typing import Dict, List

from failure.fault_manager import FaultManager
from models import HardwareConfig


@dataclass(frozen=True)
class FaultPropagationResult:
    """Effective component limits after applying active faults."""

    turbine_rating_kw: float
    generator_rating_kw: float
    generator_efficiency_factor: float
    generator_output_factor: float
    motor_available_peak_kw: Dict[str, float]
    motor_efficiency_factor: Dict[str, float]
    battery_discharge_limit_factor: float
    battery_charge_limit_factor: float
    battery_capacity_factor: float
    battery_resistance_factor: float
    battery_disconnected: bool
    battery_thermal_shutdown: bool
    bus_voltage_v: float
    bus_loss_frac: float
    bus_disconnected: bool
    component_status: Dict[str, str]
    active_fault_ids: List[str]


def _fault_severity(fault_manager: FaultManager, component_type: str, fault_type: str, component_id: str | None = None) -> float:
    fault = fault_manager.fault_for(component_type, fault_type, component_id)
    return fault.severity if fault else 0.0


def propagate_faults(
    config: HardwareConfig,
    fault_manager: FaultManager,
    *,
    time_s: float,
    nominal_bus_loss_frac: float,
    nominal_bus_voltage_v: float = 100.0,
) -> FaultPropagationResult:
    """Apply active faults in a deterministic order.

    Fault effects are applied to component limits before EMS decisions. This
    function does not modify the original HardwareConfig.
    """

    turbine_rating = config.turbine_rating_kw
    generator_rating = config.generator_rating_kw
    generator_efficiency_factor = 1.0
    generator_output_factor = 1.0
    motor_available_peak = {
        motor.motor_id: motor.peak_power_kw
        for motor in config.motors
    }
    motor_efficiency_factor = {
        motor.motor_id: 1.0
        for motor in config.motors
    }
    battery_discharge_factor = 1.0
    battery_charge_factor = 1.0
    battery_capacity_factor = 1.0
    battery_resistance_factor = 1.0
    battery_disconnected = False
    battery_thermal_shutdown = False
    bus_voltage = nominal_bus_voltage_v
    bus_loss = nominal_bus_loss_frac
    bus_disconnected = False
    status: Dict[str, str] = {}

    for fault in fault_manager.active_faults():
        severity = fault.severity
        component_id = fault.component_id

        if fault.component_type == "turbine":
            if fault.fault_type == "turbine_shutdown":
                turbine_rating = 0.0
            elif fault.fault_type == "turbine_derating":
                turbine_rating *= 1.0 - severity
            elif fault.fault_type == "turbine_start_delay":
                delay_s = float(fault.parameters.get("delay_s", 0.0))
                if fault_manager.elapsed_for(fault.fault_id, time_s) < delay_s:
                    turbine_rating = 0.0

        elif fault.component_type == "generator":
            if fault.fault_type == "generator_loss":
                generator_rating = 0.0
            elif fault.fault_type == "generator_derating":
                generator_rating *= 1.0 - severity
            elif fault.fault_type == "generator_efficiency_degradation":
                generator_efficiency_factor *= 1.0 - 0.5 * severity
            elif fault.fault_type == "generator_output_instability":
                generator_output_factor *= 1.0 - severity * 0.10 * (
                    0.5 + 0.5 * sin(time_s * 2.0 * pi / 15.0)
                )

        elif fault.component_type == "motor":
            if component_id not in motor_available_peak:
                continue
            if fault.fault_type == "motor_shutdown":
                motor_available_peak[component_id] = 0.0
            elif fault.fault_type == "motor_derating":
                motor_available_peak[component_id] *= 1.0 - severity
            elif fault.fault_type == "motor_efficiency_degradation":
                motor_efficiency_factor[component_id] *= 1.0 - 0.5 * severity

        elif fault.component_type == "inverter":
            if component_id not in motor_available_peak:
                continue
            if fault.fault_type == "inverter_shutdown":
                motor_available_peak[component_id] = 0.0
            elif fault.fault_type == "inverter_output_limit":
                motor_available_peak[component_id] *= 1.0 - severity
            elif fault.fault_type == "inverter_efficiency_degradation":
                motor_efficiency_factor[component_id] *= 1.0 - 0.5 * severity

        elif fault.component_type == "battery":
            if fault.fault_type == "battery_power_derating":
                battery_discharge_factor *= 1.0 - severity
                battery_charge_factor *= 1.0 - severity
            elif fault.fault_type == "battery_capacity_degradation":
                battery_capacity_factor *= 1.0 - severity
            elif fault.fault_type == "battery_resistance_increase":
                battery_resistance_factor *= 1.0 + severity
            elif fault.fault_type == "battery_disconnection":
                battery_disconnected = True
            elif fault.fault_type == "battery_thermal_shutdown":
                battery_thermal_shutdown = True
            elif fault.fault_type == "battery_charge_restriction":
                battery_charge_factor = 0.0

        elif fault.component_type == "bus":
            if fault.fault_type == "bus_undervoltage":
                bus_voltage *= 1.0 - 0.5 * severity
            elif fault.fault_type == "bus_overvoltage":
                bus_voltage *= 1.0 + 0.5 * severity
            elif fault.fault_type == "bus_increased_loss":
                bus_loss = min(0.95, bus_loss + severity * 0.10)
            elif fault.fault_type == "bus_disconnection":
                bus_disconnected = True

        status_key = fault.component_id or fault.component_type
        status[status_key] = "faulted"

    for motor in config.motors:
        status.setdefault(motor.motor_id, "operational")

    return FaultPropagationResult(
        turbine_rating_kw=max(0.0, turbine_rating),
        generator_rating_kw=max(0.0, generator_rating),
        generator_efficiency_factor=max(0.05, generator_efficiency_factor),
        generator_output_factor=max(0.0, generator_output_factor),
        motor_available_peak_kw=motor_available_peak,
        motor_efficiency_factor=motor_efficiency_factor,
        battery_discharge_limit_factor=max(0.0, battery_discharge_factor),
        battery_charge_limit_factor=max(0.0, battery_charge_factor),
        battery_capacity_factor=max(0.0, battery_capacity_factor),
        battery_resistance_factor=max(1.0, battery_resistance_factor),
        battery_disconnected=battery_disconnected,
        battery_thermal_shutdown=battery_thermal_shutdown,
        bus_voltage_v=max(0.0, bus_voltage),
        bus_loss_frac=max(0.0, min(0.95, bus_loss)),
        bus_disconnected=bus_disconnected,
        component_status=status,
        active_fault_ids=fault_manager.active_fault_ids(),
    )

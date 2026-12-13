"""Fault-aware control response without replacing existing EMS algorithms."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from failure.fault_manager import FaultManager
from failure.fault_propagation import FaultPropagationResult


@dataclass(frozen=True)
class FaultAwareCommand:
    command_kw: float
    observed_state: Dict[str, Any]
    sensor_status: List[str]
    response_status: List[str]


def _sensor_scale(sensor_id: str) -> float:
    return {
        "soc": 1.0,
        "fuel": 80.0,
        "battery_power": 65.0,
        "generator_power": 65.0,
        "motor_demand": 120.0,
        "temperature": 50.0,
    }.get(sensor_id, 1.0)


def apply_sensor_faults(
    state: Dict[str, Any],
    fault_manager: FaultManager,
    time_s: float,
) -> tuple[Dict[str, Any], List[str]]:
    """Return controller observations with sensor faults applied."""

    observed = dict(state)
    status: List[str] = []
    for fault in fault_manager.faults_for("sensor"):
        sensor_id = fault.component_id or ""
        actual = state.get(sensor_id)
        if actual is None:
            continue
        if fault.fault_type == "sensor_bias":
            bias = float(fault.parameters.get("bias", 0.10 * _sensor_scale(sensor_id)))
            observed[sensor_id] = float(actual) + bias * fault.severity
            status.append(f"{sensor_id}: biased")
        elif fault.fault_type == "sensor_frozen":
            manager_state = next(
                (s for s in fault_manager.states if s.spec.fault_id == fault.fault_id),
                None,
            )
            if manager_state is not None:
                if sensor_id not in manager_state.frozen_observations:
                    manager_state.frozen_observations[sensor_id] = float(actual)
                observed[sensor_id] = manager_state.frozen_observations[sensor_id]
                status.append(f"{sensor_id}: frozen")
        elif fault.fault_type == "sensor_noise":
            amplitude = float(
                fault.parameters.get("amplitude", 0.05 * _sensor_scale(sensor_id))
            )
            noise = amplitude * fault.severity * (
                0.5 + 0.5 * __import__("math").sin(time_s * 2.0 * __import__("math").pi / 7.0)
            )
            observed[sensor_id] = float(actual) + noise
            status.append(f"{sensor_id}: noisy")
        elif fault.fault_type == "sensor_disconnection":
            observed[sensor_id] = None
            status.append(f"{sensor_id}: disconnected")
    return observed, status


def _safe_observed_state(observed: Dict[str, Any], actual: Dict[str, Any]) -> Dict[str, Any]:
    """Use conservative fallbacks for disconnected controller measurements."""

    safe = dict(observed)
    if safe.get("soc") is None:
        safe["soc"] = 0.5
    if safe.get("fuel_remaining_kg") is None:
        safe["fuel_remaining_kg"] = 0.0
    for key in ("source_required_kw", "battery_max_discharge_kw", "battery_max_charge_kw"):
        if safe.get(key) is None:
            safe[key] = actual.get(key, 0.0)
    return safe


def fault_aware_generator_command(
    ems_policy: Any,
    state: Dict[str, Any],
    fault_manager: FaultManager,
    propagation: FaultPropagationResult,
    *,
    time_s: float,
) -> FaultAwareCommand:
    """Apply sensor observations, call the existing EMS, then enforce limits."""

    observed, sensor_status = apply_sensor_faults(state, fault_manager, time_s)
    observed = _safe_observed_state(observed, state)
    response_status: List[str] = []

    command = float(ems_policy.command_generator_kw(observed))
    command = max(0.0, command)

    if propagation.bus_disconnected:
        command = 0.0
        response_status.append("DC bus disconnected; generator command suppressed")
    command = min(command, propagation.generator_rating_kw)

    generator_eta = float(observed.get("generator_eta", 0.94))
    turbine_fault_active = any(
        fault.component_type in {"turbine", "generator"}
        for fault in fault_manager.active_faults()
    )
    if turbine_fault_active:
        turbine_limit = propagation.turbine_rating_kw * max(generator_eta, 1e-6)
        command = min(command, turbine_limit)

    if propagation.generator_output_factor < 1.0:
        command *= propagation.generator_output_factor
        response_status.append("generator output instability applied")

    if propagation.generator_rating_kw <= 1e-6:
        response_status.append("generator unavailable")
    if propagation.turbine_rating_kw <= 1e-6:
        response_status.append("turbine unavailable")

    return FaultAwareCommand(
        command_kw=max(0.0, command),
        observed_state=observed,
        sensor_status=sensor_status,
        response_status=response_status,
    )

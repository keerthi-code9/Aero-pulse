"""Fault taxonomy and validation."""

from __future__ import annotations

from typing import Any, Dict

from failure.fault_models import FaultSpec


FAULT_LIBRARY: Dict[str, Dict[str, Dict[str, Any]]] = {
    "turbine": {
        "turbine_shutdown": {
            "description": "Complete turbine shaft-power loss.",
            "physical_consequence": "No turbine shaft power reaches the generator.",
            "recovery": "Restart or restore turbine output.",
        },
        "turbine_derating": {
            "description": "Partial turbine output derating.",
            "physical_consequence": "Maximum turbine shaft power is reduced.",
            "recovery": "Restore turbine operating limit.",
        },
        "turbine_start_delay": {
            "description": "Delayed turbine availability after activation.",
            "physical_consequence": "No turbine output until the configured delay expires.",
            "recovery": "Wait for startup or issue a restart command.",
        },
    },
    "generator": {
        "generator_loss": {
            "description": "Complete loss of electrical generation.",
            "physical_consequence": "Generator output is zero.",
            "recovery": "Restore generator excitation or reconnect the generator.",
        },
        "generator_derating": {
            "description": "Partial generator output limitation.",
            "physical_consequence": "Maximum generator output is reduced.",
            "recovery": "Restore generator operating limit.",
        },
        "generator_efficiency_degradation": {
            "description": "Generator efficiency degradation.",
            "physical_consequence": "More turbine shaft power is required for a given electrical output.",
            "recovery": "Restore generator efficiency or isolate the degraded unit.",
        },
        "generator_output_instability": {
            "description": "Deterministic generator output ripple.",
            "physical_consequence": "Generator output fluctuates around the commanded value.",
            "recovery": "Restore stable generator control.",
        },
    },
    "battery": {
        "battery_power_derating": {
            "description": "Discharge and charge power limitation.",
            "physical_consequence": "Available battery power is reduced.",
            "recovery": "Restore battery power limit.",
        },
        "battery_capacity_degradation": {
            "description": "Usable battery capacity degradation.",
            "physical_consequence": "Available capacity is reduced.",
            "recovery": "Replace or recondition the battery.",
        },
        "battery_resistance_increase": {
            "description": "Equivalent pack resistance increase.",
            "physical_consequence": "Voltage drop and thermal loss increase.",
            "recovery": "Restore pack resistance or isolate the affected pack.",
        },
        "battery_disconnection": {
            "description": "Battery pack disconnection.",
            "physical_consequence": "Battery cannot deliver or accept power.",
            "recovery": "Reconnect the pack or close the contactor.",
        },
        "battery_thermal_shutdown": {
            "description": "Thermal protection shutdown.",
            "physical_consequence": "Battery power is unavailable.",
            "recovery": "Cool the pack and reset thermal protection.",
        },
        "battery_charge_restriction": {
            "description": "Charging restriction.",
            "physical_consequence": "Battery cannot accept charge.",
            "recovery": "Restore charging permission.",
        },
    },
    "bus": {
        "bus_undervoltage": {
            "description": "DC bus undervoltage condition.",
            "physical_consequence": "Bus voltage is reduced.",
            "recovery": "Restore bus regulation.",
        },
        "bus_overvoltage": {
            "description": "DC bus overvoltage condition.",
            "physical_consequence": "Bus voltage is elevated.",
            "recovery": "Restore bus regulation.",
        },
        "bus_increased_loss": {
            "description": "Increased DC distribution loss.",
            "physical_consequence": "More source-side power is required.",
            "recovery": "Restore bus/conductor condition.",
        },
        "bus_disconnection": {
            "description": "DC bus protection trip.",
            "physical_consequence": "No electrical power can cross the bus.",
            "recovery": "Clear the protection trip and reconnect.",
        },
    },
    "inverter": {
        "inverter_shutdown": {
            "description": "Complete inverter or motor-drive loss.",
            "physical_consequence": "The associated motor cannot deliver propulsion.",
            "recovery": "Restore inverter drive.",
        },
        "inverter_output_limit": {
            "description": "Inverter output power limitation.",
            "physical_consequence": "The associated motor output is limited.",
            "recovery": "Restore inverter output limit.",
        },
        "inverter_efficiency_degradation": {
            "description": "Inverter efficiency degradation.",
            "physical_consequence": "Electrical demand increases for the same motor output.",
            "recovery": "Restore inverter efficiency.",
        },
    },
    "motor": {
        "motor_shutdown": {
            "description": "Individual motor shutdown.",
            "physical_consequence": "The motor contributes no propulsion output.",
            "recovery": "Restore motor operation.",
        },
        "motor_derating": {
            "description": "Individual motor power derating.",
            "physical_consequence": "The motor's available peak power is reduced.",
            "recovery": "Restore motor operating limit.",
        },
        "motor_efficiency_degradation": {
            "description": "Motor efficiency degradation.",
            "physical_consequence": "Electrical demand increases for the same shaft output.",
            "recovery": "Restore motor efficiency.",
        },
    },
    "sensor": {
        "sensor_bias": {
            "description": "A fixed measurement bias.",
            "physical_consequence": "The controller observes a biased measurement.",
            "recovery": "Calibrate or replace the sensor.",
        },
        "sensor_frozen": {
            "description": "A frozen sensor reading.",
            "physical_consequence": "The controller observes a held value.",
            "recovery": "Restore sensor updates.",
        },
        "sensor_noise": {
            "description": "Deterministic measurement noise.",
            "physical_consequence": "The controller observes noisy measurements.",
            "recovery": "Restore clean sensor data.",
        },
        "sensor_disconnection": {
            "description": "Sensor disconnection.",
            "physical_consequence": "The controller receives no measurement.",
            "recovery": "Reconnect the sensor.",
        },
    },
}


def validate_fault_spec(spec: FaultSpec) -> None:
    """Validate a fault against the supported taxonomy."""

    component = FAULT_LIBRARY.get(spec.component_type)
    if component is None:
        raise ValueError(f"Unsupported component_type {spec.component_type!r}")
    if spec.fault_type not in component:
        raise ValueError(
            f"Unsupported fault_type {spec.fault_type!r} for "
            f"component_type {spec.component_type!r}"
        )
    if spec.component_type in {"motor", "inverter", "sensor"} and not spec.component_id:
        raise ValueError(
            f"{spec.component_type} faults require component_id"
        )

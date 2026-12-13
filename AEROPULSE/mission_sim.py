"""One-Hz mission simulator for the fixed-wing series-hybrid UAV.

The mission power profile is given by the PDR/request. Durations are explicit
adjustable assumptions because the prompt specifies powers but not times.
Loiter is extended until fuel, SoC floor, or a protective maximum duration
binds.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any, Dict, Iterable, List, Optional, Sequence

import numpy as np

from models import (
    EPS,
    HardwareConfig,
    ModelAssumptions,
    battery_degradation_proxy,
    dc_bus_input_required,
    generator_efficiency,
    distribute_propulsion_power,
    motor_efficiency,
    propulsion_mass_kg,
    total_aircraft_mass_kg,
    turbine_sfc_kg_per_kwh,
    update_battery_soc,
)
from battery.bms import BatteryManagementSystem
from battery.pack import BatteryPackConfig
from environment.environment_models import EnvironmentConditions
from environment.environmental_effects import evaluate_environment
from failure.fault_manager import FaultManager
from failure.fault_models import FaultSpec
from failure.fault_propagation import propagate_faults
from failure.fault_response import fault_aware_generator_command
from failure.fault_telemetry import fault_telemetry


@dataclass(frozen=True)
class MissionSegment:
    name: str
    power_kw: float
    duration_s: Optional[int]


@dataclass(frozen=True)
class MissionProfile:
    """Baseline mission profile.

    Power levels are given/literature-supported Section 5.1 values. Durations
    are adjustable study assumptions selected for a small fixed-wing UAV:
    takeoff 2 min, climb 15 min, cruise 2 h, descent 10 min, landing 3 min.
    Loiter duration is solved by the simulator.
    """

    takeoff_s: int = 120
    climb_s: int = 900
    cruise_s: int = 7200
    descent_s: int = 600
    landing_s: int = 180
    max_loiter_s: int = 24 * 3600
    terminal_fuel_reserve_kg: float = 10.0
    terminal_soc_reserve: float = 0.05

    def fixed_segments(self) -> List[MissionSegment]:
        return [
            MissionSegment("Takeoff", 120.0, self.takeoff_s),
            MissionSegment("Climb", 105.0, self.climb_s),
            MissionSegment("Cruise", 53.0, self.cruise_s),
        ]

    def loiter_segment(self) -> MissionSegment:
        return MissionSegment("Loiter", 38.0, None)

    def terminal_segments(self) -> List[MissionSegment]:
        return [
            MissionSegment("Descent", 8.0, self.descent_s),
            MissionSegment("Landing", 15.0, self.landing_s),
        ]


@dataclass
class SimulationResult:
    success: bool
    first_violation: Optional[str]
    fuel_burned_kg: float
    endurance_h: float
    final_soc: float
    mission_avg_efficiency: float
    degradation_proxy: float
    total_mass_kg: float
    history: Dict[str, np.ndarray]
    diagnostics: Dict[str, Any]
    fault_events: List[Dict[str, Any]] = field(default_factory=list)
    environment_effects: Dict[str, Any] = field(default_factory=dict)


def _make_violation(name: str, t: int, detail: str) -> str:
    return f"{name} at t={t}s: {detail}"


def simulate_mission(
    config: HardwareConfig,
    ems_policy: Any,
    mission: MissionProfile | None = None,
    assumptions: ModelAssumptions | None = None,
    dt_s: int = 1,
    soc_initial: float = 1.0,
    soc_floor: float = 0.20,
    stop_on_violation: bool = True,
    payload_mass_kg: float = 200.0,
    allocated_structure_mass_kg: float = 430.0,
    battery_pack: BatteryPackConfig | None = None,
    environment: EnvironmentConditions | None = None,
    faults: Sequence[FaultSpec] | FaultManager | None = None,
) -> SimulationResult:
    """Run a 1 Hz time-stepped mission with hard constraints.

    The EMS policy is any object exposing ``command_generator_kw(state)`` and
    optionally ``reset(...)``. It receives current SoC, fuel, demand, segment,
    and elapsed time.
    """

    mission = mission or MissionProfile()
    assumptions = assumptions or ModelAssumptions()
    environment = environment or EnvironmentConditions()
    environment_effects = evaluate_environment(environment)
    fault_manager = (
        faults
        if isinstance(faults, FaultManager)
        else FaultManager.from_specs(faults or [])
    )
    if hasattr(ems_policy, "reset"):
        ems_policy.reset(config, mission, assumptions)
    if battery_pack is not None:
        battery_pack = replace(
            battery_pack,
            ambient_temperature_c=environment_effects.battery_ambient_temperature_c,
        )
    bms = BatteryManagementSystem(battery_pack) if battery_pack is not None else None
    battery_capacity_kwh = (
        bms.pack.energy_wh / 1000.0 * bms.state.ageing.soh
        if bms
        else config.battery_capacity_kwh
    )

    fuel_remaining = float(config.fuel_mass_kg)
    soc = float(soc_initial)
    t = 0
    first_violation = None
    success = True
    source_energy_kwh = 0.0
    shaft_energy_kwh = 0.0
    battery_throughput_kwh = 0.0
    min_soc = soc
    max_soc = soc
    last_battery_capacity_factor = 1.0

    history: Dict[str, list] = {
        "time_s": [],
        "segment": [],
        "demand_kw": [],
        "source_required_kw": [],
        "generator_kw": [],
        "battery_kw": [],
        "soc": [],
        "fuel_remaining_kg": [],
        "motor_eta": [],
        "generator_eta": [],
        "fuel_flow_kg_h": [],
        "motor_electrical_demand_kw": [],
        "motor_combined_output_kw": [],
        "motor_installed_rated_power_kw": [],
        "motor_installed_peak_power_kw": [],
        "motor_demand_satisfied": [],
        "motor_limit_exceeded": [],
        "motor_ids": [],
        "motor_mechanical_output_kw": [],
        "motor_electrical_input_kw": [],
        "motor_efficiency": [],
        "motor_efficiency_loss_kw": [],
        "motor_status": [],
        "motor_rated_power_kw": [],
        "motor_peak_power_kw": [],
        "motor_max_rpm": [],
        "motor_mass_kg": [],
        "propeller_diameter_m": [],
        "propeller_pitch_m": [],
        "propeller_blade_count": [],
        "battery_current_a": [],
        "pack_voltage_v": [],
        "cell_voltage_min_v": [],
        "cell_voltage_max_v": [],
        "cell_voltages_v": [],
        "cell_voltage_imbalance_v": [],
        "battery_temperature_c": [],
        "battery_soh": [],
        "available_battery_power_kw": [],
        "bms_protection_status": [],
        "bms_protection_events": [],
        "balancing_loss_w": [],
        "fault_events": [],
        "active_fault_ids": [],
        "component_status": [],
        "fault_response_status": [],
        "sensor_status": [],
        "motor_available_peak_power_kw": [],
        "motor_efficiency_factor": [],
        "required_propulsion_kw": [],
        "available_propulsion_kw": [],
        "propulsion_shortfall_kw": [],
        "battery_available_discharge_kw": [],
        "battery_available_charge_kw": [],
        "dc_bus_voltage_v": [],
        "dc_bus_loss_frac": [],
        "environment_effects": [],
        "fault_event_timeline": [],
    }

    def step(segment: MissionSegment) -> bool:
        nonlocal fuel_remaining, soc, t, first_violation, success
        nonlocal source_energy_kwh, shaft_energy_kwh, battery_throughput_kwh
        nonlocal min_soc, max_soc, last_battery_capacity_factor

        fault_events = fault_manager.update(t, segment.name)
        propagation = propagate_faults(
            config,
            fault_manager,
            time_s=t,
            nominal_bus_loss_frac=assumptions.bus_loss_frac,
        )
        demand_kw = float(segment.power_kw) * environment_effects.propulsion_demand_multiplier
        motor_available_peak = {
            motor_id: peak * environment_effects.propeller_effectiveness_factor
            for motor_id, peak in propagation.motor_available_peak_kw.items()
        }
        motor_allocation = distribute_propulsion_power(
            demand_kw,
            config.motors,
            assumptions,
            available_peak_power_kw=motor_available_peak,
            efficiency_overrides={
                motor.motor_id: max(
                    0.05,
                    motor_efficiency(
                        motor,
                        demand_kw / max(config.motor_count, 1),
                        assumptions,
                    )
                    * propagation.motor_efficiency_factor[motor.motor_id],
                )
                for motor in config.motors
            },
        )
        motor_eta = motor_allocation.combined_efficiency
        load_dc_kw = motor_allocation.total_electrical_input_kw
        source_required_kw = load_dc_kw / max(1.0 - propagation.bus_loss_frac, EPS)
        state = {
            "time_s": t,
            "segment": segment.name,
            "demand_kw": demand_kw,
            "source_required_kw": source_required_kw,
            "soc": soc,
            "fuel_remaining_kg": fuel_remaining,
            "config": config,
            "assumptions": assumptions,
            "generator_eta": assumptions.generator_eta_peak,
        }
        if bms:
            discharge_available, charge_available = bms.available_power_kw(
                discharge_limit_factor=propagation.battery_discharge_limit_factor,
                charge_limit_factor=propagation.battery_charge_limit_factor,
                resistance_factor=propagation.battery_resistance_factor,
                disconnected=propagation.battery_disconnected,
                thermal_shutdown=propagation.battery_thermal_shutdown,
            )
            state.update({
                "battery_max_discharge_kw": min(discharge_available, config.battery_peak_power_kw),
                "battery_max_charge_kw": charge_available,
                "battery_soh": bms.state.ageing.soh,
                "battery_temperature_c": bms.state.thermal.temperature_c,
            })
        else:
            discharge_available = (
                config.battery_peak_power_kw
                * environment_effects.battery_power_factor
                * propagation.battery_discharge_limit_factor
            )
            charge_available = (
                config.battery_peak_power_kw
                * environment_effects.battery_charge_factor
                * propagation.battery_charge_limit_factor
            )
            state.update({
                "battery_max_discharge_kw": discharge_available,
                "battery_max_charge_kw": charge_available,
            })
        fault_command = fault_aware_generator_command(
            ems_policy,
            state,
            fault_manager,
            propagation,
            time_s=t,
        )
        gen_cmd_kw = fault_command.command_kw
        gen_kw = min(gen_cmd_kw, propagation.generator_rating_kw)
        gen_eta = (
            generator_efficiency(
                gen_kw,
                config.generator_rating_kw,
                assumptions,
            )
            * propagation.generator_efficiency_factor
        )
        turbine_shaft_kw = gen_kw / max(gen_eta, EPS)
        sfc = turbine_sfc_kg_per_kwh(
            turbine_shaft_kw,
            propagation.turbine_rating_kw,
            assumptions,
        )
        fuel_burn_kg = turbine_shaft_kw * sfc * dt_s / 3600.0
        battery_request_kw = source_required_kw - gen_kw
        violations: list[str] = []
        if bms:
            available_discharge_before, available_charge_before = bms.available_power_kw(
                discharge_limit_factor=propagation.battery_discharge_limit_factor,
                charge_limit_factor=propagation.battery_charge_limit_factor,
                resistance_factor=propagation.battery_resistance_factor,
                disconnected=propagation.battery_disconnected,
                thermal_shutdown=propagation.battery_thermal_shutdown,
            )
            battery_kw, bms_reading, bms_violations = bms.step(
                battery_request_kw,
                dt_s,
                soc_floor=soc_floor,
                capacity_factor=propagation.battery_capacity_factor,
                resistance_factor=propagation.battery_resistance_factor,
                discharge_limit_factor=propagation.battery_discharge_limit_factor,
                charge_limit_factor=propagation.battery_charge_limit_factor,
                disconnected=propagation.battery_disconnected,
                thermal_shutdown=propagation.battery_thermal_shutdown,
            )
            next_soc = bms_reading.soc
            if bms_violations:
                violations.extend(f"BMS {event}" for event in bms_violations)
            battery_power_limit_kw = min(
                config.battery_peak_power_kw,
                available_discharge_before if battery_kw >= 0 else available_charge_before,
            )
        else:
            effective_capacity = (
                config.battery_capacity_kwh
                * environment_effects.battery_capacity_factor
                * propagation.battery_capacity_factor
            )
            battery_power_limit_kw = (
                config.battery_peak_power_kw
                * environment_effects.battery_power_factor
                * propagation.battery_discharge_limit_factor
            )
            charge_limit_kw = (
                config.battery_peak_power_kw
                * environment_effects.battery_charge_factor
                * propagation.battery_charge_limit_factor
            )
            no_degradation = (
                not fault_manager.active_faults()
                and environment_effects.battery_power_factor == 1.0
                and environment_effects.battery_charge_factor == 1.0
                and environment_effects.battery_capacity_factor == 1.0
            )
            if propagation.battery_disconnected or propagation.battery_thermal_shutdown:
                battery_kw = 0.0
            elif no_degradation:
                battery_kw = battery_request_kw
            elif battery_request_kw >= 0.0:
                battery_kw = min(battery_request_kw, battery_power_limit_kw)
            else:
                battery_kw = max(battery_request_kw, -charge_limit_kw)
            next_soc = update_battery_soc(
                soc,
                battery_kw,
                dt_s,
                effective_capacity,
                assumptions,
            )
            bms_reading = None
            battery_power_limit_kw = (
                battery_power_limit_kw
                if battery_request_kw >= 0.0
                else charge_limit_kw
            )
            if (
                not no_degradation
                and abs(battery_request_kw) > battery_power_limit_kw + 1e-6
            ):
                violations.append(
                    f"battery terminal request {abs(battery_request_kw):.1f} kW "
                    f"exceeds available {battery_power_limit_kw:.1f} kW"
                )
        last_battery_capacity_factor = (
            environment_effects.battery_capacity_factor
            * propagation.battery_capacity_factor
        )

        if propagation.bus_disconnected:
            violations.append("DC bus disconnection")
        if propagation.battery_disconnected:
            violations.append("battery disconnection")
        if propagation.battery_thermal_shutdown:
            violations.append("battery thermal shutdown")
        next_fuel = fuel_remaining - fuel_burn_kg

        if motor_allocation.limit_exceeded:
            violations.append(
                f"motor demand {demand_kw:.1f} kW > installed peak "
                f"{motor_allocation.installed_peak_power_kw:.1f} kW"
            )
        elif not motor_allocation.demand_satisfied:
            violations.append(
                f"motor demand {demand_kw:.1f} kW not satisfied by "
                f"{motor_allocation.combined_output_kw:.1f} kW combined output"
            )
        if gen_kw > propagation.generator_rating_kw + 1e-6:
            if fault_manager.active_faults():
                violations.append(
                    f"generator {gen_kw:.1f} kW > effective rating "
                    f"{propagation.generator_rating_kw:.1f} kW"
                )
            else:
                violations.append(
                    f"generator {gen_kw:.1f} kW > rating "
                    f"{config.generator_rating_kw:.1f} kW"
                )
        if turbine_shaft_kw > propagation.turbine_rating_kw + 1e-6:
            if fault_manager.active_faults():
                violations.append(
                    f"turbine shaft {turbine_shaft_kw:.1f} kW > effective rating "
                    f"{propagation.turbine_rating_kw:.1f} kW"
                )
            else:
                violations.append(
                    f"turbine shaft {turbine_shaft_kw:.1f} kW > rating "
                    f"{config.turbine_rating_kw:.1f} kW"
                )
        if abs(battery_kw) > battery_power_limit_kw + max(1e-3, battery_power_limit_kw * 1e-4):
            violations.append(
                f"battery terminal {battery_kw:.1f} kW exceeds peak {battery_power_limit_kw:.1f} kW"
            )
        if next_soc < soc_floor - 1e-6:
            violations.append(f"SoC {next_soc:.3f} < floor {soc_floor:.3f}")
        if next_soc > 1.0 + 1e-6:
            violations.append(f"SoC {next_soc:.3f} > 1.000")
        if next_fuel < -1e-6:
            violations.append(f"fuel remaining {next_fuel:.3f} kg < 0")

        history["time_s"].append(t)
        history["segment"].append(segment.name)
        history["demand_kw"].append(demand_kw)
        history["source_required_kw"].append(source_required_kw)
        history["generator_kw"].append(gen_kw)
        history["battery_kw"].append(battery_kw)
        history["soc"].append(soc)
        history["fuel_remaining_kg"].append(fuel_remaining)
        history["motor_eta"].append(motor_eta)
        history["generator_eta"].append(gen_eta)
        history["fuel_flow_kg_h"].append(fuel_burn_kg * 3600.0 / dt_s)
        history["motor_electrical_demand_kw"].append(motor_allocation.total_electrical_input_kw)
        history["motor_combined_output_kw"].append(motor_allocation.combined_output_kw)
        history["motor_installed_rated_power_kw"].append(motor_allocation.installed_rated_power_kw)
        history["motor_installed_peak_power_kw"].append(motor_allocation.installed_peak_power_kw)
        history["motor_demand_satisfied"].append(motor_allocation.demand_satisfied)
        history["motor_limit_exceeded"].append(motor_allocation.limit_exceeded)
        history["motor_ids"].append([state.motor_id for state in motor_allocation.motor_states])
        history["motor_mechanical_output_kw"].append(
            [state.mechanical_output_kw for state in motor_allocation.motor_states]
        )
        history["motor_electrical_input_kw"].append(
            [state.electrical_input_kw for state in motor_allocation.motor_states]
        )
        history["motor_efficiency"].append(
            [state.efficiency for state in motor_allocation.motor_states]
        )
        history["motor_efficiency_loss_kw"].append(
            [state.efficiency_loss_kw for state in motor_allocation.motor_states]
        )
        history["motor_status"].append([state.status for state in motor_allocation.motor_states])
        history["motor_rated_power_kw"].append(
            [state.rated_power_kw for state in motor_allocation.motor_states]
        )
        history["motor_peak_power_kw"].append(
            [state.peak_power_kw for state in motor_allocation.motor_states]
        )
        history["motor_max_rpm"].append([motor.max_rpm for motor in config.motors])
        history["motor_mass_kg"].append([motor.mass_kg for motor in config.motors])
        history["propeller_diameter_m"].append(
            [motor.propeller_diameter_m for motor in config.motors]
        )
        history["propeller_pitch_m"].append(
            [motor.propeller_pitch_m for motor in config.motors]
        )
        history["propeller_blade_count"].append(
            [motor.propeller_blade_count for motor in config.motors]
        )
        history["battery_current_a"].append(bms_reading.current_a if bms_reading else np.nan)
        history["pack_voltage_v"].append(bms_reading.pack_voltage_v if bms_reading else np.nan)
        history["cell_voltage_min_v"].append(bms_reading.cell_voltage_min_v if bms_reading else np.nan)
        history["cell_voltage_max_v"].append(bms_reading.cell_voltage_max_v if bms_reading else np.nan)
        history["cell_voltages_v"].append(list(bms_reading.cell_voltages_v) if bms_reading else [])
        history["cell_voltage_imbalance_v"].append(bms_reading.cell_voltage_imbalance_v if bms_reading else np.nan)
        history["battery_temperature_c"].append(bms_reading.temperature_c if bms_reading else np.nan)
        history["battery_soh"].append(bms_reading.soh if bms_reading else np.nan)
        history["available_battery_power_kw"].append(
            bms_reading.available_discharge_power_kw
            if bms_reading
            else discharge_available
        )
        history["bms_protection_status"].append(bms_reading.protection_status if bms_reading else "Legacy model")
        history["bms_protection_events"].append(bms_reading.protection_events if bms_reading else 0)
        history["balancing_loss_w"].append(bms_reading.balancing_loss_w if bms_reading else 0.0)
        telemetry = fault_telemetry(
            fault_manager,
            component_status=propagation.component_status,
            response_status=fault_command.response_status,
            sensor_status=fault_command.sensor_status,
        )
        history["fault_events"].append([event.to_dict() for event in fault_events])
        history["active_fault_ids"].append(telemetry["active_fault_ids"])
        history["component_status"].append(telemetry["component_status"])
        history["fault_response_status"].append(telemetry["response_status"])
        history["sensor_status"].append(telemetry["sensor_status"])
        history["motor_available_peak_power_kw"].append(motor_available_peak)
        history["motor_efficiency_factor"].append(propagation.motor_efficiency_factor)
        history["required_propulsion_kw"].append(demand_kw)
        history["available_propulsion_kw"].append(motor_allocation.combined_output_kw)
        history["propulsion_shortfall_kw"].append(
            max(0.0, demand_kw - motor_allocation.combined_output_kw)
        )
        history["battery_available_discharge_kw"].append(discharge_available)
        history["battery_available_charge_kw"].append(charge_available)
        history["dc_bus_voltage_v"].append(propagation.bus_voltage_v)
        history["dc_bus_loss_frac"].append(propagation.bus_loss_frac)
        history["environment_effects"].append(environment_effects.__dict__)
        history["fault_event_timeline"].append(
            [event.to_dict() for event in fault_manager.events]
        )

        if violations and first_violation is None:
            first_violation = _make_violation(segment.name, t, "; ".join(violations))
            success = False
            if stop_on_violation:
                return False

        soc = min(max(next_soc, -1.0), 1.2)
        fuel_remaining = next_fuel
        t += dt_s
        source_energy_kwh += max(gen_kw, 0.0) * dt_s / 3600.0
        shaft_energy_kwh += demand_kw * dt_s / 3600.0
        battery_throughput_kwh += abs(battery_kw) * dt_s / 3600.0
        min_soc = min(min_soc, soc)
        max_soc = max(max_soc, soc)
        return True

    def run_segment(segment: MissionSegment, duration_s: int) -> bool:
        for _ in range(0, int(duration_s), dt_s):
            if not step(segment):
                return False
        return True

    for seg in mission.fixed_segments():
        if not run_segment(seg, seg.duration_s or 0):
            break

    if success or not stop_on_violation:
        loiter = mission.loiter_segment()
        for _ in range(0, int(mission.max_loiter_s), dt_s):
            if fuel_remaining <= mission.terminal_fuel_reserve_kg or soc <= soc_floor + mission.terminal_soc_reserve:
                break
            if not step(loiter):
                if (
                    first_violation
                    and first_violation.startswith("Loiter")
                    and ("SoC" in first_violation or "fuel remaining" in first_violation)
                    and "battery terminal" not in first_violation
                    and "turbine shaft" not in first_violation
                    and "generator" not in first_violation
                    and "motor demand" not in first_violation
                ):
                    first_violation = None
                    success = True
                break

    if success or not stop_on_violation:
        for seg in mission.terminal_segments():
            if not run_segment(seg, seg.duration_s or 0):
                break

    object_history_keys = {
        "cell_voltages_v",
        "fault_events",
        "active_fault_ids",
        "component_status",
        "fault_response_status",
        "sensor_status",
        "motor_available_peak_power_kw",
        "motor_efficiency_factor",
        "battery_available_discharge_kw",
        "battery_available_charge_kw",
        "environment_effects",
        "fault_event_timeline",
    }
    for key, values in history.items():
        if key in object_history_keys:
            packed = np.empty(len(values), dtype=object)
            packed[:] = values
            history[key] = packed
        else:
            history[key] = np.asarray(values)

    battery_capacity_kwh *= last_battery_capacity_factor
    fuel_burned = max(config.fuel_mass_kg - fuel_remaining, 0.0)
    fuel_energy_kwh = fuel_burned * assumptions.fuel_lhv_kwh_per_kg
    battery_net_kwh = max((soc_initial - soc) * battery_capacity_kwh, 0.0)
    input_energy_kwh = fuel_energy_kwh + battery_net_kwh
    mission_avg_eff = shaft_energy_kwh / max(input_energy_kwh, EPS)
    dod = max_soc - min_soc
    eq_cycles = battery_throughput_kwh / max(2.0 * battery_capacity_kwh, EPS)
    mean_c_rate = battery_throughput_kwh / max(
        battery_capacity_kwh * max(t / 3600.0, EPS),
        EPS,
    )
    degradation = battery_degradation_proxy(dod, mean_c_rate, eq_cycles, assumptions)
    if bms:
        degradation = max(degradation, 1.0 - bms.state.ageing.soh)
    total_mass = total_aircraft_mass_kg(config, assumptions, payload_mass_kg, allocated_structure_mass_kg)
    if bms:
        mass_items = propulsion_mass_kg(config, assumptions)
        total_mass += bms.pack.pack_mass_kg - mass_items["battery"]

    diagnostics = {
        "source_energy_kwh": source_energy_kwh,
        "shaft_energy_kwh": shaft_energy_kwh,
        "fuel_energy_kwh": fuel_energy_kwh,
        "battery_throughput_kwh": battery_throughput_kwh,
        "min_soc": min_soc,
        "max_soc": max_soc,
        "motor_count": config.motor_count,
        "installed_motor_rated_power_kw": config.motor_rating_kw,
        "installed_motor_peak_power_kw": config.installed_motor_peak_power_kw,
        "motor_mass_kg": sum(
            motor.mass_kg
            if motor.mass_kg is not None
            else motor.rated_power_kw / assumptions.motor_specific_power_kw_per_kg
            for motor in config.motors
        ),
        "fault_events": [event.to_dict() for event in fault_manager.events],
        "environment": environment_effects.__dict__,
    }
    return SimulationResult(
        success=success,
        first_violation=first_violation,
        fuel_burned_kg=fuel_burned,
        endurance_h=t / 3600.0,
        final_soc=soc,
        mission_avg_efficiency=mission_avg_eff,
        degradation_proxy=degradation,
        total_mass_kg=total_mass,
        history=history,
        diagnostics=diagnostics,
        fault_events=[event.to_dict() for event in fault_manager.events],
        environment_effects=environment_effects.__dict__,
    )


def climb_energy_balance(
    config: HardwareConfig,
    ems_policy: Any,
    mission: MissionProfile | None = None,
    assumptions: ModelAssumptions | None = None,
) -> Dict[str, float]:
    """Return a sanity-check energy balance for the climb segment."""

    mission = mission or MissionProfile()
    assumptions = assumptions or ModelAssumptions()
    if hasattr(ems_policy, "reset"):
        ems_policy.reset(config, mission, assumptions)
    p_shaft = 105.0
    dt_h = mission.climb_s / 3600.0
    motor_allocation = distribute_propulsion_power(p_shaft, config.motors, assumptions)
    motor_eta = motor_allocation.combined_efficiency
    source_required_kw = dc_bus_input_required(
        motor_allocation.total_electrical_input_kw,
        assumptions,
    )
    state = {
        "time_s": mission.takeoff_s,
        "segment": "Climb",
        "demand_kw": p_shaft,
        "source_required_kw": source_required_kw,
        "soc": 1.0,
        "fuel_remaining_kg": config.fuel_mass_kg,
        "config": config,
        "assumptions": assumptions,
    }
    gen_kw = min(float(ems_policy.command_generator_kw(state)), config.generator_rating_kw)
    batt_kw = source_required_kw - gen_kw
    return {
        "climb_duration_h": dt_h,
        "shaft_energy_kwh": p_shaft * dt_h,
        "dc_source_required_kwh": source_required_kw * dt_h,
        "generator_electric_kwh": gen_kw * dt_h,
        "battery_terminal_kwh": batt_kw * dt_h,
        "motor_inverter_eta": motor_eta,
        "motor_electrical_demand_kw": motor_allocation.total_electrical_input_kw,
        "motor_combined_output_kw": motor_allocation.combined_output_kw,
        "motor_count": config.motor_count,
        "installed_motor_rated_power_kw": motor_allocation.installed_rated_power_kw,
        "installed_motor_peak_power_kw": motor_allocation.installed_peak_power_kw,
        "bus_eta": 1.0 - assumptions.bus_loss_frac,
    }

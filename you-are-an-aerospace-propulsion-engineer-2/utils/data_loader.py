"""Cached adapters between Streamlit pages and the simulation backend."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any, Dict, Tuple

import pandas as pd
import streamlit as st

from ems import make_ems
from mission_sim import MissionProfile, SimulationResult, simulate_mission
from models import (
    EPS,
    HardwareConfig,
    ModelAssumptions,
    MotorConfig,
    dc_bus_input_required,
    distribute_propulsion_power,
    generator_efficiency,
)
from optimize import OptimizationConfig, run_optimization
from battery.pack import BatteryPackConfig, size_pack


OUTPUT_DIR = Path("outputs")
PARETO_PATH = OUTPUT_DIR / "pareto_front.csv"
SENSITIVITY_PATH = OUTPUT_DIR / "sensitivity_fixed_baseline.csv"


EMS_LABEL_TO_TIER = {
    "Rule-Based": 1,
    "ECMS": 2,
    "Offline-Optimal": 3,
}


def default_config() -> Dict[str, Any]:
    """Return dashboard defaults aligned with the conceptual baseline."""

    return {
        "turbine_rating_kw": 60.0,
        "generator_rating_kw": 65.0,
        "battery_capacity_kwh": 24.0,
        "battery_peak_power_kw": 65.0,
        "fuel_mass_kg": 80.0,
        "ems_label": "Rule-Based",
        "generator_setpoint_kw": 58.0,
        "target_soc_low": 0.35,
        "target_soc_high": 0.90,
        "max_charge_c_rate": 1.0,
        "ecms_equivalence_factor": 0.22,
        "battery_profile_id": "NMC_21700",
        "battery_series_cells": 28,
        "battery_parallel_cells": 48,
        "charging_mode": "CC-CV",
        "motor_count": 1,
        "motor_configs": [
            {
                "motor_id": "M1",
                "rated_power_kw": 120.0,
                "peak_power_kw": 120.0,
                "efficiency": None,
                "max_rpm": 6000.0,
                "mass_kg": None,
                "propeller_diameter_m": None,
                "propeller_pitch_m": None,
                "propeller_blade_count": 2,
            }
        ],
    }


def ensure_session_defaults() -> None:
    """Initialize shared Streamlit session values once."""

    st.session_state.setdefault("theme_mode", "Dark")
    selected_config = st.session_state.setdefault("selected_config", default_config())
    defaults = default_config()
    for key, value in defaults.items():
        selected_config.setdefault(key, value)
    st.session_state.setdefault("last_simulation", None)
    st.session_state.setdefault("last_history_df", None)


def _adjust_config_to_mission(cfg: HardwareConfig, mission: MissionProfile, assumptions: ModelAssumptions) -> HardwareConfig:
    """Scale generator and battery ratings so the selected hardware can satisfy the mission peaks."""

    adjusted = cfg
    for segment in [*mission.fixed_segments(), mission.loiter_segment(), *mission.terminal_segments()]:
        if segment.duration_s is None:
            continue
        demand_kw = float(segment.power_kw)
        motor_allocation = distribute_propulsion_power(
            demand_kw,
            adjusted.motors,
            assumptions,
        )
        load_dc_kw = motor_allocation.total_electrical_input_kw
        source_required_kw = dc_bus_input_required(load_dc_kw, assumptions)

        min_gen_kw = max(0.0, source_required_kw - adjusted.battery_peak_power_kw)
        min_batt_peak_kw = max(0.0, source_required_kw - adjusted.generator_rating_kw)
        if adjusted.generator_rating_kw < min_gen_kw:
            adjusted = replace(adjusted, generator_rating_kw=float(min_gen_kw))
        if adjusted.battery_peak_power_kw < min_batt_peak_kw:
            adjusted = replace(adjusted, battery_peak_power_kw=float(min_batt_peak_kw))

        gen_eta = generator_efficiency(adjusted.generator_rating_kw, adjusted.generator_rating_kw, assumptions)
        required_turbine_kw = adjusted.generator_rating_kw / max(gen_eta, EPS)
        if adjusted.turbine_rating_kw < required_turbine_kw:
            adjusted = replace(adjusted, turbine_rating_kw=float(required_turbine_kw))

    return adjusted


def config_from_state(config_state: Dict[str, Any]) -> Tuple[HardwareConfig, Any]:
    """Build backend hardware and EMS objects from dashboard state."""

    tier = EMS_LABEL_TO_TIER.get(config_state.get("ems_label", "Rule-Based"), 1)
    assumptions = ModelAssumptions()
    motor_count = max(1, int(config_state.get("motor_count", 1)))
    motor_states = config_state.get("motor_configs", [])
    motors = []
    for index in range(motor_count):
        motor_state = motor_states[index] if index < len(motor_states) else {}
        rated_power_kw = float(motor_state.get("rated_power_kw", 120.0))
        motors.append(
            MotorConfig(
                motor_id=str(motor_state.get("motor_id", f"M{index + 1}")),
                rated_power_kw=rated_power_kw,
                peak_power_kw=float(motor_state.get("peak_power_kw", rated_power_kw)),
                efficiency=(
                    float(motor_state["efficiency"])
                    if motor_state.get("efficiency") is not None
                    else None
                ),
                max_rpm=float(motor_state.get("max_rpm", 6000.0)),
                mass_kg=(
                    float(motor_state["mass_kg"])
                    if motor_state.get("mass_kg") is not None
                    else None
                ),
                propeller_diameter_m=(
                    float(motor_state["propeller_diameter_m"])
                    if motor_state.get("propeller_diameter_m") is not None
                    else None
                ),
                propeller_pitch_m=(
                    float(motor_state["propeller_pitch_m"])
                    if motor_state.get("propeller_pitch_m") is not None
                    else None
                ),
                propeller_blade_count=int(motor_state.get("propeller_blade_count", 2)),
            )
        )
    cfg = HardwareConfig(
        turbine_rating_kw=float(config_state["turbine_rating_kw"]),
        generator_rating_kw=float(config_state["generator_rating_kw"]),
        battery_capacity_kwh=float(config_state["battery_capacity_kwh"]),
        battery_peak_power_kw=float(config_state["battery_peak_power_kw"]),
        fuel_mass_kg=float(config_state["fuel_mass_kg"]),
        motors=tuple(motors),
    )
    cfg = _adjust_config_to_mission(cfg, MissionProfile(), assumptions)
    ems = make_ems(
        tier=tier,
        generator_setpoint_kw=float(config_state.get("generator_setpoint_kw", 58.0)),
        target_soc_low=float(config_state.get("target_soc_low", 0.35)),
        target_soc_high=float(config_state.get("target_soc_high", 0.90)),
        max_charge_c_rate=float(config_state.get("max_charge_c_rate", 1.0)),
        equivalence_factor_kg_per_kwh=float(config_state.get("ecms_equivalence_factor", 0.22)),
    )
    return cfg, ems


def battery_pack_from_state(config_state: Dict[str, Any]) -> BatteryPackConfig:
    """Build a validated pack model from dashboard configuration."""
    return BatteryPackConfig(
        profile_id=str(config_state.get("battery_profile_id", "NMC_21700")),
        series_cells=int(config_state.get("battery_series_cells", 28)),
        parallel_cells=int(config_state.get("battery_parallel_cells", 48)),
        max_discharge_c_rate=float(config_state.get("battery_max_discharge_c_rate", 3.0)),
        max_charge_c_rate=float(config_state.get("max_charge_c_rate", 1.0)),
        ambient_temperature_c=float(config_state.get("ambient_temperature_c", 25.0)),
        max_pack_current_a=float(config_state["max_pack_current_a"]) if config_state.get("max_pack_current_a") else None,
        enclosure_fraction=float(config_state.get("enclosure_mass_fraction", 0.08)),
        busbar_fraction=float(config_state.get("busbar_mass_fraction", 0.01)),
        wiring_fraction=float(config_state.get("wiring_mass_fraction", 0.02)),
        insulation_fraction=float(config_state.get("insulation_mass_fraction", 0.02)),
        bms_fraction=float(config_state.get("bms_mass_fraction", 0.02)),
        thermal_capacity_j_per_k=float(config_state.get("thermal_capacity_j_per_k", 120000.0)),
        thermal_resistance_k_per_w=float(config_state.get("thermal_resistance_k_per_w", 0.08)),
        cooling_power_w=float(config_state.get("cooling_power_w", 0.0)),
        balancing_threshold_v=float(config_state.get("balancing_threshold_v", 0.015)),
        balancing_current_a=float(config_state.get("balancing_current_a", 0.05)),
        charging_mode=str(config_state.get("charging_mode", "CC-CV")),
        initial_soh=float(config_state.get("initial_battery_soh", 1.0)),
        cell_spec_overrides=tuple(sorted((str(k), float(v)) for k, v in config_state.get("cell_spec_overrides", {}).items())),
    )


def _history_to_frame(history: Dict[str, Any]) -> pd.DataFrame:
    df = pd.DataFrame(
        {
            key: list(values)
            for key, values in history.items()
        }
    )
    if not df.empty:
        df["time_h"] = df["time_s"] / 3600.0
        df["battery_discharge_kw"] = df["battery_kw"].clip(lower=0.0)
        df["battery_charge_kw"] = (-df["battery_kw"].clip(upper=0.0))
    return df


def _result_summary(result: SimulationResult) -> Dict[str, Any]:
    return {
        "success": result.success,
        "first_violation": result.first_violation or "",
        "fuel_burned_kg": result.fuel_burned_kg,
        "endurance_h": result.endurance_h,
        "final_soc": result.final_soc,
        "mission_avg_efficiency": result.mission_avg_efficiency,
        "degradation_proxy": result.degradation_proxy,
        "total_mass_kg": result.total_mass_kg,
        "diagnostics": result.diagnostics,
    }


@st.cache_data(show_spinner=False)
def run_simulation_cached(config_state: Dict[str, Any]) -> Tuple[Dict[str, Any], pd.DataFrame]:
    """Run and cache a one-Hz mission simulation."""

    cfg, ems = config_from_state(config_state)
    pack_cfg = battery_pack_from_state(config_state)
    pack = size_pack(pack_cfg)
    cfg = replace(cfg, battery_capacity_kwh=pack.energy_wh / 1000.0)
    result = simulate_mission(cfg, ems, mission=MissionProfile(), assumptions=ModelAssumptions(), battery_pack=pack_cfg)
    summary = _result_summary(result)
    summary["battery_pack"] = {
        "chemistry": pack.profile.chemistry, "profile": pack.profile.name,
        "configuration": pack.configuration, "cell_count": pack.cell_count,
        "nominal_voltage_v": pack.nominal_voltage_v, "max_voltage_v": pack.max_voltage_v,
        "min_voltage_v": pack.min_voltage_v, "capacity_ah": pack.capacity_ah,
        "energy_wh": pack.energy_wh, "mass_kg": pack.pack_mass_kg,
        "max_discharge_power_kw": pack.max_discharge_power_w / 1000.0,
        "initial_soh": float(config_state.get("initial_battery_soh", 1.0)),
    }
    return summary, _history_to_frame(result.history)


@st.cache_data(show_spinner=False)
def load_pareto_csv(path: str = str(PARETO_PATH)) -> pd.DataFrame:
    """Load Pareto front if it exists, otherwise return an empty frame."""

    csv_path = Path(path)
    if not csv_path.exists():
        return pd.DataFrame()
    return pd.read_csv(csv_path)


@st.cache_data(show_spinner=False)
def load_sensitivity_csv(path: str = str(SENSITIVITY_PATH)) -> pd.DataFrame:
    """Load sensitivity output if it exists, otherwise return an empty frame."""

    csv_path = Path(path)
    if not csv_path.exists():
        return pd.DataFrame()
    return pd.read_csv(csv_path)


@st.cache_resource(show_spinner=False)
def run_optimization_cached(population_size: int, generations: int, seed: int) -> pd.DataFrame:
    """Run NSGA-II only when the caller explicitly requests it."""

    opt_cfg = OptimizationConfig(
        population_size=int(population_size),
        generations=int(generations),
        seed=int(seed),
        output_dir=str(OUTPUT_DIR),
    )
    pareto, _ = run_optimization(opt_cfg)
    load_pareto_csv.clear()
    return pareto


def pareto_row_to_config(row: pd.Series) -> Dict[str, Any]:
    """Convert an optimizer row into dashboard configuration state."""

    tier = int(row.get("ems_tier", 1))
    label = {1: "Rule-Based", 2: "ECMS", 3: "Offline-Optimal"}.get(tier, "Rule-Based")
    cfg = default_config()
    for key in [
        "turbine_rating_kw",
        "generator_rating_kw",
        "battery_capacity_kwh",
        "battery_peak_power_kw",
        "fuel_mass_kg",
        "generator_setpoint_kw",
        "target_soc_low",
        "target_soc_high",
        "max_charge_c_rate",
        "battery_series_cells",
        "battery_parallel_cells",
    ]:
        if key in row and pd.notna(row[key]):
            cfg[key] = float(row[key])
    if "ecms_equivalence_factor" in row and pd.notna(row["ecms_equivalence_factor"]):
        cfg["ecms_equivalence_factor"] = float(row["ecms_equivalence_factor"])
    if "battery_profile_id" in row and pd.notna(row["battery_profile_id"]):
        cfg["battery_profile_id"] = str(row["battery_profile_id"])
    cfg["ems_label"] = label
    return cfg


def mission_csv_bytes(history_df: pd.DataFrame) -> bytes:
    return history_df.to_csv(index=False).encode("utf-8")


def pareto_csv_bytes(pareto_df: pd.DataFrame) -> bytes:
    return pareto_df.to_csv(index=False).encode("utf-8")

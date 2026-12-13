"""Reliability and environmental mission analysis page."""

from __future__ import annotations

from typing import Any, Dict, List

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components.theme import plotly_template
from environment.environment_models import (
    ENVIRONMENT_PRESETS,
    EnvironmentConditions,
)
from failure.fault_library import FAULT_LIBRARY
from failure.fault_models import FaultSpec
from mission_sim import MissionProfile, simulate_mission
from models import ModelAssumptions
from utils.data_loader import (
    battery_pack_from_state,
    config_from_state,
)


def _fault_dict(spec: FaultSpec) -> Dict[str, Any]:
    return {
        "fault_id": spec.fault_id,
        "component": spec.component_type,
        "component_id": spec.component_id or "",
        "fault_type": spec.fault_type,
        "activation_time_s": spec.activation_time_s,
        "phase": spec.mission_phase or "Any",
        "duration_s": spec.duration_s,
        "severity": spec.severity,
        "transient": spec.transient,
    }


def _environment_for(
    scenario: str,
    ambient_temperature_c: float,
    altitude_m: float,
    icing_severity: float,
) -> EnvironmentConditions:
    if scenario == "custom":
        return EnvironmentConditions(
            ambient_temperature_c=ambient_temperature_c,
            altitude_m=altitude_m,
            icing_severity=icing_severity,
            scenario="custom",
        )
    preset = ENVIRONMENT_PRESETS[scenario]
    return EnvironmentConditions(
        ambient_temperature_c=ambient_temperature_c,
        altitude_m=altitude_m,
        relative_humidity=preset.relative_humidity,
        icing_severity=icing_severity,
        scenario=scenario,
    )


def _run_mission(
    config_state: Dict[str, Any],
    environment: EnvironmentConditions,
    faults: List[FaultSpec],
    tier: int,
) -> Any:
    cfg, _ = config_from_state(config_state)
    from ems import make_ems

    ems = make_ems(
        tier=tier,
        generator_setpoint_kw=float(config_state.get("generator_setpoint_kw", 58.0)),
        target_soc_low=float(config_state.get("target_soc_low", 0.35)),
        target_soc_high=float(config_state.get("target_soc_high", 0.90)),
        max_charge_c_rate=float(config_state.get("max_charge_c_rate", 1.0)),
        equivalence_factor_kg_per_kwh=float(
            config_state.get("ecms_equivalence_factor", 0.22)
        ),
    )
    return simulate_mission(
        cfg,
        ems,
        mission=MissionProfile(),
        assumptions=ModelAssumptions(),
        battery_pack=battery_pack_from_state(config_state),
        environment=environment,
        faults=faults,
    )


def _history_frame(result: Any) -> pd.DataFrame:
    frame = pd.DataFrame(
        {
            key: list(values)
            for key, values in result.history.items()
        }
    )
    if not frame.empty:
        frame["time_h"] = frame["time_s"] / 3600.0
    return frame


def _comparison_row(label: str, result: Any) -> Dict[str, Any]:
    frame = _history_frame(result)
    unmet = (
        float(frame["propulsion_shortfall_kw"].sum()) / 3600.0
        if "propulsion_shortfall_kw" in frame
        else float("nan")
    )
    return {
        "case": label,
        "success": result.success,
        "endurance_h": result.endurance_h,
        "fuel_burned_kg": result.fuel_burned_kg,
        "degradation_proxy": result.degradation_proxy,
        "unmet_propulsion_kwh": unmet,
        "first_violation": result.first_violation or "",
    }


def _telemetry_chart(frame: pd.DataFrame, title: str, columns: List[str]) -> go.Figure:
    fig = go.Figure()
    for column in columns:
        if column in frame:
            fig.add_trace(
                go.Scatter(
                    x=frame["time_h"],
                    y=frame[column],
                    mode="lines",
                    name=column,
                )
            )
    fig.update_layout(
        template=plotly_template(),
        title=title,
        xaxis_title="Mission time (h)",
        height=320,
    )
    return fig


def render() -> None:
    st.title("Reliability & Environmental Analysis")
    st.caption(
        "Run real fault-injected and environmental mission simulations through "
        "the existing Aeropulse powertrain and EMS models."
    )

    config_state = st.session_state.get("selected_config") or {}
    if not config_state:
        st.info("Initialize the hardware configuration from the sidebar first.")
        return

    st.session_state.setdefault("reliability_fault_specs", [])

    st.markdown("### 1. Environmental scenario")
    scenario_options = ["custom", *ENVIRONMENT_PRESETS]
    scenario = st.selectbox("Scenario", scenario_options)
    preset = ENVIRONMENT_PRESETS.get(scenario)
    default_temperature = (
        preset.ambient_temperature_c if preset else 25.0
    )
    default_altitude = preset.altitude_m if preset else 0.0
    default_icing = preset.icing_severity if preset else 0.0
    col1, col2, col3 = st.columns(3)
    ambient = col1.number_input(
        "Ambient temperature (C)",
        min_value=-100.0,
        max_value=100.0,
        value=float(default_temperature),
        step=1.0,
    )
    altitude = col2.number_input(
        "Operating altitude (m)",
        min_value=0.0,
        max_value=12000.0,
        value=float(default_altitude),
        step=100.0,
    )
    icing = col3.slider(
        "Icing severity",
        min_value=0.0,
        max_value=1.0,
        value=float(default_icing),
        step=0.05,
    )
    environment = _environment_for(
        scenario,
        ambient,
        altitude,
        icing,
    )

    st.markdown("### 2. Failure injection")
    component = st.selectbox(
        "Component",
        list(FAULT_LIBRARY),
    )
    fault_type = st.selectbox(
        "Failure type",
        list(FAULT_LIBRARY[component]),
    )
    if component in {"motor", "inverter"}:
        motor_ids = [
            str(motor.get("motor_id", f"M{index + 1}"))
            for index, motor in enumerate(
                config_state.get("motor_configs", [])
            )
        ]
        component_id = st.selectbox(
            "Component ID",
            motor_ids or ["M1"],
        )
    elif component == "sensor":
        component_id = st.selectbox(
            "Sensor ID",
            [
                "soc",
                "fuel",
                "battery_power",
                "generator_power",
                "motor_demand",
                "temperature",
            ],
        )
    else:
        component_id = None

    phase = st.selectbox(
        "Activation phase",
        ["Any", "Takeoff", "Climb", "Cruise", "Loiter", "Descent", "Landing"],
    )
    activation = st.number_input(
        "Activation time (s)",
        min_value=0.0,
        max_value=86400.0,
        value=0.0,
        step=1.0,
    )
    severity = st.slider(
        "Fault severity",
        min_value=0.0,
        max_value=1.0,
        value=1.0,
        step=0.05,
    )
    transient = st.checkbox("Transient fault")
    duration = st.number_input(
        "Duration (s)",
        min_value=1.0,
        max_value=86400.0,
        value=60.0,
        step=1.0,
        disabled=not transient,
    )
    if st.button("Add fault event"):
        fault_id = f"{component}-{fault_type}-{len(st.session_state['reliability_fault_specs']) + 1}"
        spec = FaultSpec(
            fault_id=fault_id,
            component_type=component,
            component_id=component_id,
            fault_type=fault_type,
            activation_time_s=activation,
            mission_phase=None if phase == "Any" else phase,
            duration_s=duration if transient else None,
            severity=severity,
            transient=transient,
        )
        st.session_state["reliability_fault_specs"].append(spec)
        st.rerun()

    specs = st.session_state["reliability_fault_specs"]
    if specs:
        st.dataframe(
            pd.DataFrame([_fault_dict(spec) for spec in specs]),
            width="stretch",
            hide_index=True,
        )
        remove_id = st.selectbox(
            "Remove fault",
            [spec.fault_id for spec in specs],
        )
        if st.button("Remove selected fault"):
            st.session_state["reliability_fault_specs"] = [
                spec for spec in specs if spec.fault_id != remove_id
            ]
            st.rerun()
    else:
        st.caption("No fault events configured.")

    st.markdown("### 3. Simulation controls")
    compare_ems = st.checkbox("Compare all existing EMS strategies")
    run_selected = st.button("Run baseline and fault-injected mission")
    run_scenarios = st.button("Compare environmental scenarios")

    if run_selected:
        tiers = [1, 2, 3] if compare_ems else [1]
        with st.spinner("Running real mission simulations..."):
            rows = []
            results = {}
            for tier in tiers:
                baseline = _run_mission(
                    config_state,
                    EnvironmentConditions(),
                    [],
                    tier,
                )
                degraded = _run_mission(
                    config_state,
                    environment,
                    specs,
                    tier,
                )
                rows.extend([
                    _comparison_row(f"Tier {tier} baseline", baseline),
                    _comparison_row(f"Tier {tier} degraded", degraded),
                ])
                results[f"tier-{tier}-baseline"] = baseline
                results[f"tier-{tier}-degraded"] = degraded
            st.session_state["reliability_results"] = {
                "rows": rows,
                "results": results,
                "selected": results[
                    f"tier-{tiers[-1]}-degraded"
                ],
            }

    if run_scenarios:
        with st.spinner("Comparing environmental scenarios..."):
            scenario_results = {}
            for name in ENVIRONMENT_PRESETS:
                scenario_results[name] = _run_mission(
                    config_state,
                    ENVIRONMENT_PRESETS[name],
                    specs,
                    1,
                )
            st.session_state["reliability_scenario_results"] = scenario_results

    stored = st.session_state.get("reliability_results")
    if stored:
        st.markdown("### 4. Baseline versus degraded operation")
        st.dataframe(
            pd.DataFrame(stored["rows"]),
            width="stretch",
            hide_index=True,
        )
        selected = stored["selected"]
        frame = _history_frame(selected)
        if not frame.empty:
            st.plotly_chart(
                _telemetry_chart(
                    frame,
                    "Required versus available propulsion",
                    [
                        "required_propulsion_kw",
                        "available_propulsion_kw",
                        "propulsion_shortfall_kw",
                    ],
                ),
                width="stretch",
            )
            st.plotly_chart(
                _telemetry_chart(
                    frame,
                    "Battery SOC and temperature",
                    ["soc", "battery_temperature_c"],
                ),
                width="stretch",
            )
            st.plotly_chart(
                _telemetry_chart(
                    frame,
                    "Generator and battery power",
                    [
                        "generator_kw",
                        "battery_kw",
                        "battery_available_discharge_kw",
                    ],
                ),
                width="stretch",
            )
            st.plotly_chart(
                _telemetry_chart(
                    frame,
                    "DC bus voltage",
                    ["dc_bus_voltage_v"],
                ),
                width="stretch",
            )

        st.markdown("#### Fault event timeline")
        if selected.fault_events:
            st.dataframe(
                pd.DataFrame(selected.fault_events),
                width="stretch",
                hide_index=True,
            )
        else:
            st.caption("No fault activation or recovery event occurred.")

        st.markdown("#### Mission feasibility")
        if selected.success:
            st.success("Mission completed under the selected conditions.")
        else:
            st.error(selected.first_violation or "Mission infeasible.")

    scenario_results = st.session_state.get("reliability_scenario_results")
    if scenario_results:
        st.markdown("### 5. Environmental scenario comparison")
        rows = [
            _comparison_row(name, result)
            for name, result in scenario_results.items()
        ]
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)


render()

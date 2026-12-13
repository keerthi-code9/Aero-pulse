"""Streamlit dashboard entry point and page router."""

from __future__ import annotations

import streamlit as st
import streamlit.components.v1 as components

from components.theme import inject_css
from utils.data_loader import EMS_LABEL_TO_TIER, default_config, ensure_session_defaults
from battery.chemistry import CELL_PROFILES
from battery.pack import BatteryPackConfig, size_pack


st.set_page_config(
    page_title="Hybrid UAV Propulsion Dashboard",
    layout="wide",
    initial_sidebar_state="expanded",
)

ensure_session_defaults()

# CRITICAL: Initialize sidebar toggle state in session_state
if "sidebar_toggle_state" not in st.session_state:
    st.session_state["sidebar_toggle_state"] = True

# Inject CSS FIRST (before any UI elements)
inject_css()

# ---------------------------------------------------------------------------
# Sidebar toggle button
# ---------------------------------------------------------------------------
# NOTE: Styling Streamlit's native [data-testid="stSidebarCollapseButton"]
# with `position: fixed` does NOT reliably keep it on screen. Streamlit
# animates the sidebar's collapse/expand using a CSS `transform` on an
# ancestor of that button. Any ancestor with a `transform` creates a new
# "containing block" for descendants that are `position: fixed`, which means
# the button ends up fixed *relative to the animated sidebar wrapper*, not
# the viewport. That's why it appears briefly and then gets dragged off
# screen / clipped as soon as the collapse transition finishes.
#
# Newer Streamlit versions also swap between two different elements
# depending on state - [data-testid="stSidebarCollapseButton"] (sidebar
# open) and [data-testid="stSidebarCollapsedControl"] (sidebar collapsed) -
# so styling only one of them leaves the other unstyled.
#
# Fix: inject a completely independent button directly onto <body>, outside
# the sidebar's transformed subtree, and have it simply trigger a click on
# whichever native toggle control currently exists.
components.html(
    """
    <script>
    const doc = window.parent.document;

    function createToggle() {
        if (doc.getElementById('custom-sidebar-toggle')) return;

        const btn = doc.createElement('button');
        btn.id = 'custom-sidebar-toggle';
        btn.innerHTML = '&#9776;';
        btn.title = 'Toggle sidebar';
        btn.style.cssText = `
            position: fixed;
            top: 1rem;
            left: 1rem;
            z-index: 2147483647;
            width: 40px;
            height: 40px;
            border-radius: 6px;
            background: var(--dash-panel-2, #1e2530);
            border: 1px solid var(--dash-border, #333);
            color: var(--dash-text, #fff);
            cursor: pointer;
            font-size: 18px;
            line-height: 1;
            display: flex;
            align-items: center;
            justify-content: center;
        `;
        btn.addEventListener('mouseenter', function () {
            btn.style.background = 'var(--dash-primary, #3b82f6)';
            btn.style.borderColor = 'var(--dash-primary, #3b82f6)';
        });
        btn.addEventListener('mouseleave', function () {
            btn.style.background = 'var(--dash-panel-2, #1e2530)';
            btn.style.borderColor = 'var(--dash-border, #333)';
        });
        btn.addEventListener('click', function () {
            const native =
                doc.querySelector('[data-testid="stSidebarCollapseButton"] button') ||
                doc.querySelector('[data-testid="stSidebarCollapsedControl"] button') ||
                doc.querySelector('[data-testid="stSidebarCollapseButton"]') ||
                doc.querySelector('[data-testid="stSidebarCollapsedControl"]');
            if (native) native.click();
        });

        doc.body.appendChild(btn);
    }

    createToggle();

    // Streamlit re-renders parts of the DOM on every rerun; make sure our
    // button survives / gets re-added if it's ever removed.
    const observer = new MutationObserver(createToggle);
    observer.observe(doc.body, { childList: true, subtree: true });
    </script>
    """,
    height=0,
    width=0,
)

st.markdown(
    """
    <style>
    /* Sidebar background and styling.
       NOTE: intentionally NOT using position:fixed here - that takes the
       sidebar out of normal document flow, which is what caused it to
       overlap/float on top of the main content instead of pushing it over.
       Streamlit's default (static/relative) sidebar layout already handles
       push-over behavior correctly, so we only need cosmetic styling. */
    section[data-testid="stSidebar"] {
        background: var(--dash-panel);
        border-right: 1px solid var(--dash-border);
    }

    section[data-testid="stSidebar"] * {
        color: var(--dash-text);
    }
    </style>
    """,
    unsafe_allow_html=True,
)

with st.sidebar:
    st.markdown("## Propulsion Dashboard")
    st.session_state["theme_mode"] = st.radio(
        "Theme",
        ["Dark", "Light"],
        index=["Dark", "Light"].index(st.session_state.get("theme_mode", "Dark")),
        horizontal=True,
    )


def sidebar_configuration() -> None:
    """Shared hardware and EMS input panel."""

    cfg = st.session_state["selected_config"]
    with st.sidebar:
        st.markdown("### Hardware Configuration")
        cfg["turbine_rating_kw"] = st.number_input(
            "Turbine rating (kW)",
            min_value=30.0,
            max_value=120.0,
            value=float(cfg["turbine_rating_kw"]),
            step=1.0,
        )
        cfg["generator_rating_kw"] = st.number_input(
            "Generator rating (kW)",
            min_value=30.0,
            max_value=130.0,
            value=float(cfg["generator_rating_kw"]),
            step=1.0,
        )
        cfg["battery_peak_power_kw"] = st.number_input(
            "Battery electrical power ceiling (kW)",
            min_value=10.0,
            max_value=180.0,
            value=float(cfg["battery_peak_power_kw"]),
            step=1.0,
        )
        cfg["fuel_mass_kg"] = st.number_input(
            "Fuel mass (kg)",
            min_value=1.0,
            max_value=250.0,
            value=float(cfg["fuel_mass_kg"]),
            step=1.0,
        )

        st.markdown("### Motor Configuration")
        motor_count = int(cfg.get("motor_count", 1))
        motor_count_options = [1, 2, 3, 4, "Custom"]
        current_choice = motor_count if motor_count in (1, 2, 3, 4) else "Custom"
        count_choice = st.selectbox(
            "Number of propulsion motors",
            motor_count_options,
            index=motor_count_options.index(current_choice),
        )
        if count_choice == "Custom":
            motor_count = st.number_input(
                "Custom motor count",
                min_value=5,
                max_value=32,
                value=max(5, motor_count),
                step=1,
            )
        else:
            motor_count = int(count_choice)
        cfg["motor_count"] = motor_count

        default_motor = default_config()["motor_configs"][0]
        motor_configs = cfg.setdefault("motor_configs", [])
        while len(motor_configs) < motor_count:
            motor_configs.append(dict(default_motor, motor_id=f"M{len(motor_configs) + 1}"))

        for index in range(motor_count):
            motor = motor_configs[index]
            with st.expander(f"Motor {index + 1} configuration", expanded=index == 0):
                motor["motor_id"] = st.text_input(
                    "Motor ID",
                    value=str(motor.get("motor_id", f"M{index + 1}")),
                    key=f"motor_id_{index}",
                ).strip() or f"M{index + 1}"
                motor["rated_power_kw"] = st.number_input(
                    "Rated power (kW)",
                    min_value=0.1,
                    max_value=1000.0,
                    value=float(motor.get("rated_power_kw", 120.0)),
                    step=1.0,
                    key=f"motor_rated_{index}",
                )
                motor["peak_power_kw"] = st.number_input(
                    "Peak power (kW)",
                    min_value=0.1,
                    max_value=1000.0,
                    value=float(motor.get("peak_power_kw", motor["rated_power_kw"])),
                    step=1.0,
                    key=f"motor_peak_{index}",
                )
                use_custom_efficiency = st.checkbox(
                    "Use custom motor efficiency",
                    value=motor.get("efficiency") is not None,
                    key=f"motor_efficiency_enabled_{index}",
                )
                if use_custom_efficiency:
                    motor["efficiency"] = st.number_input(
                        "Motor efficiency",
                        min_value=0.50,
                        max_value=1.00,
                        value=float(motor.get("efficiency") or 0.92),
                        step=0.01,
                        key=f"motor_efficiency_{index}",
                    )
                else:
                    motor["efficiency"] = None
                motor["max_rpm"] = st.number_input(
                    "Maximum RPM",
                    min_value=1.0,
                    max_value=100000.0,
                    value=float(motor.get("max_rpm", 6000.0)),
                    step=100.0,
                    key=f"motor_max_rpm_{index}",
                )
                use_custom_mass = st.checkbox(
                    "Use custom motor mass",
                    value=motor.get("mass_kg") is not None,
                    key=f"motor_mass_enabled_{index}",
                )
                if use_custom_mass:
                    motor["mass_kg"] = st.number_input(
                        "Motor mass (kg)",
                        min_value=0.1,
                        max_value=1000.0,
                        value=float(motor.get("mass_kg") or 24.0),
                        step=0.1,
                        key=f"motor_mass_{index}",
                    )
                else:
                    motor["mass_kg"] = None

                st.caption("Optional propeller specifications")
                diameter_m = st.number_input(
                    "Propeller diameter (m)",
                    min_value=0.0,
                    max_value=10.0,
                    value=float(motor.get("propeller_diameter_m") or 0.0),
                    step=0.1,
                    key=f"propeller_diameter_{index}",
                )
                pitch_m = st.number_input(
                    "Propeller pitch (m)",
                    min_value=0.0,
                    max_value=10.0,
                    value=float(motor.get("propeller_pitch_m") or 0.0),
                    step=0.1,
                    key=f"propeller_pitch_{index}",
                )
                motor["propeller_diameter_m"] = diameter_m if diameter_m > 0.0 else None
                motor["propeller_pitch_m"] = pitch_m if pitch_m > 0.0 else None
                motor["propeller_blade_count"] = st.number_input(
                    "Propeller blade count",
                    min_value=1,
                    max_value=12,
                    value=int(motor.get("propeller_blade_count", 2)),
                    step=1,
                    key=f"propeller_blades_{index}",
                )

        cfg["motor_configs"] = motor_configs

        st.markdown("### Battery Pack Configuration")
        profile_ids = list(CELL_PROFILES)
        cfg["battery_profile_id"] = st.selectbox(
            "Representative cell profile", profile_ids,
            index=profile_ids.index(cfg.get("battery_profile_id", "NMC_21700")),
            format_func=lambda key: CELL_PROFILES[key].name,
        )
        cfg["battery_series_cells"] = st.number_input(
            "Cells in series (Ns)", min_value=1, max_value=160,
            value=int(cfg.get("battery_series_cells", 28)), step=1,
        )
        cfg["battery_parallel_cells"] = st.number_input(
            "Cells in parallel (Np)", min_value=1, max_value=300,
            value=int(cfg.get("battery_parallel_cells", 48)), step=1,
        )
        cfg["battery_max_discharge_c_rate"] = st.number_input(
            "Maximum discharge C-rate", min_value=0.1, max_value=20.0,
            value=float(cfg.get("battery_max_discharge_c_rate", 3.0)), step=0.1,
        )
        cfg["charging_mode"] = st.selectbox("Charging profile", ["CC", "CV", "CC-CV"], index=["CC", "CV", "CC-CV"].index(cfg.get("charging_mode", "CC-CV")))
        cfg["max_pack_current_enabled"] = st.checkbox(
            "Set an additional pack current limit", value=bool(cfg.get("max_pack_current_enabled", False)),
        )
        if cfg["max_pack_current_enabled"]:
            cfg["max_pack_current_a"] = st.number_input("Maximum pack current (A)", min_value=1.0, max_value=5000.0, value=float(cfg.get("max_pack_current_a", 1000.0)), step=10.0)
        cfg["ambient_temperature_c"] = st.number_input("Ambient temperature (°C)", min_value=-40.0, max_value=60.0, value=float(cfg.get("ambient_temperature_c", 25.0)), step=1.0)
        cfg["initial_battery_soh"] = st.slider("Starting battery SOH (%)", min_value=50, max_value=100, value=int(round(100 * cfg.get("initial_battery_soh", 1.0))), step=1) / 100.0
        cfg["thermal_capacity_j_per_k"] = st.number_input("Pack thermal capacity (J/K)", min_value=1000.0, max_value=10000000.0, value=float(cfg.get("thermal_capacity_j_per_k", 120000.0)), step=1000.0)
        cfg["thermal_resistance_k_per_w"] = st.number_input("Pack-to-ambient thermal resistance (K/W)", min_value=0.001, max_value=10.0, value=float(cfg.get("thermal_resistance_k_per_w", 0.08)), step=0.01)
        cfg["cooling_power_w"] = st.number_input("Cooling heat removal (W)", min_value=0.0, max_value=100000.0, value=float(cfg.get("cooling_power_w", 0.0)), step=100.0)
        cfg["balancing_threshold_v"] = st.number_input("Balancing threshold (V/cell)", min_value=0.001, max_value=0.2, value=float(cfg.get("balancing_threshold_v", 0.015)), step=0.001, format="%.3f")
        cfg["balancing_current_a"] = st.number_input("Passive balancing current (A/cell)", min_value=0.001, max_value=2.0, value=float(cfg.get("balancing_current_a", 0.05)), step=0.01)
        with st.expander("Pack mass allowances (fraction of cell mass)"):
            for key, label, default_value in [
                ("enclosure_mass_fraction", "Enclosure", 0.08),
                ("busbar_mass_fraction", "Busbars", 0.01),
                ("wiring_mass_fraction", "Wiring", 0.02),
                ("insulation_mass_fraction", "Insulation", 0.02),
                ("bms_mass_fraction", "BMS", 0.02),
            ]:
                cfg[key] = st.number_input(label, min_value=0.0, max_value=0.5, value=float(cfg.get(key, default_value)), step=0.01, key=key)
        with st.expander("Edit representative cell specifications"):
            st.caption("These are user overrides of the selected representative cell profile; replace with supplier datasheet data for detailed design.")
            profile = CELL_PROFILES[cfg["battery_profile_id"]]
            overrides_by_profile = dict(cfg.get("cell_spec_overrides_by_profile", {}))
            overrides = dict(overrides_by_profile.get(cfg["battery_profile_id"], {}))
            fields = {
                "nominal_voltage_v": ("Nominal voltage (V)", 2.0, 5.0),
                "max_charge_voltage_v": ("Maximum charge voltage (V)", 2.0, 5.0),
                "min_discharge_voltage_v": ("Minimum discharge voltage (V)", 1.0, 4.0),
                "capacity_ah": ("Cell capacity (Ah)", 0.1, 100.0),
                "mass_kg": ("Cell mass (kg)", 0.01, 2.0),
                "specific_energy_wh_kg": ("Specific energy (Wh/kg)", 20.0, 800.0),
                "specific_power_w_kg": ("Specific power (W/kg)", 50.0, 5000.0),
                "resistance_ohm": ("Internal resistance (Ω)", 0.0001, 1.0),
                "charge_efficiency": ("Charge efficiency", 0.5, 1.0),
                "discharge_efficiency": ("Discharge efficiency", 0.5, 1.0),
                "max_charge_current_a": ("Maximum continuous charge current (A)", 0.1, 1000.0),
                "max_discharge_current_a": ("Maximum continuous discharge current (A)", 0.1, 1000.0),
                "max_pulse_discharge_current_a": ("Maximum pulse discharge current (A)", 0.1, 2000.0),
                "min_temperature_c": ("Minimum temperature (°C)", -50.0, 20.0),
                "max_temperature_c": ("Maximum temperature (°C)", 25.0, 100.0),
                "reference_cycle_life": ("Reference cycle life", 50.0, 20000.0),
            }
            for field_name, (label, low, high) in fields.items():
                val = st.number_input(label, min_value=low, max_value=high, value=float(overrides.get(field_name, getattr(profile, field_name))), key=f"cell_spec_{cfg['battery_profile_id']}_{field_name}")
                if abs(val - getattr(profile, field_name)) > 1e-9:
                    overrides[field_name] = float(val)
                else:
                    overrides.pop(field_name, None)
            cfg["cell_spec_overrides"] = overrides
            overrides_by_profile[cfg["battery_profile_id"]] = overrides
            cfg["cell_spec_overrides_by_profile"] = overrides_by_profile
        pack = size_pack(BatteryPackConfig(
            profile_id=cfg["battery_profile_id"],
            series_cells=int(cfg["battery_series_cells"]),
            parallel_cells=int(cfg["battery_parallel_cells"]),
            max_charge_c_rate=float(cfg.get("max_charge_c_rate", 1.0)),
            max_discharge_c_rate=float(cfg.get("battery_max_discharge_c_rate", 3.0)),
            balancing_threshold_v=float(cfg.get("balancing_threshold_v", 0.015)),
            balancing_current_a=float(cfg.get("balancing_current_a", 0.05)),
            charging_mode=str(cfg.get("charging_mode", "CC-CV")),
            initial_soh=float(cfg.get("initial_battery_soh", 1.0)),
            max_pack_current_a=float(cfg["max_pack_current_a"]) if cfg.get("max_pack_current_enabled") else None,
            enclosure_fraction=float(cfg.get("enclosure_mass_fraction", 0.08)),
            busbar_fraction=float(cfg.get("busbar_mass_fraction", 0.01)),
            wiring_fraction=float(cfg.get("wiring_mass_fraction", 0.02)),
            insulation_fraction=float(cfg.get("insulation_mass_fraction", 0.02)),
            bms_fraction=float(cfg.get("bms_mass_fraction", 0.02)),
            ambient_temperature_c=float(cfg.get("ambient_temperature_c", 25.0)),
            thermal_capacity_j_per_k=float(cfg.get("thermal_capacity_j_per_k", 120000.0)),
            thermal_resistance_k_per_w=float(cfg.get("thermal_resistance_k_per_w", 0.08)),
            cooling_power_w=float(cfg.get("cooling_power_w", 0.0)),
            cell_spec_overrides=tuple(sorted((str(k), float(v)) for k, v in cfg.get("cell_spec_overrides", {}).items())),
        ))
        cfg["battery_capacity_kwh"] = pack.energy_wh / 1000.0
        st.caption(
            f"{pack.configuration} · {pack.min_voltage_v:.1f}/{pack.nominal_voltage_v:.1f}/{pack.max_voltage_v:.1f} V min/nom/max · "
            f"{pack.energy_wh / 1000:.2f} kWh · {pack.pack_mass_kg:.1f} kg · "
            f"{pack.max_discharge_power_w / 1000:.1f} kW cell-limited"
        )

        st.markdown("### Energy Management")
        ems_labels = list(EMS_LABEL_TO_TIER)
        cfg["ems_label"] = st.selectbox(
            "EMS tier",
            ems_labels,
            index=ems_labels.index(cfg.get("ems_label", "Rule-Based")),
        )
        cfg["generator_setpoint_kw"] = st.slider(
            "Generator setpoint (kW)",
            min_value=0.0,
            max_value=120.0,
            value=float(cfg.get("generator_setpoint_kw", 58.0)),
            step=1.0,
        )
        soc_low, soc_high = st.slider(
            "Target SoC band",
            min_value=0.20,
            max_value=1.00,
            value=(float(cfg.get("target_soc_low", 0.35)), float(cfg.get("target_soc_high", 0.90))),
            step=0.01,
        )
        cfg["target_soc_low"] = soc_low
        cfg["target_soc_high"] = soc_high
        cfg["max_charge_c_rate"] = st.slider(
            "Max charge C-rate",
            min_value=0.1,
            max_value=3.0,
            value=float(cfg.get("max_charge_c_rate", 1.0)),
            step=0.1,
        )
        cfg["ecms_equivalence_factor"] = st.slider(
            "ECMS equivalence factor (kg/kWh)",
            min_value=0.0,
            max_value=1.0,
            value=float(cfg.get("ecms_equivalence_factor", 0.22)),
            step=0.01,
        )
        st.session_state["selected_config"] = cfg


sidebar_configuration()

pages = [
    st.Page("pages/mission_overview.py", title="1. Mission Overview"),
    st.Page("pages/mission_timeline.py", title="2. Mission Timeline"),
    st.Page("pages/energy_management.py", title="3. Energy Management"),
    st.Page("pages/optimization_pareto.py", title="4. Optimization Explorer"),
    st.Page("pages/sensitivity_analysis.py", title="5. Sensitivity Analysis"),
    st.Page("pages/analytics_dashboard.py", title="6. Analytics Dashboard"),
    st.Page("pages/reliability_environment.py", title="7. Reliability & Environmental"),
    st.Page("pages/design_summary_export.py", title="8. Design Report"),
]

pg = st.navigation(pages, position="sidebar")
pg.run()

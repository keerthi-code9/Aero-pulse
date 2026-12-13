"""Same-mission chemistry comparison with approximately matched bus voltage/energy."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from battery.chemistry import CELL_PROFILES
from battery.pack import BatteryPackConfig, size_pack
from ems import RuleBasedEMS
from mission_sim import MissionProfile, simulate_mission
from models import HardwareConfig, ModelAssumptions


def run_chemistry_comparison(output_path: str | Path = "outputs/battery_chemistry_comparison.csv", *, target_voltage_v: float = 100.0, target_energy_wh: float = 24000.0) -> pd.DataFrame:
    """Simulate all representative profiles at approximately matched voltage and energy."""
    assumptions, mission = ModelAssumptions(), MissionProfile()
    rows = []
    for profile_id, profile in CELL_PROFILES.items():
        ns = max(1, round(target_voltage_v / profile.nominal_voltage_v))
        np_ = max(1, round(target_energy_wh / (ns * profile.nominal_voltage_v * profile.capacity_ah)))
        pack_cfg = BatteryPackConfig(profile_id=profile_id, series_cells=ns, parallel_cells=np_)
        pack = size_pack(pack_cfg)
        hardware = HardwareConfig(
            turbine_rating_kw=110.0, generator_rating_kw=100.0,
            battery_capacity_kwh=pack.energy_wh / 1000.0, battery_peak_power_kw=65.0,
        )
        result = simulate_mission(hardware, RuleBasedEMS(), mission, assumptions, battery_pack=pack_cfg)
        rows.append({
            "profile_id": profile_id, "chemistry": profile.chemistry, "cell_profile": profile.name,
            "pack_configuration": pack.configuration, "cell_count": pack.cell_count,
            "nominal_voltage_v": pack.nominal_voltage_v, "energy_kwh": pack.energy_wh / 1000.0,
            "pack_mass_kg": pack.pack_mass_kg, "max_discharge_power_kw": pack.max_discharge_power_w / 1000.0,
            "mission_success": result.success, "first_violation": result.first_violation or "",
            "endurance_h": result.endurance_h, "fuel_burned_kg": result.fuel_burned_kg,
            "final_soc": result.final_soc, "final_soh": float(result.history["battery_soh"][-1]) if len(result.history["battery_soh"]) else 1.0,
            "max_temperature_c": float(result.history["battery_temperature_c"].max()) if len(result.history["battery_temperature_c"]) else profile.min_temperature_c,
            "protection_events": int(result.history["bms_protection_events"][-1]) if len(result.history["bms_protection_events"]) else 0,
            "efficiency": result.mission_avg_efficiency, "total_aircraft_mass_kg": result.total_mass_kg,
        })
    frame = pd.DataFrame(rows)
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(out, index=False)
    report_path = out.with_suffix(".md")
    report_rows = [
        "# Battery chemistry mission comparison",
        "",
        "All profiles use the same mission, Rule-Based EMS, 110 kW turbine, 100 kW generator, 65 kW battery ceiling and 80 kg fuel load. Packs are sized to approximately 100 V and 24 kWh. Cell values are representative configurable assumptions, not supplier guarantees.",
        "",
        "| Profile | Pack | Energy (kWh) | Pack mass (kg) | Endurance (h) | Fuel (kg) | Max temp (°C) | Aircraft mass (kg) | Success |",
        "|---|---:|---:|---:|---:|---:|---:|---:|:---:|",
    ]
    for row in rows:
        report_rows.append(
            f"| {row['cell_profile']} | {row['pack_configuration']} | {row['energy_kwh']:.2f} | {row['pack_mass_kg']:.1f} | {row['endurance_h']:.3f} | {row['fuel_burned_kg']:.2f} | {row['max_temperature_c']:.1f} | {row['total_aircraft_mass_kg']:.1f} | {'Yes' if row['mission_success'] else 'No'} |"
        )
    report_rows.extend([
        "",
        "The modeled endurance and fuel use are close at matched nominal energy; pack mass and thermal response differ more. The LFP profile is heaviest in this chosen representative set, while the LFP pack runs cooler. These results are comparative model outputs only; they do not demonstrate flight performance or battery qualification.",
        "",
        f"Detailed telemetry and assumptions are in `{out.name}`.",
    ])
    report_path.write_text("\n".join(report_rows) + "\n", encoding="utf-8")
    return frame

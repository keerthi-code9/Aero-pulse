"""Unit and integration checks for the configurable battery models."""

import unittest

import numpy as np

from ai.dataset import chronological_split
from ai.evaluation import classification_metrics, regression_metrics
from ai.anomaly_detection import detect_anomalies
from battery.bms import BatteryManagementSystem
from battery.chemistry import CELL_PROFILES, CellProfile
from battery.degradation import AgeingState, update_ageing
from battery.pack import BatteryPackConfig, size_pack
from battery.thermal import ThermalState, thermal_step
from battery.charging import charging_current_a
from ems import RuleBasedEMS
from mission_sim import MissionProfile, simulate_mission
from models import HardwareConfig
from optimize import OptimizationConfig, evaluate_design


class BatteryTests(unittest.TestCase):
    def test_chemistry_profiles_validate_and_pack_relationships(self) -> None:
        self.assertEqual(set(p.chemistry for p in CELL_PROFILES.values()), {"NMC", "LFP", "LiPo"})
        pack = size_pack(BatteryPackConfig("NMC_21700", 28, 48))
        self.assertEqual(pack.cell_count, 28 * 48)
        self.assertAlmostEqual(pack.nominal_voltage_v, 28 * 3.6)
        self.assertAlmostEqual(pack.capacity_ah, 48 * 5.0)
        self.assertAlmostEqual(pack.energy_wh, pack.nominal_voltage_v * pack.capacity_ah)
        self.assertGreater(pack.pack_mass_kg, pack.cell_mass_kg)

    def test_pack_rejects_invalid_configuration(self) -> None:
        with self.assertRaises(ValueError):
            BatteryPackConfig(series_cells=0)
        with self.assertRaises(ValueError):
            BatteryPackConfig(profile_id="unknown")

    def test_cc_cv_current_respects_voltage_and_current_limits(self) -> None:
        self.assertAlmostEqual(charging_current_a("CC", 20, 90, 100, 15), 15)
        self.assertLess(charging_current_a("CC-CV", 10, 99.5, 100, 15), 10)
        cv = BatteryManagementSystem(BatteryPackConfig("NMC_21700", 28, 48, charging_mode="CV"))
        cc = BatteryManagementSystem(BatteryPackConfig("NMC_21700", 28, 48, charging_mode="CC"))
        cv.state.soc.estimate = cc.state.soc.estimate = 0.98
        cv.step(-5.0, 1)
        cc.step(-5.0, 1)
        self.assertLess(abs(cv._last_current_a), abs(cc._last_current_a))

    def test_bms_current_soc_thermal_and_protection(self) -> None:
        cfg = BatteryPackConfig("NMC_21700", 28, 48)
        bms = BatteryManagementSystem(cfg)
        delivered, reading, events = bms.step(5.0, 1)
        self.assertGreater(delivered, 0)
        self.assertGreater(reading.current_a, 0)
        self.assertLess(reading.soc, 1.0)
        self.assertGreaterEqual(reading.soh, 0.0)
        self.assertTrue(np.isfinite(reading.temperature_c))
        self.assertFalse(any("overvoltage" in e for e in events))
        self.assertEqual(len(reading.cell_voltages_v), 28)
        cold = BatteryManagementSystem(BatteryPackConfig("NMC_21700", 28, 48, ambient_temperature_c=-20))
        delivered, cold_reading, cold_events = cold.step(10.0, 1)
        self.assertEqual(delivered, 0.0)
        self.assertIn("undertemperature protection", cold_events)
        limited = BatteryManagementSystem(BatteryPackConfig("NMC_21700", 28, 48, max_pack_current_a=1.0))
        _, _, limited_events = limited.step(20.0, 1)
        self.assertTrue(any("overcurrent" in e for e in limited_events))
        fault = BatteryManagementSystem(BatteryPackConfig("NMC_21700", 28, 48, short_circuit_fault=True))
        delivered, _, fault_events = fault.step(10.0, 1)
        self.assertEqual(delivered, 0.0)
        self.assertIn("short-circuit fault", fault_events)
        new_pack = BatteryManagementSystem(BatteryPackConfig("NMC_21700", 28, 48, initial_soh=1.0))
        aged_pack = BatteryManagementSystem(BatteryPackConfig("NMC_21700", 28, 48, initial_soh=0.8))
        self.assertLess(aged_pack.available_power_kw()[0], new_pack.available_power_kw()[0])

    def test_passive_balancing_bleeds_high_soc_cells(self) -> None:
        bms = BatteryManagementSystem(BatteryPackConfig("NMC_21700", 8, 2, balancing_threshold_v=0.01, balancing_current_a=0.1))
        bms.state.cell_soc_offsets = [-0.20, 0.20] * 4
        _, reading, events = bms.step(0.0, 60)
        self.assertGreater(bms.state.balancing_energy_j, 0.0)
        self.assertGreater(reading.balancing_loss_w, 0.0)
        self.assertIn("cell imbalance protection", events)

    def test_temperature_and_ageing_respond_to_load(self) -> None:
        cfg = BatteryPackConfig("NMC_21700", 28, 48)
        state = ThermalState(25.0)
        before = state.temperature_c
        after = thermal_step(state, 600, CELL_PROFILES["NMC_21700"], 48, cfg, 10)
        self.assertGreater(after, before)
        age = AgeingState()
        update_ageing(age, 30, 3600, 240, 0.7, 30, CELL_PROFILES["NMC_21700"])
        self.assertGreater(age.capacity_fade, 0)
        self.assertLess(age.soh, 1)

    def test_changing_chemistry_changes_pack_and_mission_outputs(self) -> None:
        results = []
        for profile_id in ("NMC_21700", "LFP_PRISMATIC"):
            profile = CELL_PROFILES[profile_id]
            ns = round(100 / profile.nominal_voltage_v)
            np_ = round(24000 / (ns * profile.nominal_voltage_v * profile.capacity_ah))
            pack_cfg = BatteryPackConfig(profile_id, ns, np_)
            pack = size_pack(pack_cfg)
            hw = HardwareConfig(turbine_rating_kw=110, generator_rating_kw=100, battery_capacity_kwh=pack.energy_wh / 1000, battery_peak_power_kw=65)
            mission = MissionProfile(takeoff_s=1, climb_s=1, cruise_s=1, max_loiter_s=0, descent_s=1, landing_s=1)
            result = simulate_mission(hw, RuleBasedEMS(), mission, battery_pack=pack_cfg)
            results.append((pack.pack_mass_kg, result.total_mass_kg, result.history["battery_temperature_c"][0]))
        self.assertNotEqual(results[0][0], results[1][0])
        self.assertNotEqual(results[0][1], results[1][1])

    def test_battery_aware_mission_records_bms_telemetry(self) -> None:
        mission = MissionProfile(takeoff_s=1, climb_s=1, cruise_s=1, max_loiter_s=0, descent_s=1, landing_s=1)
        result = simulate_mission(HardwareConfig(turbine_rating_kw=110, generator_rating_kw=100), RuleBasedEMS(), mission, battery_pack=BatteryPackConfig())
        for key in ("battery_current_a", "pack_voltage_v", "battery_temperature_c", "battery_soh", "bms_protection_status"):
            self.assertIn(key, result.history)
            self.assertEqual(len(result.history[key]), len(result.history["time_s"]))

    def test_bus_power_balance_has_no_unaccounted_energy(self) -> None:
        mission = MissionProfile(takeoff_s=1, climb_s=1, cruise_s=1, max_loiter_s=0, descent_s=1, landing_s=1)
        hardware = HardwareConfig(turbine_rating_kw=150, generator_rating_kw=125)
        result = simulate_mission(hardware, RuleBasedEMS(), mission, battery_pack=BatteryPackConfig())
        self.assertTrue(result.success, result.first_violation)
        residual = result.history["source_required_kw"] - result.history["generator_kw"] - result.history["battery_kw"]
        self.assertLess(float(np.max(np.abs(residual))), 0.1)

    def test_optimizer_candidate_has_finite_feasibility_constraints(self) -> None:
        x = np.array([80, 85, 65, 80, 1, 58, .35, .9, 1, .22, 1, 28, 48], dtype=float)
        objective, constraints, row = evaluate_design(x, MissionProfile(takeoff_s=1, climb_s=1, cruise_s=1, max_loiter_s=0, descent_s=1, landing_s=1), __import__("models").ModelAssumptions(), OptimizationConfig())
        self.assertEqual(objective.shape, (5,))
        self.assertEqual(constraints.shape, (3,))
        self.assertTrue(np.all(np.isfinite(objective)))
        self.assertTrue(np.all(constraints >= 0))
        self.assertIn("battery_chemistry", row)

    def test_ai_baselines_and_leakage_safe_split_metrics(self) -> None:
        split = chronological_split(100)
        self.assertLess(split.train[-1], split.validation[0])
        self.assertLess(split.validation[-1], split.test[0])
        self.assertAlmostEqual(regression_metrics([1, 2], [1, 3])["MAE"], 0.5)
        self.assertAlmostEqual(classification_metrics([1, 1, 0], [1, 0, 0])["recall"], 0.5)
        self.assertIn("thermal_runaway_risk_warning", detect_anomalies(0.0, 52.0, 10.0, max_temperature_c=55.0))


if __name__ == "__main__":
    unittest.main()

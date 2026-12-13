"""Tests for configurable propulsion motor behavior."""

import unittest

from ems import RuleBasedEMS
from mission_sim import MissionProfile, simulate_mission
from models import (
    HardwareConfig,
    ModelAssumptions,
    MotorConfig,
    distribute_propulsion_power,
    propulsion_mass_kg,
)
from utils.data_loader import config_from_state, default_config


class MotorConfigurationTests(unittest.TestCase):
    def test_default_hardware_keeps_one_motor_baseline(self) -> None:
        config = HardwareConfig()

        self.assertEqual(config.motor_count, 1)
        self.assertEqual(config.motor_rating_kw, 120.0)
        self.assertEqual(config.motors[0].motor_id, "M1")
        self.assertEqual(config.motors[0].rated_power_kw, 120.0)

    def test_dashboard_state_builds_custom_motor_configuration(self) -> None:
        state = default_config()
        state["motor_count"] = 2
        state["motor_configs"] = [
            {
                "motor_id": "Port",
                "rated_power_kw": 60.0,
                "peak_power_kw": 70.0,
                "efficiency": 0.91,
                "max_rpm": 5000.0,
                "mass_kg": 10.0,
                "propeller_diameter_m": 1.2,
                "propeller_pitch_m": 0.4,
                "propeller_blade_count": 3,
            },
            {
                "motor_id": "Starboard",
                "rated_power_kw": 80.0,
                "peak_power_kw": 90.0,
                "efficiency": None,
                "max_rpm": 6000.0,
                "mass_kg": None,
                "propeller_diameter_m": None,
                "propeller_pitch_m": None,
                "propeller_blade_count": 2,
            },
        ]

        config, _ = config_from_state(state)

        self.assertEqual(config.motor_count, 2)
        self.assertEqual(config.motor_rating_kw, 140.0)
        self.assertEqual(config.motors[0].motor_id, "Port")
        self.assertEqual(config.motors[0].efficiency, 0.91)
        self.assertEqual(config.motors[0].propeller_blade_count, 3)

    def test_individual_motor_configuration_and_mass_are_preserved(self) -> None:
        motors = (
            MotorConfig(
                motor_id="Port",
                rated_power_kw=80.0,
                peak_power_kw=90.0,
                efficiency=0.90,
                max_rpm=5000.0,
                mass_kg=10.0,
                propeller_diameter_m=1.5,
                propeller_pitch_m=0.5,
                propeller_blade_count=3,
            ),
            MotorConfig(
                motor_id="Starboard",
                rated_power_kw=100.0,
                peak_power_kw=110.0,
                efficiency=0.92,
                max_rpm=5500.0,
                mass_kg=12.0,
            ),
            MotorConfig(
                motor_id="Center",
                rated_power_kw=120.0,
                peak_power_kw=130.0,
                efficiency=0.94,
                max_rpm=6000.0,
                mass_kg=14.0,
            ),
        )
        config = HardwareConfig(motors=motors)
        masses = propulsion_mass_kg(config, ModelAssumptions())

        self.assertEqual(config.motor_count, 3)
        self.assertEqual(config.motor_rating_kw, 300.0)
        self.assertEqual(masses["motor"], 36.0)
        self.assertAlmostEqual(
            masses["power_electronics"],
            (80.0 + 100.0 + 120.0) / 8.0,
        )
        self.assertEqual(config.motors[0].propeller_diameter_m, 1.5)

    def test_equal_distribution_and_electrical_losses(self) -> None:
        motors = (
            MotorConfig("M1", 80.0, 80.0, efficiency=0.90),
            MotorConfig("M2", 80.0, 80.0, efficiency=0.95),
        )
        allocation = distribute_propulsion_power(
            100.0,
            motors,
            ModelAssumptions(),
        )

        self.assertTrue(allocation.demand_satisfied)
        self.assertFalse(allocation.limit_exceeded)
        self.assertEqual(
            [state.mechanical_output_kw for state in allocation.motor_states],
            [50.0, 50.0],
        )
        self.assertAlmostEqual(
            allocation.total_electrical_input_kw,
            50.0 / 0.90 + 50.0 / 0.95,
        )
        self.assertAlmostEqual(
            sum(state.efficiency_loss_kw for state in allocation.motor_states),
            allocation.total_electrical_input_kw - 100.0,
        )

    def test_distribution_caps_individual_peaks_and_redistributes(self) -> None:
        motors = (
            MotorConfig("M1", 50.0, 50.0, efficiency=0.90),
            MotorConfig("M2", 120.0, 120.0, efficiency=0.90),
            MotorConfig("M3", 120.0, 120.0, efficiency=0.90),
        )
        allocation = distribute_propulsion_power(
            180.0,
            motors,
            ModelAssumptions(),
        )

        self.assertTrue(allocation.demand_satisfied)
        self.assertFalse(allocation.limit_exceeded)
        self.assertEqual(
            [state.mechanical_output_kw for state in allocation.motor_states],
            [50.0, 65.0, 65.0],
        )
        self.assertEqual(
            [state.status for state in allocation.motor_states],
            ["Peak", "Normal", "Normal"],
        )

    def test_demand_above_installed_peak_is_reported(self) -> None:
        motors = (
            MotorConfig("M1", 100.0, 100.0, efficiency=0.90),
            MotorConfig("M2", 100.0, 100.0, efficiency=0.90),
        )
        allocation = distribute_propulsion_power(
            250.0,
            motors,
            ModelAssumptions(),
        )

        self.assertFalse(allocation.demand_satisfied)
        self.assertTrue(allocation.limit_exceeded)
        self.assertEqual(allocation.combined_output_kw, 200.0)

    def test_motor_count_changes_mission_power_calculation(self) -> None:
        mission = MissionProfile(
            takeoff_s=1,
            climb_s=0,
            cruise_s=0,
            descent_s=0,
            landing_s=0,
            max_loiter_s=0,
        )
        single = simulate_mission(
            HardwareConfig(),
            RuleBasedEMS(),
            mission=mission,
            stop_on_violation=False,
        )
        two_motors = HardwareConfig(
            motors=(
                MotorConfig("M1", 120.0, 120.0),
                MotorConfig("M2", 120.0, 120.0),
            )
        )
        dual = simulate_mission(
            two_motors,
            RuleBasedEMS(),
            mission=mission,
            stop_on_violation=False,
        )

        self.assertNotEqual(
            single.history["source_required_kw"][0],
            dual.history["source_required_kw"][0],
        )
        self.assertEqual(
            dual.history["motor_mechanical_output_kw"][0].tolist(),
            [60.0, 60.0],
        )
        self.assertEqual(dual.history["motor_ids"][0].tolist(), ["M1", "M2"])


if __name__ == "__main__":
    unittest.main()

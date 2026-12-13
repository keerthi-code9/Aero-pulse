"""Fault injection and fault-aware mission simulation tests."""

import unittest

from ems import RuleBasedEMS, make_ems
from environment.environment_models import EnvironmentConditions
from failure.fault_manager import FaultManager
from failure.fault_models import FaultSpec
from failure.fault_propagation import propagate_faults
from mission_sim import MissionProfile, simulate_mission
from models import HardwareConfig, ModelAssumptions, MotorConfig
from utils.data_loader import _history_to_frame


def config_for(motor_ratings=(120.0,)) -> HardwareConfig:
    motors = tuple(
        MotorConfig(
            motor_id=f"M{index + 1}",
            rated_power_kw=rating,
            peak_power_kw=rating,
        )
        for index, rating in enumerate(motor_ratings)
    )
    return HardwareConfig(
        turbine_rating_kw=150.0,
        generator_rating_kw=125.0,
        battery_capacity_kwh=24.0,
        battery_peak_power_kw=65.0,
        fuel_mass_kg=80.0,
        motors=motors,
    )


def mission_for(seconds: int = 1) -> MissionProfile:
    return MissionProfile(
        takeoff_s=seconds,
        climb_s=0,
        cruise_s=0,
        descent_s=0,
        landing_s=0,
        max_loiter_s=0,
    )


def ems_for(tier: int = 1):
    return make_ems(tier=tier, generator_setpoint_kw=120.0)


class FaultInjectionTests(unittest.TestCase):
    def test_history_to_frame_handles_nested_mission_telemetry(self) -> None:
        result = simulate_mission(
            config_for(),
            ems_for(),
            mission=mission_for(),
            faults=[],
        )
        frame = _history_to_frame(result.history)
        self.assertEqual(len(frame), 1)
        self.assertIn("motor_mechanical_output_kw", frame.columns)

    def test_normal_mission_is_unchanged_when_faults_are_disabled(self) -> None:
        result = simulate_mission(
            config_for(),
            ems_for(),
            mission=mission_for(),
            faults=[],
        )
        self.assertTrue(result.success, result.first_violation)
        self.assertEqual(result.history["active_fault_ids"][0], [])

    def test_single_motor_failure_changes_available_power_and_feasibility(self) -> None:
        fault = FaultSpec(
            fault_id="m1-shutdown",
            component_type="motor",
            component_id="M1",
            fault_type="motor_shutdown",
        )
        result = simulate_mission(
            config_for((60.0, 60.0)),
            ems_for(),
            mission=mission_for(),
            faults=[fault],
        )
        self.assertFalse(result.success)
        self.assertEqual(result.history["motor_available_peak_power_kw"][0]["M1"], 0.0)
        self.assertGreater(result.history["propulsion_shortfall_kw"][0], 0.0)

    def test_multiple_motor_failures_and_healthy_motor_limits_are_enforced(self) -> None:
        faults = [
            FaultSpec("m1", "motor", "motor_shutdown", component_id="M1"),
            FaultSpec("m2", "motor", "motor_shutdown", component_id="M2"),
        ]
        result = simulate_mission(
            config_for((60.0, 60.0, 60.0)),
            ems_for(),
            mission=mission_for(),
            faults=faults,
        )
        self.assertFalse(result.success)
        self.assertEqual(
            result.history["motor_mechanical_output_kw"][0].tolist(),
            [0.0, 0.0, 60.0],
        )

    def test_generator_failure_reduces_generator_output(self) -> None:
        fault = FaultSpec("gen-loss", "generator", "generator_loss")
        result = simulate_mission(
            config_for(),
            ems_for(),
            mission=mission_for(),
            faults=[fault],
        )
        self.assertFalse(result.success)
        self.assertEqual(result.history["generator_kw"][0], 0.0)

    def test_turbine_shutdown_removes_turbine_output(self) -> None:
        fault = FaultSpec("turbine-stop", "turbine", "turbine_shutdown")
        result = simulate_mission(
            config_for(),
            ems_for(),
            mission=mission_for(),
            faults=[fault],
        )
        self.assertFalse(result.success)
        self.assertEqual(result.history["generator_kw"][0], 0.0)

    def test_battery_power_derating_changes_available_power(self) -> None:
        fault = FaultSpec(
            "battery-derate",
            "battery",
            "battery_power_derating",
            severity=0.8,
        )
        result = simulate_mission(
            config_for(),
            ems_for(),
            mission=mission_for(),
            faults=[fault],
        )
        self.assertAlmostEqual(
            result.history["battery_available_discharge_kw"][0],
            13.0,
            places=3,
        )

    def test_battery_disconnection_produces_a_mission_violation(self) -> None:
        fault = FaultSpec("battery-off", "battery", "battery_disconnection")
        result = simulate_mission(
            config_for(),
            ems_for(),
            mission=mission_for(),
            faults=[fault],
        )
        self.assertFalse(result.success)
        self.assertIn("battery disconnection", result.first_violation)

    def test_inverter_shutdown_removes_the_associated_motor(self) -> None:
        fault = FaultSpec(
            "inv-off",
            "inverter",
            "inverter_shutdown",
            component_id="M1",
        )
        result = simulate_mission(
            config_for(),
            ems_for(),
            mission=mission_for(),
            faults=[fault],
        )
        self.assertFalse(result.success)
        self.assertEqual(result.history["motor_available_peak_power_kw"][0]["M1"], 0.0)

    def test_fault_activation_timing_is_respected(self) -> None:
        fault = FaultSpec(
            "timed-motor",
            "motor",
            "motor_shutdown",
            component_id="M1",
            activation_time_s=2.0,
        )
        result = simulate_mission(
            config_for(),
            ems_for(),
            mission=mission_for(3),
            faults=[fault],
            stop_on_violation=False,
        )
        self.assertEqual(
            [ids for ids in result.history["active_fault_ids"]],
            [[], [], ["timed-motor"]],
        )

    def test_transient_fault_recovers_and_does_not_reactivate(self) -> None:
        fault = FaultSpec(
            "transient-motor",
            "motor",
            "motor_shutdown",
            component_id="M1",
            duration_s=2.0,
            transient=True,
        )
        result = simulate_mission(
            config_for(),
            ems_for(),
            mission=mission_for(3),
            faults=[fault],
            stop_on_violation=False,
        )
        self.assertEqual(
            [ids for ids in result.history["active_fault_ids"]],
            [["transient-motor"], ["transient-motor"], []],
        )

    def test_multiple_simultaneous_faults_are_telemetred(self) -> None:
        faults = [
            FaultSpec("m1", "motor", "motor_shutdown", component_id="M1"),
            FaultSpec("g1", "generator", "generator_derating", severity=0.5),
        ]
        result = simulate_mission(
            config_for(),
            ems_for(),
            mission=mission_for(),
            faults=faults,
        )
        self.assertEqual(
            set(result.history["active_fault_ids"][0]),
            {"m1", "g1"},
        )

    def test_healthy_motor_power_limit_is_not_exceeded(self) -> None:
        result = simulate_mission(
            config_for((50.0, 50.0)),
            ems_for(),
            mission=mission_for(),
            faults=[],
        )
        self.assertFalse(result.success)
        self.assertEqual(
            result.history["motor_mechanical_output_kw"][0].tolist(),
            [50.0, 50.0],
        )

    def test_battery_charge_restriction_is_propagated(self) -> None:
        manager = FaultManager([
            FaultSpec(
                "charge-restrict",
                "battery",
                "battery_charge_restriction",
            )
        ])
        manager.update(0.0, "Takeoff")
        propagation = propagate_faults(
            config_for(),
            manager,
            time_s=0.0,
            nominal_bus_loss_frac=0.015,
        )
        self.assertEqual(propagation.battery_charge_limit_factor, 0.0)

    def test_sensor_fault_changes_observation_not_physical_soc(self) -> None:
        fault = FaultSpec(
            "soc-bias",
            "sensor",
            "sensor_bias",
            component_id="soc",
            severity=1.0,
            parameters={"bias": 0.20},
        )
        result = simulate_mission(
            config_for(),
            ems_for(),
            mission=mission_for(),
            faults=[fault],
        )
        self.assertEqual(result.history["soc"][0], 1.0)
        self.assertIn("soc: biased", result.history["sensor_status"][0])

    def test_bus_undervoltage_changes_bus_voltage_telemetry(self) -> None:
        fault = FaultSpec(
            "bus-low",
            "bus",
            "bus_undervoltage",
            severity=0.5,
        )
        result = simulate_mission(
            config_for(),
            ems_for(),
            mission=mission_for(),
            faults=[fault],
        )
        self.assertAlmostEqual(result.history["dc_bus_voltage_v"][0], 75.0)

    def test_turbine_start_delay_is_time_dependent(self) -> None:
        fault = FaultSpec(
            "startup-delay",
            "turbine",
            "turbine_start_delay",
            parameters={"delay_s": 2.0},
        )
        result = simulate_mission(
            config_for(),
            ems_for(),
            mission=mission_for(3),
            faults=[fault],
            stop_on_violation=False,
        )
        self.assertEqual(result.history["generator_kw"][0], 0.0)
        self.assertEqual(result.history["generator_kw"][1], 0.0)
        self.assertGreater(result.history["generator_kw"][2], 0.0)

    def test_all_existing_ems_policies_run_under_the_same_generator_fault(self) -> None:
        fault = FaultSpec("gen-loss", "generator", "generator_loss")
        outputs = []
        for tier in (1, 2, 3):
            result = simulate_mission(
                config_for(),
                ems_for(tier),
                mission=mission_for(),
                faults=[fault],
            )
            outputs.append(result.history["generator_kw"][0])
        self.assertEqual(outputs, [0.0, 0.0, 0.0])


class EnvironmentFaultIntegrationTests(unittest.TestCase):
    def test_cold_battery_environment_reduces_bms_available_power(self) -> None:
        from battery.pack import BatteryPackConfig

        result = simulate_mission(
            config_for(),
            ems_for(),
            mission=mission_for(),
            battery_pack=BatteryPackConfig(),
            environment=EnvironmentConditions(ambient_temperature_c=-20.0),
        )
        self.assertFalse(result.success)
        self.assertEqual(result.history["battery_temperature_c"][0], -20.0)

    def test_hot_battery_environment_updates_temperature_telemetry(self) -> None:
        from battery.pack import BatteryPackConfig

        result = simulate_mission(
            config_for(),
            ems_for(),
            mission=mission_for(),
            battery_pack=BatteryPackConfig(),
            environment=EnvironmentConditions(ambient_temperature_c=50.0),
        )
        self.assertAlmostEqual(
            result.history["battery_temperature_c"][0],
            50.0,
            places=2,
        )

    def test_combined_cold_weather_and_generator_failure_is_infeasible(self) -> None:
        from battery.pack import BatteryPackConfig

        fault = FaultSpec("gen-loss", "generator", "generator_loss")
        result = simulate_mission(
            config_for(),
            ems_for(),
            mission=mission_for(),
            battery_pack=BatteryPackConfig(),
            environment=EnvironmentConditions(ambient_temperature_c=-20.0),
            faults=[fault],
        )
        self.assertFalse(result.success)


if __name__ == "__main__":
    unittest.main()

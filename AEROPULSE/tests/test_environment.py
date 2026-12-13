"""Environmental model tests."""

import unittest

from environment.altitude_model import standard_atmosphere
from environment.environment_models import (
    ENVIRONMENT_PRESETS,
    EnvironmentConditions,
    environment_from_scenario,
)
from environment.environmental_effects import evaluate_environment
from environment.icing_model import icing_effects


class EnvironmentTests(unittest.TestCase):
    def test_standard_conditions_have_neutral_factors(self) -> None:
        effects = evaluate_environment(EnvironmentConditions())
        self.assertEqual(effects.battery_power_factor, 1.0)
        self.assertEqual(effects.battery_capacity_factor, 1.0)
        self.assertEqual(effects.propeller_effectiveness_factor, 1.0)
        self.assertEqual(effects.propulsion_demand_multiplier, 1.0)

    def test_cold_weather_reduces_generic_battery_limits(self) -> None:
        effects = evaluate_environment(
            EnvironmentConditions(ambient_temperature_c=-20.0)
        )
        self.assertLess(effects.battery_power_factor, 1.0)
        self.assertLess(effects.battery_capacity_factor, 1.0)
        self.assertLess(effects.battery_charge_factor, 1.0)

    def test_hot_weather_reduces_generic_battery_limits(self) -> None:
        effects = evaluate_environment(
            EnvironmentConditions(ambient_temperature_c=50.0)
        )
        self.assertLess(effects.battery_power_factor, 1.0)
        self.assertLess(effects.battery_capacity_factor, 1.0)

    def test_altitude_reduces_density_ratio_and_propeller_effectiveness(self) -> None:
        atmosphere = standard_atmosphere(3000.0)
        effects = evaluate_environment(
            EnvironmentConditions(altitude_m=3000.0)
        )
        self.assertLess(atmosphere.density_ratio, 1.0)
        self.assertLess(effects.propeller_effectiveness_factor, 1.0)

    def test_icing_penalty_reduces_propeller_effectiveness_and_increases_drag(self) -> None:
        icing = icing_effects(0.60)
        effects = evaluate_environment(
            EnvironmentConditions(icing_severity=0.60)
        )
        self.assertLess(icing.propeller_effectiveness_factor, 1.0)
        self.assertGreater(icing.aerodynamic_drag_factor, 1.0)
        self.assertGreater(effects.propulsion_demand_multiplier, 1.0)

    def test_environment_presets_are_available_and_valid(self) -> None:
        self.assertEqual(
            set(ENVIRONMENT_PRESETS),
            {
                "standard",
                "cold_weather",
                "hot_weather",
                "high_altitude",
                "icing",
                "combined",
            },
        )
        for scenario in ENVIRONMENT_PRESETS:
            environment_from_scenario(scenario)

    def test_invalid_environment_values_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            EnvironmentConditions(ambient_temperature_c=-150.0)
        with self.assertRaises(ValueError):
            EnvironmentConditions(icing_severity=1.5)


if __name__ == "__main__":
    unittest.main()

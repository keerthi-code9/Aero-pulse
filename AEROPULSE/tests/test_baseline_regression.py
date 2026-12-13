"""Regression guard for the original generic battery model path."""

import unittest

from ems import RuleBasedEMS
from mission_sim import simulate_mission
from models import HardwareConfig


class BaselineRegressionTests(unittest.TestCase):
    def test_original_default_mission_result_is_preserved(self) -> None:
        result = simulate_mission(HardwareConfig(), RuleBasedEMS())
        self.assertFalse(result.success)
        self.assertEqual(result.endurance_h, 0.0)
        self.assertEqual(result.fuel_burned_kg, 0.0)
        self.assertEqual(result.final_soc, 1.0)
        self.assertAlmostEqual(result.total_mass_kg, 919.6, places=1)
        self.assertEqual(
            result.first_violation,
            "Takeoff at t=0s: turbine shaft 69.1 kW > rating 60.0 kW; battery terminal 67.4 kW exceeds peak 65.0 kW",
        )


if __name__ == "__main__":
    unittest.main()

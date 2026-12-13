"""
Unit tests for ThrustPredictor.
"""

import unittest
from core.thrust_predictor import ThrustPredictor
from core.prop_database import PROPELLER_PRESETS, create_custom_spec
from core.calibration import ThrustCalibrator


class TestThrustPredictor(unittest.TestCase):

    def setUp(self):
        self.prop_1045 = PROPELLER_PRESETS["1045 (10x4.5 2-Blade)"]
        self.predictor = ThrustPredictor(prop_spec=self.prop_1045)

    def test_thrust_calculation_1045(self):
        """
        Verify static thrust calculation for 1045 prop at 6000 RPM.
        Standard experimental thrust for 1045 prop at 6000 RPM is approx 500g - 650g.
        """
        res = self.predictor.predict(rpm=6000, voltage=11.1, current=8.0)
        self.assertGreater(res.thrust_grams, 450.0)
        self.assertLess(res.thrust_grams, 750.0)
        self.assertGreater(res.electrical_power_w, 80.0)
        self.assertGreater(res.efficiency_gpw, 4.0)

    def test_zero_power_zero_rpm(self):
        """Verify zero inputs return zero thrust."""
        res = self.predictor.predict(rpm=0, voltage=0, current=0)
        self.assertEqual(res.thrust_grams, 0.0)
        self.assertEqual(res.thrust_newtons, 0.0)
        self.assertEqual(res.electrical_power_w, 0.0)

    def test_fallback_electrical_power_only(self):
        """Verify that when acoustic sound is missed, electrical power still estimates thrust."""
        res = self.predictor.predict(rpm=0, voltage=12.0, current=10.0)
        self.assertGreater(res.thrust_grams, 200.0)
        self.assertGreater(res.rpm, 1000.0)  # Estimated RPM from power

    def test_calibration_fit(self):
        """Verify empirical Ct calibration fitting."""
        # Simulated bench data with known Ct = 0.112
        rpms = [3000, 4500, 6000, 7500]
        # T = 0.112 * 1.225 * (RPM/60)^2 * (10 * 0.0254)^4
        d_m = 10.0 * 0.0254
        true_ct = 0.112
        thrusts_g = []
        for r in rpms:
            t_n = true_ct * 1.225 * ((r / 60.0) ** 2) * (d_m ** 4)
            thrusts_g.append(t_n * (1000.0 / 9.80665))

        fitted_ct, r2 = ThrustCalibrator.fit_ct_from_bench_data(
            rpms, thrusts_g, diameter_inch=10.0
        )
        self.assertAlmostEqual(fitted_ct, true_ct, places=2)
        self.assertGreater(r2, 0.99)


if __name__ == "__main__":
    unittest.main()

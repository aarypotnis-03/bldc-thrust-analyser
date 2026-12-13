"""
Unit tests for AcousticRpmEstimator.
"""

import unittest
import numpy as np
from core.rpm_estimator import AcousticRpmEstimator
from utils.sound_synth import MotorSoundSynthesizer


class TestAcousticRpmEstimator(unittest.TestCase):

    def setUp(self):
        self.sample_rate = 48000
        self.synth = MotorSoundSynthesizer(sample_rate=self.sample_rate)

    def test_detection_2blade_6000rpm(self):
        """Test RPM detection for 2-blade prop at 6000 RPM (BPF = 200 Hz)."""
        target_rpm = 6000.0
        blades = 2
        estimator = AcousticRpmEstimator(
            sample_rate=self.sample_rate,
            blades=blades,
            min_rpm=1000,
            max_rpm=30000,
        )

        # Feed several chunks to allow smoothing filter to converge
        audio = self.synth.generate_chunk(
            rpm=target_rpm, blades=blades, n_samples=16384, noise_level=0.03
        )
        for _ in range(4):
            estimate = estimator.estimate(audio)

        self.assertTrue(estimate.is_valid, f"Expected valid estimate, got {estimate}")
        self.assertGreater(estimate.confidence, 0.4)
        error_pct = abs(estimate.rpm - target_rpm) / target_rpm * 100.0
        self.assertLess(error_pct, 1.5, f"RPM error {error_pct:.2f}% exceeded 1.5% limit (Est: {estimate.rpm}, Target: {target_rpm})")

    def test_detection_3blade_8400rpm(self):
        """Test RPM detection for 3-blade prop at 8400 RPM (BPF = 420 Hz)."""
        target_rpm = 8400.0
        blades = 3
        estimator = AcousticRpmEstimator(
            sample_rate=self.sample_rate,
            blades=blades,
            min_rpm=1000,
            max_rpm=30000,
        )

        audio = self.synth.generate_chunk(
            rpm=target_rpm, blades=blades, n_samples=16384, noise_level=0.03
        )
        for _ in range(4):
            estimate = estimator.estimate(audio)

        self.assertTrue(estimate.is_valid)
        error_pct = abs(estimate.rpm - target_rpm) / target_rpm * 100.0
        self.assertLess(error_pct, 1.5)

    def test_silence_rejection(self):
        """Test that pure silence or ambient noise doesn't report high-confidence RPM."""
        estimator = AcousticRpmEstimator(sample_rate=self.sample_rate, blades=2)
        silence = np.zeros(8192, dtype=np.float32)
        estimate = estimator.estimate(silence)
        self.assertFalse(estimate.is_valid)
        self.assertEqual(estimate.rpm, 0.0)


if __name__ == "__main__":
    unittest.main()

"""
Synthetic BLDC Motor Sound Generator.
Produces realistic motor and propeller acoustic audio signals based on
aerodynamic blade passage frequency (BPF), harmonics, motor commutation whine,
and turbulence vortex noise. Used for automated testing and GUI simulation mode.
"""

from typing import Tuple
import numpy as np


class MotorSoundSynthesizer:
    """
    Synthesizes acoustic sound waves for a spinning BLDC motor + propeller.
    """

    def __init__(self, sample_rate: int = 48000):
        self.sample_rate = sample_rate
        self.phase_bpf = 0.0
        self.phase_comm = 0.0

    def generate_chunk(
        self,
        rpm: float,
        blades: int = 2,
        motor_poles: int = 14,
        n_samples: int = 4096,
        noise_level: float = 0.06,
        volume: float = 0.6,
    ) -> np.ndarray:
        """
        Generate a contiguous chunk of audio for the given RPM.
        """
        if rpm <= 50.0:
            # Ambient background room noise
            return (np.random.randn(n_samples).astype(np.float32) * 0.005)

        # 1. Fundamental Blade Passing Frequency: f_bpf = (RPM * blades) / 60
        f_bpf = (rpm * blades) / 60.0

        # 2. Electrical Commutation Frequency: f_comm = (RPM * (poles / 2)) / 60
        f_comm = (rpm * (motor_poles / 2.0)) / 60.0

        # Time vector for this chunk
        t = np.arange(n_samples, dtype=np.float32) / self.sample_rate

        # Continuous phases
        phase_bpf = self.phase_bpf + 2.0 * np.pi * f_bpf * t
        phase_comm = self.phase_comm + 2.0 * np.pi * f_comm * t

        # Update end phases
        self.phase_bpf = float(phase_bpf[-1] + 2.0 * np.pi * f_bpf / self.sample_rate) % (2.0 * np.pi)
        self.phase_comm = float(phase_comm[-1] + 2.0 * np.pi * f_comm / self.sample_rate) % (2.0 * np.pi)

        # BPF Fundamental and Harmonics
        bpf_1 = np.sin(phase_bpf)
        bpf_2 = 0.50 * np.sin(2.0 * phase_bpf + 0.3)
        bpf_3 = 0.25 * np.sin(3.0 * phase_bpf + 0.7)

        # Commutation electrical tone
        comm_tone = 0.20 * np.sin(phase_comm)

        # Propeller aerodynamic broadband turbulence noise
        turbulence = np.random.randn(n_samples).astype(np.float32) * noise_level

        # Modulate turbulence with blade pass amplitude envelope
        envelope = 1.0 + 0.3 * np.sin(phase_bpf)
        sound = (bpf_1 + bpf_2 + bpf_3 + comm_tone + (turbulence * envelope)) * volume

        # Clip within audio range
        return np.clip(sound, -1.0, 1.0).astype(np.float32)

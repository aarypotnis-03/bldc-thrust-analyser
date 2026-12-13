"""
Acoustic RPM Estimator.
Analyzes audio spectrum in real-time to detect the Blade Passing Frequency (BPF),
motor commutation frequency, and harmonics using sub-bin interpolated FFT
and Harmonic Product Spectrum (HPS) analysis.
"""

from dataclasses import dataclass, field
from typing import List, Optional, Tuple
import numpy as np
from scipy import signal


@dataclass
class RpmEstimate:
    rpm: float
    raw_rpm: float
    fundamental_freq: float
    snr_db: float
    confidence: float  # 0.0 to 1.0
    detected_harmonics: List[float] = field(default_factory=list)
    freq_axis: Optional[np.ndarray] = None
    spectrum_db: Optional[np.ndarray] = None
    peak_freq: float = 0.0
    is_valid: bool = False


class AcousticRpmEstimator:
    """
    Real-time Acoustic RPM Estimator for BLDC motors with propellers.
    Tracks Blade Passing Frequency: f_bpf = (RPM * blades) / 60
    and verifies with harmonics and noise floor estimation.
    """

    def __init__(
        self,
        sample_rate: int = 48000,
        blades: int = 2,
        min_rpm: float = 800.0,
        max_rpm: float = 35000.0,
        motor_poles: int = 14,
        smoothing_factor: float = 0.35,
        min_snr_db: float = 6.0,
    ):
        self.sample_rate = sample_rate
        self.blades = max(1, blades)
        self.min_rpm = min_rpm
        self.max_rpm = max_rpm
        self.motor_poles = motor_poles
        self.smoothing_factor = smoothing_factor
        self.min_snr_db = min_snr_db

        self._smoothed_rpm: float = 0.0
        self._last_valid_rpm: float = 0.0
        self._consecutive_misses: int = 0

    def set_parameters(
        self,
        blades: Optional[int] = None,
        min_rpm: Optional[float] = None,
        max_rpm: Optional[float] = None,
        motor_poles: Optional[int] = None,
        smoothing_factor: Optional[float] = None,
    ):
        """Update estimator configuration dynamically."""
        if blades is not None and blades > 0:
            self.blades = blades
        if min_rpm is not None:
            self.min_rpm = min_rpm
        if max_rpm is not None:
            self.max_rpm = max_rpm
        if motor_poles is not None:
            self.motor_poles = motor_poles
        if smoothing_factor is not None:
            self.smoothing_factor = max(0.01, min(1.0, smoothing_factor))

    def reset(self):
        """Reset historical smoothing state."""
        self._smoothed_rpm = 0.0
        self._last_valid_rpm = 0.0
        self._consecutive_misses = 0

    def estimate(
        self, audio_data: np.ndarray, return_spectrum: bool = True
    ) -> RpmEstimate:
        """
        Estimate motor RPM from an audio sample buffer.

        Args:
            audio_data: 1D numpy array of audio samples.
            return_spectrum: whether to attach frequency axis and spectrum_db.

        Returns:
            RpmEstimate object containing estimated RPM, frequency, SNR, and spectrum.
        """
        if audio_data is None or len(audio_data) < 256:
            return RpmEstimate(
                rpm=0.0, raw_rpm=0.0, fundamental_freq=0.0, snr_db=0.0, confidence=0.0
            )

        # Ensure 1D float32 array
        if audio_data.ndim > 1:
            audio_data = audio_data.mean(axis=1)
        audio = audio_data.astype(np.float32)

        # Remove DC bias
        audio = audio - np.mean(audio)
        rms = np.sqrt(np.mean(audio**2)) + 1e-12

        # Silence threshold: below -55 dBFS
        rms_db = 20 * np.log10(rms)
        if rms_db < -55.0:
            self._handle_miss()
            return RpmEstimate(
                rpm=self._smoothed_rpm,
                raw_rpm=0.0,
                fundamental_freq=0.0,
                snr_db=0.0,
                confidence=0.0,
                is_valid=False,
            )

        n_samples = len(audio)
        # Apply Blackman-Harris window for maximum dynamic range and sidelobe suppression
        window = signal.windows.blackmanharris(n_samples)
        windowed = audio * window

        # Compute one-sided real FFT
        fft_vals = np.fft.rfft(windowed)
        mag = np.abs(fft_vals)
        freqs = np.fft.rfftfreq(n_samples, d=1.0 / self.sample_rate)

        # Frequency search bounds based on RPM range and blade count
        # f_bpf = (RPM * blades) / 60
        f_min = (self.min_rpm * self.blades) / 60.0
        f_max = (self.max_rpm * self.blades) / 60.0

        # Also account for shaft fundamental (1/blades of BPF) if blades > 1
        search_f_min = max(15.0, (self.min_rpm) / 60.0)
        search_f_max = min(self.sample_rate / 2.0 - 50.0, f_max * 1.5)

        band_mask = (freqs >= search_f_min) & (freqs <= search_f_max)
        if not np.any(band_mask):
            self._handle_miss()
            return RpmEstimate(
                rpm=self._smoothed_rpm,
                raw_rpm=0.0,
                fundamental_freq=0.0,
                snr_db=0.0,
                confidence=0.0,
                is_valid=False,
            )

        # Estimate local noise floor (median magnitude in valid frequency band)
        noise_floor = np.median(mag[band_mask]) + 1e-12

        # Find candidate peaks
        bpf_mask = (freqs >= f_min) & (freqs <= f_max)
        indices_in_band = np.where(bpf_mask)[0]

        if len(indices_in_band) == 0:
            self._handle_miss()
            return RpmEstimate(
                rpm=self._smoothed_rpm,
                raw_rpm=0.0,
                fundamental_freq=0.0,
                snr_db=0.0,
                confidence=0.0,
                is_valid=False,
            )

        # Peak detection with prominence
        min_prominence = noise_floor * 2.0
        peaks, properties = signal.find_peaks(
            mag[indices_in_band],
            prominence=min_prominence,
            distance=max(2, int(15.0 / (freqs[1] - freqs[0]))),
        )

        detected_rpm = 0.0
        best_freq = 0.0
        best_snr = 0.0
        confidence = 0.0
        harmonics = []

        if len(peaks) > 0:
            actual_peak_indices = indices_in_band[peaks]
            peak_mags = mag[actual_peak_indices]

            # Score peaks using a combination of peak amplitude and harmonic structure
            scored_candidates = []
            for idx, p_idx in enumerate(actual_peak_indices):
                # Sub-bin parabolic frequency interpolation for sub-Hertz precision
                fine_freq = self._parabolic_interpolation(mag, freqs, p_idx)
                candidate_rpm = (fine_freq * 60.0) / self.blades

                p_mag = mag[p_idx]
                snr = 20 * np.log10((p_mag + 1e-9) / noise_floor)

                # Check for 2nd and 3rd harmonics: 2*fine_freq, 3*fine_freq
                harm_score = 0.0
                harm_detected = []
                for h_mult in [2.0, 3.0]:
                    h_target = fine_freq * h_mult
                    if h_target < freqs[-1]:
                        h_idx = np.argmin(np.abs(freqs - h_target))
                        if mag[h_idx] > noise_floor * 1.8:
                            harm_score += 1.0
                            harm_detected.append(float(freqs[h_idx]))

                # Temporal continuity bonus if near last valid RPM
                continuity_bonus = 0.0
                if self._last_valid_rpm > 0:
                    rpm_diff_pct = (
                        abs(candidate_rpm - self._last_valid_rpm)
                        / self._last_valid_rpm
                    )
                    if rpm_diff_pct < 0.15:
                        continuity_bonus = 3.0
                    elif rpm_diff_pct < 0.30:
                        continuity_bonus = 1.0

                total_score = snr + (harm_score * 4.0) + continuity_bonus
                scored_candidates.append(
                    (total_score, fine_freq, candidate_rpm, snr, harm_detected)
                )

            # Pick highest scoring candidate
            scored_candidates.sort(key=lambda x: x[0], reverse=True)
            _, best_freq, detected_rpm, best_snr, harmonics = scored_candidates[0]

            # Calculate confidence score
            if best_snr >= self.min_snr_db:
                # Confidence scales from 0.4 at min_snr_db to 1.0 at min_snr_db + 20 dB
                confidence = min(
                    1.0, 0.4 + 0.6 * ((best_snr - self.min_snr_db) / 20.0)
                )
                if len(harmonics) > 0:
                    confidence = min(1.0, confidence + 0.15)
            else:
                confidence = max(0.0, best_snr / (self.min_snr_db + 1e-6) * 0.3)

        # Validate and apply smoothing
        is_valid = confidence >= 0.35 and detected_rpm >= self.min_rpm

        if is_valid:
            self._consecutive_misses = 0
            self._last_valid_rpm = detected_rpm
            if self._smoothed_rpm <= 0.0:
                self._smoothed_rpm = detected_rpm
            else:
                alpha = self.smoothing_factor
                self._smoothed_rpm = (
                    alpha * detected_rpm + (1.0 - alpha) * self._smoothed_rpm
                )
        else:
            self._handle_miss()

        # Prepare spectrum for GUI visualizer (dB scaled)
        spec_axis = None
        spec_db = None
        if return_spectrum:
            spec_axis = freqs[band_mask]
            # Convert to normalized dB
            ref_mag = np.max(mag) + 1e-12
            spec_db = 20 * np.log10(np.maximum(mag[band_mask], 1e-9) / ref_mag)

        return RpmEstimate(
            rpm=round(self._smoothed_rpm, 1),
            raw_rpm=round(detected_rpm, 1),
            fundamental_freq=round(best_freq, 2),
            snr_db=round(best_snr, 1),
            confidence=round(confidence, 3),
            detected_harmonics=harmonics,
            freq_axis=spec_axis,
            spectrum_db=spec_db,
            peak_freq=round(best_freq, 2),
            is_valid=is_valid,
        )

    def _handle_miss(self):
        """Handle frames where no clear motor tone is detected."""
        self._consecutive_misses += 1
        if self._consecutive_misses > 8:
            # Gradually decay to zero if motor sound has ceased
            self._smoothed_rpm *= 0.82
            if self._smoothed_rpm < self.min_rpm * 0.4:
                self._smoothed_rpm = 0.0
                self._last_valid_rpm = 0.0

    @staticmethod
    def _parabolic_interpolation(
        mag: np.ndarray, freqs: np.ndarray, idx: int
    ) -> float:
        """
        Refine peak frequency using parabolic (quadratic) interpolation
        around the discrete FFT bin for sub-bin frequency accuracy.
        """
        if idx <= 0 or idx >= len(mag) - 1:
            return float(freqs[idx])

        # Parabolic interpolation on log-magnitude
        y0 = np.log(max(1e-12, mag[idx - 1]))
        y1 = np.log(max(1e-12, mag[idx]))
        y2 = np.log(max(1e-12, mag[idx + 1]))

        denom = y0 - 2.0 * y1 + y2
        if abs(denom) < 1e-12:
            return float(freqs[idx])

        delta = 0.5 * (y0 - y2) / denom
        delta = max(-0.5, min(0.5, delta))

        df = freqs[1] - freqs[0]
        return float(freqs[idx] + delta * df)

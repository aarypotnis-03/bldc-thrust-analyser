"""
Data Logging and Bench Calibration Module.
Provides session logging to CSV and aerodynamic calibration fitting
from empirical thrust stand measurements.
"""

import os
import csv
import time
from typing import Optional, List, Dict, Any, Tuple
import numpy as np


class SessionDataLogger:
    """
    Logs real-time telemetry to CSV for test bench analysis and documentation.
    """

    def __init__(self, log_dir: str = "logs"):
        self.log_dir = log_dir
        self.file_handle = None
        self.writer = None
        self.is_logging = False
        self.current_filepath: Optional[str] = None
        self.start_time: float = 0.0

        os.makedirs(self.log_dir, exist_ok=True)

    def start(self, filename: Optional[str] = None) -> str:
        """Start a new logging session."""
        if self.is_logging:
            self.stop()

        if not filename:
            timestr = time.strftime("%Y%m%d_%H%M%S")
            filename = f"bldc_telemetry_{timestr}.csv"

        self.current_filepath = os.path.join(self.log_dir, filename)
        self.file_handle = open(self.current_filepath, "w", newline="", encoding="utf-8")
        self.writer = csv.writer(self.file_handle)

        # Write header
        self.writer.writerow([
            "Timestamp",
            "Elapsed_Sec",
            "Voltage_V",
            "Current_A",
            "Power_W",
            "Acoustic_RPM",
            "Thrust_Grams",
            "Thrust_Newtons",
            "Efficiency_gpW",
            "SNR_dB",
            "Confidence",
            "Propeller",
        ])
        self.file_handle.flush()
        self.is_logging = True
        self.start_time = time.time()
        return self.current_filepath

    def log_point(
        self,
        voltage: float,
        current: float,
        power: float,
        rpm: float,
        thrust_g: float,
        thrust_n: float,
        efficiency_gpw: float,
        snr_db: float,
        confidence: float,
        prop_name: str,
    ):
        """Record a single telemetry frame."""
        if not self.is_logging or not self.writer:
            return

        elapsed = round(time.time() - self.start_time, 2)
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")

        self.writer.writerow([
            timestamp,
            elapsed,
            voltage,
            current,
            power,
            rpm,
            thrust_g,
            thrust_n,
            efficiency_gpw,
            snr_db,
            confidence,
            prop_name,
        ])
        self.file_handle.flush()

    def stop(self) -> Optional[str]:
        """Stop logging and close the CSV file."""
        if self.file_handle:
            try:
                self.file_handle.flush()
                self.file_handle.close()
            except Exception as e:
                print(f"Error closing log file: {e}")
            finally:
                self.file_handle = None
                self.writer = None

        filepath = self.current_filepath
        self.is_logging = False
        self.current_filepath = None
        return filepath


class ThrustCalibrator:
    """
    Fits empirical aerodynamic coefficients (Ct) from measured thrust stand data.
    """

    @staticmethod
    def fit_ct_from_bench_data(
        rpm_list: List[float],
        thrust_grams_list: List[float],
        diameter_inch: float,
        air_density: float = 1.225
    ) -> Tuple[float, float]:
        """
        Least-squares fit for Ct:
        T_newtons = Ct * rho * (RPM/60)^2 * D^4
        Returns: (calibrated_ct, r_squared)
        """
        rpms = np.array(rpm_list, dtype=np.float64)
        thrust_g = np.array(thrust_grams_list, dtype=np.float64)

        # Filter out near-zero points
        valid = (rpms > 200.0) & (thrust_g > 5.0)
        if np.sum(valid) < 3:
            raise ValueError("Need at least 3 valid calibration points with RPM > 200 and Thrust > 5g.")

        rpms = rpms[valid]
        thrust_n = thrust_g[valid] * (9.80665 / 1000.0)

        d_m = diameter_inch * 0.0254
        n_rps = rpms / 60.0
        x = air_density * (n_rps ** 2) * (d_m ** 4)

        # Linear regression without intercept (T = Ct * x)
        ct_fit = float(np.sum(x * thrust_n) / np.sum(x ** 2))

        # Calculate R^2 coefficient of determination
        pred_n = ct_fit * x
        ss_res = np.sum((thrust_n - pred_n) ** 2)
        ss_tot = np.sum((thrust_n - np.mean(thrust_n)) ** 2)
        r2 = 1.0 - (ss_res / (ss_tot + 1e-12))

        return round(ct_fit, 4), round(float(r2), 4)

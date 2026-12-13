"""
Real-time FFT Spectrum Visualizer Widget for PyQt5.
Plots the audio frequency magnitude spectrum with detected Blade Pass Frequency (BPF)
and harmonic indicators.
"""

from typing import Optional, List
import numpy as np
import matplotlib
matplotlib.use("Qt5Agg")
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from PyQt5 import QtWidgets


class SpectrumWidget(QtWidgets.QWidget):
    """
    Embedded Matplotlib widget displaying the real-time acoustic FFT spectrum.
    """

    def __init__(self, parent=None):
        super().__init__(parent)

        self.figure = Figure(figsize=(7, 3), dpi=90, facecolor="#14171c")
        self.canvas = FigureCanvas(self.figure)
        self.canvas.setStyleSheet("background-color: transparent;")

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.canvas)

        self.ax = self.figure.add_subplot(111)
        self._setup_axes()

        # Pre-create plot lines for high-FPS updates
        self.spectrum_line, = self.ax.plot([], [], color="#00e5ff", lw=1.5, label="Acoustic Spectrum (dB)")
        self.bpf_line = self.ax.axvline(x=-100, color="#ff3366", lw=2.0, ls="--", label="Detected BPF")
        self.harm2_line = self.ax.axvline(x=-100, color="#ffaa00", lw=1.2, ls=":", label="2x Harmonic")
        self.harm3_line = self.ax.axvline(x=-100, color="#a066ff", lw=1.2, ls=":", label="3x Harmonic")

        self.peak_annotation = self.ax.annotate(
            "",
            xy=(0, 0),
            xytext=(10, 15),
            textcoords="offset points",
            color="#ffffff",
            fontweight="bold",
            fontsize=9,
            bbox=dict(boxstyle="round,pad=0.3", fc="#ff3366", ec="none", alpha=0.85),
            arrowprops=dict(arrowstyle="->", connectionstyle="arc3,rad=0", color="#ff3366", lw=1.5),
        )
        self.peak_annotation.set_visible(False)

        self.ax.legend(
            loc="upper right",
            facecolor="#1e232b",
            edgecolor="#2c333f",
            labelcolor="#cccccc",
            fontsize=8,
        )

        self.canvas.draw()

    def _setup_axes(self):
        self.ax.set_facecolor("#181c24")
        self.ax.set_title("Acoustic Frequency Spectrum & Blade Pass Frequency", color="#e0e0e0", fontsize=11, fontweight="bold", pad=8)
        self.ax.set_xlabel("Frequency (Hz)", color="#a0aab8", fontsize=9)
        self.ax.set_ylabel("Magnitude (dBFS)", color="#a0aab8", fontsize=9)
        self.ax.tick_params(colors="#8892a0", labelsize=8)
        self.ax.grid(True, color="#252c38", linestyle="--", linewidth=0.7, alpha=0.7)

        for spine in self.ax.spines.values():
            spine.set_color("#2d3545")

        self.ax.set_xlim(20, 1500)
        self.ax.set_ylim(-80, 5)

    def update_spectrum(
        self,
        freq_axis: Optional[np.ndarray],
        spectrum_db: Optional[np.ndarray],
        peak_freq: float = 0.0,
        rpm: float = 0.0,
        harmonics: Optional[List[float]] = None,
        is_valid: bool = False,
    ):
        """
        Update the spectrum plot with new frame data.
        """
        if freq_axis is None or spectrum_db is None or len(freq_axis) == 0:
            return

        # Update main spectrum line
        self.spectrum_line.set_data(freq_axis, spectrum_db)

        # Dynamic frequency limits based on content
        max_f = max(800.0, min(2500.0, peak_freq * 3.5 if peak_freq > 0 else 1200.0))
        self.ax.set_xlim(20, max_f)

        # Update peak marker
        if is_valid and peak_freq > 20.0:
            self.bpf_line.set_xdata([peak_freq, peak_freq])
            self.bpf_line.set_visible(True)

            # Find magnitude near peak
            p_idx = np.argmin(np.abs(freq_axis - peak_freq))
            p_val = spectrum_db[p_idx] if p_idx < len(spectrum_db) else -10

            self.peak_annotation.xy = (peak_freq, p_val)
            self.peak_annotation.set_text(f"BPF: {peak_freq:.1f} Hz\nRPM: {int(rpm):,}")
            self.peak_annotation.set_visible(True)

            # Harmonics
            if harmonics and len(harmonics) >= 1:
                self.harm2_line.set_xdata([harmonics[0], harmonics[0]])
                self.harm2_line.set_visible(True)
            else:
                self.harm2_line.set_visible(False)

            if harmonics and len(harmonics) >= 2:
                self.harm3_line.set_xdata([harmonics[1], harmonics[1]])
                self.harm3_line.set_visible(True)
            else:
                self.harm3_line.set_visible(False)
        else:
            self.bpf_line.set_visible(False)
            self.harm2_line.set_visible(False)
            self.harm3_line.set_visible(False)
            self.peak_annotation.set_visible(False)

        self.canvas.draw_idle()

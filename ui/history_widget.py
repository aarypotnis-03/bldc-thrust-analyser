"""
Real-time Strip Chart Widget for PyQt5.
Plots RPM and Thrust history over time with dual axes.
"""

from collections import deque
import numpy as np
import matplotlib
matplotlib.use("Qt5Agg")
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from PyQt5 import QtWidgets


class HistoryWidget(QtWidgets.QWidget):
    """
    Scrolling real-time history plot for RPM and Thrust.
    """

    def __init__(self, max_points: int = 150, parent=None):
        super().__init__(parent)
        self.max_points = max_points

        self.time_history = deque(maxlen=max_points)
        self.rpm_history = deque(maxlen=max_points)
        self.thrust_history = deque(maxlen=max_points)
        self.power_history = deque(maxlen=max_points)

        self.figure = Figure(figsize=(7, 3), dpi=90, facecolor="#14171c")
        self.canvas = FigureCanvas(self.figure)
        self.canvas.setStyleSheet("background-color: transparent;")

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.canvas)

        self.ax_rpm = self.figure.add_subplot(111)
        self.ax_thrust = self.ax_rpm.twinx()
        self._setup_axes()

        # Lines
        self.line_rpm, = self.ax_rpm.plot([], [], color="#00e5ff", lw=1.8, label="RPM")
        self.line_thrust, = self.ax_thrust.plot([], [], color="#00e676", lw=1.8, label="Thrust (g)")

        # Combine legends
        lines = [self.line_rpm, self.line_thrust]
        labels = [l.get_label() for l in lines]
        self.ax_rpm.legend(
            lines, labels,
            loc="upper left",
            facecolor="#1e232b",
            edgecolor="#2c333f",
            labelcolor="#cccccc",
            fontsize=8,
        )

        self.canvas.draw()

    def _setup_axes(self):
        self.ax_rpm.set_facecolor("#181c24")
        self.ax_rpm.set_title("Telemetry History (RPM & Thrust vs Time)", color="#e0e0e0", fontsize=11, fontweight="bold", pad=8)
        self.ax_rpm.set_xlabel("Time (seconds)", color="#a0aab8", fontsize=9)
        self.ax_rpm.set_ylabel("Motor Speed (RPM)", color="#00e5ff", fontsize=9)
        self.ax_thrust.set_ylabel("Thrust (grams)", color="#00e676", fontsize=9)

        self.ax_rpm.tick_params(colors="#8892a0", labelsize=8)
        self.ax_thrust.tick_params(colors="#8892a0", labelsize=8)

        self.ax_rpm.grid(True, color="#252c38", linestyle="--", linewidth=0.7, alpha=0.7)

        for spine in self.ax_rpm.spines.values():
            spine.set_color("#2d3545")
        for spine in self.ax_thrust.spines.values():
            spine.set_color("#2d3545")

        self.ax_rpm.set_ylim(0, 10000)
        self.ax_thrust.set_ylim(0, 1000)

    def add_point(self, time_sec: float, rpm: float, thrust_g: float, power_w: float = 0.0):
        """Append a data point and refresh plot."""
        self.time_history.append(time_sec)
        self.rpm_history.append(rpm)
        self.thrust_history.append(thrust_g)
        self.power_history.append(power_w)

        if len(self.time_history) < 2:
            return

        t = list(self.time_history)
        r = list(self.rpm_history)
        th = list(self.thrust_history)

        self.line_rpm.set_data(t, r)
        self.line_thrust.set_data(t, th)

        # Autoscale x-axis
        t_min, t_max = min(t), max(t)
        if t_max > t_min:
            self.ax_rpm.set_xlim(t_min, t_max)
        else:
            self.ax_rpm.set_xlim(t_min, t_min + 1.0)

        # Dynamic y-axis scaling
        max_r = max(500.0, max(r) * 1.25)
        self.ax_rpm.set_ylim(0, max_r)

        max_th = max(50.0, max(th) * 1.3)
        self.ax_thrust.set_ylim(0, max_th)

        self.canvas.draw_idle()

    def clear(self):
        """Reset historical data buffers."""
        self.time_history.clear()
        self.rpm_history.clear()
        self.thrust_history.clear()
        self.power_history.clear()
        self.line_rpm.set_data([], [])
        self.line_thrust.set_data([], [])
        self.canvas.draw_idle()

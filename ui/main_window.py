"""
Main Application Window for BLDC Acoustic RPM & Thrust Predictor.
PyQt5 GUI integrating real-time audio capture (Micstream), acoustic FFT analysis,
aerodynamic/electrical thrust prediction, telemetry gauges, and CSV data logging.
"""

import sys
import time
from typing import Optional
from PyQt5 import QtCore, QtGui, QtWidgets

from core.audio_stream import AudioStreamManager
from core.rpm_estimator import AcousticRpmEstimator
from core.thrust_predictor import ThrustPredictor
from core.prop_database import (
    PROPELLER_PRESETS,
    get_preset_names,
    get_preset,
    create_custom_spec,
    PropellerSpec,
)
from core.calibration import SessionDataLogger
from utils.sound_synth import MotorSoundSynthesizer
from ui.spectrum_widget import SpectrumWidget
from ui.history_widget import HistoryWidget


DARK_STYLESHEET = """
QMainWindow {
    background-color: #0f1216;
    color: #e2e8f0;
}
QWidget {
    font-family: 'Segoe UI', Arial, sans-serif;
    color: #e2e8f0;
}
QGroupBox {
    border: 1px solid #262e3d;
    border-radius: 8px;
    margin-top: 18px;
    padding-top: 14px;
    font-weight: bold;
    font-size: 11px;
    color: #00e5ff;
    background-color: #161b22;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 14px;
    padding: 0 5px 0 5px;
}
QLabel {
    color: #94a3b8;
    font-size: 11px;
}
QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {
    background-color: #1e2430;
    border: 1px solid #2d3748;
    border-radius: 5px;
    padding: 5px 8px;
    color: #ffffff;
    font-size: 11px;
}
QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover {
    border-color: #00e5ff;
}
QComboBox::drop-down {
    border: none;
}
QSlider::groove:horizontal {
    height: 6px;
    background: #252d3d;
    border-radius: 3px;
}
QSlider::sub-page:horizontal {
    background: #00e5ff;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: #ffffff;
    border: 1px solid #00e5ff;
    width: 14px;
    margin-top: -4px;
    margin-bottom: -4px;
    border-radius: 7px;
}
QPushButton {
    background-color: #1e293b;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 7px 14px;
    font-weight: bold;
    font-size: 11px;
    color: #f1f5f9;
}
QPushButton:hover {
    background-color: #334155;
    border-color: #00e5ff;
}
QPushButton:pressed {
    background-color: #0ea5e9;
    color: #0f172a;
}
QPushButton#startStreamBtn {
    background-color: #059669;
    border-color: #10b981;
    color: #ffffff;
}
QPushButton#startStreamBtn:hover {
    background-color: #10b981;
}
QPushButton#stopStreamBtn {
    background-color: #dc2626;
    border-color: #ef4444;
    color: #ffffff;
}
QPushButton#logBtnActive {
    background-color: #dc2626;
    border-color: #ef4444;
    color: #ffffff;
}
QProgressBar {
    border: 1px solid #2d3748;
    border-radius: 4px;
    text-align: center;
    background-color: #161b22;
    font-size: 9px;
    font-weight: bold;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #10b981, stop:0.7 #f59e0b, stop:1.0 #ef4444);
    border-radius: 3px;
}
QTabWidget::pane {
    border: 1px solid #262e3d;
    background-color: #14171c;
    border-radius: 6px;
}
QTabBar::tab {
    background: #1b2028;
    color: #94a3b8;
    padding: 8px 16px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    font-size: 11px;
    font-weight: bold;
    margin-right: 2px;
}
QTabBar::tab:selected {
    background: #14171c;
    color: #00e5ff;
    border-top: 2px solid #00e5ff;
}
"""


class MainWindow(QtWidgets.QMainWindow):
    """Main application window for acoustic RPM and thrust estimation."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("BLDC Motor Acoustic RPM & Thrust Predictor — Micstream Edition")
        self.resize(1200, 800)
        self.setMinimumSize(1000, 680)

        # Core engines
        self.audio_manager = AudioStreamManager(sample_rate=48000, buffer_size=16384)
        self.rpm_estimator = AcousticRpmEstimator(sample_rate=48000, blades=2)
        self.thrust_predictor = ThrustPredictor()
        self.data_logger = SessionDataLogger()
        self.sound_synth = MotorSoundSynthesizer(sample_rate=48000)

        # State tracking
        self.start_epoch = time.time()
        self.is_simulating = False
        self.simulated_rpm = 6000.0

        self._init_ui()
        self._populate_audio_devices()
        self._setup_timer()

    def _init_ui(self):
        self.setStyleSheet(DARK_STYLESHEET)

        central_widget = QtWidgets.QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QtWidgets.QHBoxLayout(central_widget)
        main_layout.setContentsMargins(14, 14, 14, 14)
        main_layout.setSpacing(14)

        # Left Column: Controls and Inputs (Width ~380px)
        left_panel = QtWidgets.QWidget()
        left_panel.setFixedWidth(380)
        left_layout = QtWidgets.QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(12)

        # 1. Audio Stream / Micstream Controls
        left_layout.addWidget(self._build_audio_group())

        # 2. Propeller & Motor Setup
        left_layout.addWidget(self._build_prop_group())

        # 3. Electrical Ratings (Voltage & Current)
        left_layout.addWidget(self._build_electrical_group())

        # 4. Simulation & Logging Controls
        left_layout.addWidget(self._build_tools_group())

        left_layout.addStretch()
        main_layout.addWidget(left_panel)

        # Right Column: Big Telemetry Cards + Visualizer Tabs
        right_panel = QtWidgets.QWidget()
        right_layout = QtWidgets.QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(14)

        # Telemetry Display Cards
        right_layout.addWidget(self._build_telemetry_cards())

        # Visualizer Tabs
        tabs = QtWidgets.QTabWidget()
        self.spectrum_widget = SpectrumWidget()
        self.history_widget = HistoryWidget()
        tabs.addTab(self.spectrum_widget, "📊 Live Frequency Spectrum (FFT & BPF)")
        tabs.addTab(self.history_widget, "📈 Strip Chart History (RPM & Thrust)")
        right_layout.addWidget(tabs, stretch=1)

        main_layout.addWidget(right_panel, stretch=1)

        # Status Bar
        self.status_bar = QtWidgets.QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.setStyleSheet("background-color: #14171c; color: #94a3b8; font-size: 10px;")
        self.status_bar.showMessage("Ready. Select Micstream virtual microphone and click 'Start Audio Capture'.")

    # ---------------- UI BUILDERS ----------------

    def _build_audio_group(self) -> QtWidgets.QGroupBox:
        grp = QtWidgets.QGroupBox("AUDIO INPUT (MICSTREAM)")
        layout = QtWidgets.QVBoxLayout(grp)
        layout.setSpacing(8)

        # Device selector
        dev_row = QtWidgets.QHBoxLayout()
        self.device_combo = QtWidgets.QComboBox()
        self.refresh_dev_btn = QtWidgets.QPushButton("🔄")
        self.refresh_dev_btn.setToolTip("Refresh Audio Input Devices")
        self.refresh_dev_btn.setFixedWidth(36)
        self.refresh_dev_btn.clicked.connect(self._populate_audio_devices)
        dev_row.addWidget(self.device_combo, stretch=1)
        dev_row.addWidget(self.refresh_dev_btn)
        layout.addLayout(dev_row)

        # Micstream Detection Notice
        self.micstream_notice = QtWidgets.QLabel("Searching for Micstream...")
        self.micstream_notice.setStyleSheet("color: #38bdf8; font-size: 10px;")
        layout.addWidget(self.micstream_notice)

        # Stream Start / Stop Button
        btn_row = QtWidgets.QHBoxLayout()
        self.stream_btn = QtWidgets.QPushButton("▶ Start Audio Capture")
        self.stream_btn.setObjectName("startStreamBtn")
        self.stream_btn.clicked.connect(self._toggle_stream)
        btn_row.addWidget(self.stream_btn)
        layout.addLayout(btn_row)

        # Audio VU Level Meter
        level_row = QtWidgets.QHBoxLayout()
        level_lbl = QtWidgets.QLabel("Input Level:")
        self.vu_meter = QtWidgets.QProgressBar()
        self.vu_meter.setRange(0, 100)
        self.vu_meter.setValue(0)
        self.vu_meter.setFixedHeight(12)
        self.vu_meter.setTextVisible(False)
        level_row.addWidget(level_lbl)
        level_row.addWidget(self.vu_meter, stretch=1)
        layout.addLayout(level_row)

        return grp

    def _build_prop_group(self) -> QtWidgets.QGroupBox:
        grp = QtWidgets.QGroupBox("PROPELLER & MOTOR SPECIFICATIONS")
        layout = QtWidgets.QGridLayout(grp)
        layout.setSpacing(8)

        # Preset selector
        layout.addWidget(QtWidgets.QLabel("Preset:"), 0, 0)
        self.preset_combo = QtWidgets.QComboBox()
        self.preset_combo.addItems(get_preset_names())
        self.preset_combo.addItem("Custom Propeller...")
        self.preset_combo.currentTextChanged.connect(self._on_preset_changed)
        layout.addWidget(self.preset_combo, 0, 1, 1, 2)

        # Diameter
        layout.addWidget(QtWidgets.QLabel("Diameter (in):"), 1, 0)
        self.diam_spin = QtWidgets.QDoubleSpinBox()
        self.diam_spin.setRange(2.0, 30.0)
        self.diam_spin.setValue(10.0)
        self.diam_spin.setSingleStep(0.5)
        self.diam_spin.valueChanged.connect(self._on_prop_spec_edited)
        layout.addWidget(self.diam_spin, 1, 1)

        # Pitch
        layout.addWidget(QtWidgets.QLabel("Pitch (in):"), 1, 2)
        self.pitch_spin = QtWidgets.QDoubleSpinBox()
        self.pitch_spin.setRange(1.0, 20.0)
        self.pitch_spin.setValue(4.5)
        self.pitch_spin.setSingleStep(0.5)
        self.pitch_spin.valueChanged.connect(self._on_prop_spec_edited)
        layout.addWidget(self.pitch_spin, 1, 3)

        # Blades
        layout.addWidget(QtWidgets.QLabel("Blades:"), 2, 0)
        self.blades_spin = QtWidgets.QSpinBox()
        self.blades_spin.setRange(1, 6)
        self.blades_spin.setValue(2)
        self.blades_spin.valueChanged.connect(self._on_prop_spec_edited)
        layout.addWidget(self.blades_spin, 2, 1)

        # Motor Poles
        layout.addWidget(QtWidgets.QLabel("Poles:"), 2, 2)
        self.poles_spin = QtWidgets.QSpinBox()
        self.poles_spin.setRange(2, 36)
        self.poles_spin.setSingleStep(2)
        self.poles_spin.setValue(14)
        self.poles_spin.valueChanged.connect(self._on_prop_spec_edited)
        layout.addWidget(self.poles_spin, 2, 3)

        return grp

    def _build_electrical_group(self) -> QtWidgets.QGroupBox:
        grp = QtWidgets.QGroupBox("ELECTRICAL RATINGS & MEASUREMENTS")
        layout = QtWidgets.QVBoxLayout(grp)
        layout.setSpacing(8)

        # Voltage
        v_label_row = QtWidgets.QHBoxLayout()
        v_label_row.addWidget(QtWidgets.QLabel("Voltage (V):"))
        self.v_spin = QtWidgets.QDoubleSpinBox()
        self.v_spin.setRange(0.0, 60.0)
        self.v_spin.setSingleStep(0.1)
        self.v_spin.setValue(11.1)  # 3S default
        v_label_row.addWidget(self.v_spin)
        layout.addLayout(v_label_row)

        self.v_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.v_slider.setRange(0, 300)  # 0.0 to 30.0 V
        self.v_slider.setValue(111)
        self.v_slider.valueChanged.connect(lambda val: self.v_spin.setValue(val / 10.0))
        self.v_spin.valueChanged.connect(lambda val: self.v_slider.setValue(int(val * 10)))
        layout.addWidget(self.v_slider)

        # Current
        i_label_row = QtWidgets.QHBoxLayout()
        i_label_row.addWidget(QtWidgets.QLabel("Current (A):"))
        self.i_spin = QtWidgets.QDoubleSpinBox()
        self.i_spin.setRange(0.0, 100.0)
        self.i_spin.setSingleStep(0.1)
        self.i_spin.setValue(6.0)
        i_label_row.addWidget(self.i_spin)
        layout.addLayout(i_label_row)

        self.i_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.i_slider.setRange(0, 400)  # 0.0 to 40.0 A
        self.i_slider.setValue(60)
        self.i_slider.valueChanged.connect(lambda val: self.i_spin.setValue(val / 10.0))
        self.i_spin.valueChanged.connect(lambda val: self.i_slider.setValue(int(val * 10)))
        layout.addWidget(self.i_slider)

        return grp

    def _build_tools_group(self) -> QtWidgets.QGroupBox:
        grp = QtWidgets.QGroupBox("DATA LOGGING & SIMULATION TEST")
        layout = QtWidgets.QVBoxLayout(grp)
        layout.setSpacing(8)

        # Logging Button
        self.log_btn = QtWidgets.QPushButton("⏺ Start CSV Logging")
        self.log_btn.clicked.connect(self._toggle_logging)
        layout.addWidget(self.log_btn)

        self.log_status_lbl = QtWidgets.QLabel("Logs will be saved to /logs directory.")
        self.log_status_lbl.setStyleSheet("color: #64748b; font-size: 10px;")
        layout.addWidget(self.log_status_lbl)

        # Simulator Toggle
        sim_box = QtWidgets.QHBoxLayout()
        self.sim_checkbox = QtWidgets.QCheckBox("Enable Synthetic Motor Sound (Demo)")
        self.sim_checkbox.setStyleSheet("color: #a855f7; font-weight: bold; font-size: 11px;")
        self.sim_checkbox.toggled.connect(self._toggle_simulation)
        sim_box.addWidget(self.sim_checkbox)
        layout.addLayout(sim_box)

        # Sim RPM Slider
        self.sim_rpm_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.sim_rpm_slider.setRange(1000, 15000)
        self.sim_rpm_slider.setValue(6000)
        self.sim_rpm_slider.setEnabled(False)
        self.sim_rpm_slider.valueChanged.connect(self._on_sim_rpm_changed)
        layout.addWidget(self.sim_rpm_slider)

        self.sim_rpm_lbl = QtWidgets.QLabel("Simulated Target: 6,000 RPM")
        self.sim_rpm_lbl.setStyleSheet("color: #94a3b8; font-size: 10px;")
        layout.addWidget(self.sim_rpm_lbl)

        return grp

    def _build_telemetry_cards(self) -> QtWidgets.QWidget:
        card_container = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(card_container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        # Card 1: RPM
        self.card_rpm, self.val_rpm, self.sub_rpm = self._create_card(
            "ESTIMATED MOTOR RPM", "0 RPM", "BPF: 0.0 Hz  |  SNR: 0 dB", "#00e5ff"
        )
        layout.addWidget(self.card_rpm)

        # Card 2: Thrust
        self.card_thrust, self.val_thrust, self.sub_thrust = self._create_card(
            "PREDICTED THRUST", "0.0 g", "0.000 N  |  0.0 oz", "#00e676"
        )
        layout.addWidget(self.card_thrust)

        # Card 3: Power
        self.card_power, self.val_power, self.sub_power = self._create_card(
            "ELECTRICAL POWER", "0.0 W", "Shaft: 0.0 W", "#f59e0b"
        )
        layout.addWidget(self.card_power)

        # Card 4: Efficiency
        self.card_eff, self.val_eff, self.sub_eff = self._create_card(
            "THRUST EFFICIENCY", "0.00 g/W", "Torque: 0.0000 N*m", "#a855f7"
        )
        layout.addWidget(self.card_eff)

        return card_container

    def _create_card(self, title: str, main_val: str, sub_val: str, accent_color: str):
        card = QtWidgets.QFrame()
        card.setStyleSheet(f"""
            QFrame {{
                background-color: #161b22;
                border: 1px solid #262e3d;
                border-top: 3px solid {accent_color};
                border-radius: 8px;
                padding: 10px;
            }}
        """)
        vbox = QtWidgets.QVBoxLayout(card)
        vbox.setContentsMargins(8, 6, 8, 6)
        vbox.setSpacing(4)

        t_lbl = QtWidgets.QLabel(title)
        t_lbl.setStyleSheet("color: #94a3b8; font-size: 10px; font-weight: bold; letter-spacing: 0.5px;")
        vbox.addWidget(t_lbl)

        val_lbl = QtWidgets.QLabel(main_val)
        val_lbl.setStyleSheet(f"color: {accent_color}; font-size: 24px; font-weight: bold;")
        vbox.addWidget(val_lbl)

        sub_lbl = QtWidgets.QLabel(sub_val)
        sub_lbl.setStyleSheet("color: #64748b; font-size: 10px;")
        vbox.addWidget(sub_lbl)

        return card, val_lbl, sub_lbl

    # ---------------- DEVICE & SETTINGS MANAGEMENT ----------------

    def _populate_audio_devices(self):
        self.device_combo.clear()
        devices = self.audio_manager.get_input_devices()

        micstream_idx = None
        for dev in devices:
            label = f"[{dev['index']}] {dev['name']}"
            if dev["is_micstream"]:
                label += " ⭐ (Micstream)"
                if micstream_idx is None:
                    micstream_idx = self.device_combo.count()
            self.device_combo.addItem(label, dev["index"])

        if micstream_idx is not None:
            self.device_combo.setCurrentIndex(micstream_idx)
            self.micstream_notice.setText("✔ Micstream Virtual Microphone detected and selected!")
            self.micstream_notice.setStyleSheet("color: #10b981; font-weight: bold; font-size: 10px;")
        else:
            self.micstream_notice.setText("ℹ Micstream not found. Ensure Micstream Windows client is running.")
            self.micstream_notice.setStyleSheet("color: #f59e0b; font-size: 10px;")

    def _on_preset_changed(self, text: str):
        preset = get_preset(text)
        if preset:
            self.diam_spin.blockSignals(True)
            self.pitch_spin.blockSignals(True)
            self.blades_spin.blockSignals(True)

            self.diam_spin.setValue(preset.diameter_inch)
            self.pitch_spin.setValue(preset.pitch_inch)
            self.blades_spin.setValue(preset.blades)

            self.diam_spin.blockSignals(False)
            self.pitch_spin.blockSignals(False)
            self.blades_spin.blockSignals(False)

            self.thrust_predictor.set_propeller(preset)
            self.rpm_estimator.set_parameters(blades=preset.blades)

    def _on_prop_spec_edited(self):
        d = self.diam_spin.value()
        p = self.pitch_spin.value()
        b = self.blades_spin.value()
        poles = self.poles_spin.value()

        spec = create_custom_spec(diameter_inch=d, pitch_inch=p, blades=b)
        self.thrust_predictor.set_propeller(spec)
        self.rpm_estimator.set_parameters(blades=b, motor_poles=poles)

    # ---------------- STREAM & PROCESSING ----------------

    def _toggle_stream(self):
        if self.audio_manager.is_streaming():
            self.audio_manager.stop_stream()
            self.stream_btn.setText("▶ Start Audio Capture")
            self.stream_btn.setObjectName("startStreamBtn")
            self.stream_btn.setStyle(self.stream_btn.style())
            self.status_bar.showMessage("Audio capture stopped.")
            self.vu_meter.setValue(0)
        else:
            dev_idx = self.device_combo.currentData()
            success = self.audio_manager.start_stream(dev_idx)
            if success:
                self.stream_btn.setText("⏹ Stop Audio Capture")
                self.stream_btn.setObjectName("stopStreamBtn")
                self.stream_btn.setStyle(self.stream_btn.style())
                self.status_bar.showMessage(f"Streaming live audio from input device [{dev_idx}].")
            else:
                QtWidgets.QMessageBox.warning(
                    self, "Audio Error",
                    "Failed to open audio input device. Please verify your microphone or try another device."
                )

    def _toggle_simulation(self, enabled: bool):
        self.is_simulating = enabled
        self.sim_rpm_slider.setEnabled(enabled)
        if enabled:
            self.status_bar.showMessage("Synthetic Motor Sound Generator enabled (Simulation mode).")
        else:
            self.status_bar.showMessage("Simulation mode disabled. Using live microphone.")

    def _on_sim_rpm_changed(self, val: int):
        self.simulated_rpm = float(val)
        self.sim_rpm_lbl.setText(f"Simulated Target: {val:,} RPM")

    def _toggle_logging(self):
        if self.data_logger.is_logging:
            path = self.data_logger.stop()
            self.log_btn.setText("⏺ Start CSV Logging")
            self.log_btn.setStyleSheet("")
            self.log_status_lbl.setText(f"Saved: {path}")
            self.status_bar.showMessage(f"Telemetry log saved to: {path}")
        else:
            path = self.data_logger.start()
            self.log_btn.setText("⏹ Stop Logging")
            self.log_btn.setStyleSheet("background-color: #dc2626; color: white;")
            self.log_status_lbl.setText(f"Logging active: {path}")
            self.status_bar.showMessage(f"Recording telemetry to: {path}")

    # ---------------- REAL-TIME PROCESSING LOOP ----------------

    def _setup_timer(self):
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self._process_frame)
        self.timer.start(40)  # 25 FPS update rate

    def _process_frame(self):
        # 1. Feed synthetic audio if simulation is active
        if self.is_simulating:
            chunk = self.sound_synth.generate_chunk(
                rpm=self.simulated_rpm,
                blades=self.blades_spin.value(),
                motor_poles=self.poles_spin.value(),
                n_samples=2048,
            )
            self.audio_manager.feed_synthetic_chunk(chunk)

        # 2. Get audio buffer and compute RPM
        audio_buffer = self.audio_manager.get_audio_buffer(n_samples=8192)
        estimate = self.rpm_estimator.estimate(audio_buffer, return_spectrum=True)

        # 3. Read electrical inputs
        voltage = self.v_spin.value()
        current = self.i_spin.value()

        # 4. Predict thrust & performance
        prediction = self.thrust_predictor.predict(
            rpm=estimate.rpm,
            voltage=voltage,
            current=current
        )

        # 5. Update UI Telemetry Cards
        if estimate.is_valid and estimate.rpm > 0:
            self.val_rpm.setText(f"{int(estimate.rpm):,} RPM")
            self.sub_rpm.setText(
                f"BPF: {estimate.fundamental_freq:.1f} Hz  |  SNR: {estimate.snr_db:.1f} dB  |  Conf: {int(estimate.confidence * 100)}%"
            )
        elif self.audio_manager.is_streaming() or self.is_simulating:
            self.val_rpm.setText(f"{int(estimate.rpm):,} RPM" if estimate.rpm > 0 else "--- RPM")
            self.sub_rpm.setText(f"Noise Floor  |  SNR: {estimate.snr_db:.1f} dB")
        else:
            self.val_rpm.setText("--- RPM")
            self.sub_rpm.setText("Stream Inactive")

        # Thrust card
        self.val_thrust.setText(f"{prediction.thrust_grams:.1f} g")
        self.sub_thrust.setText(f"{prediction.thrust_newtons:.3f} N  |  {prediction.thrust_oz:.1f} oz")

        # Power card
        self.val_power.setText(f"{prediction.electrical_power_w:.1f} W")
        self.sub_power.setText(f"Shaft: {prediction.mechanical_power_w:.1f} W  |  Aero: {prediction.aerodynamic_power_w:.1f} W")

        # Efficiency card
        self.val_eff.setText(f"{prediction.efficiency_gpw:.2f} g/W")
        self.sub_eff.setText(f"Torque: {prediction.torque_nm:.4f} N*m")

        # 6. Update VU Level Meter
        db_level = self.audio_manager.get_current_level_db()
        # Map -60 dBFS..0 dBFS to 0..100%
        vu_pct = int(max(0.0, min(100.0, (db_level + 60.0) * (100.0 / 60.0))))
        self.vu_meter.setValue(vu_pct)

        # 7. Update Visualizers
        self.spectrum_widget.update_spectrum(
            freq_axis=estimate.freq_axis,
            spectrum_db=estimate.spectrum_db,
            peak_freq=estimate.fundamental_freq,
            rpm=estimate.rpm,
            harmonics=estimate.detected_harmonics,
            is_valid=estimate.is_valid,
        )

        elapsed = time.time() - self.start_epoch
        self.history_widget.add_point(
            time_sec=round(elapsed, 1),
            rpm=estimate.rpm,
            thrust_g=prediction.thrust_grams,
            power_w=prediction.electrical_power_w,
        )

        # 8. Record to CSV Logger if active
        if self.data_logger.is_logging:
            self.data_logger.log_point(
                voltage=voltage,
                current=current,
                power=prediction.electrical_power_w,
                rpm=estimate.rpm,
                thrust_g=prediction.thrust_grams,
                thrust_n=prediction.thrust_newtons,
                efficiency_gpw=prediction.efficiency_gpw,
                snr_db=estimate.snr_db,
                confidence=estimate.confidence,
                prop_name=self.thrust_predictor.prop_spec.name,
            )

    def closeEvent(self, event):
        """Cleanup audio streams and open logs on close."""
        self.audio_manager.stop_stream()
        if self.data_logger.is_logging:
            self.data_logger.stop()
        event.accept()

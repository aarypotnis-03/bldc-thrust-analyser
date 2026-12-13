import serial.tools.list_ports
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QTabWidget,
                               QWidget, QFormLayout, QComboBox, QLineEdit,
                               QSlider, QLabel, QDialogButtonBox, QSpinBox,
                               QDoubleSpinBox, QCheckBox, QFileDialog, QPushButton,
                               QGroupBox, QMessageBox)
from PySide6.QtCore import Qt
from styles import STYLE_BUTTON_CLASSIC

class SettingsDialog(QDialog):
    def __init__(self, parent=None, config=None):
        super().__init__(parent)
        self.setWindowTitle("Configure Preferences")
        self.resize(380, 300)
        self.config = config or {}
        
        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        
        # Tab 1: Connection setup
        self.tab_conn = QWidget()
        layout_conn = QFormLayout(self.tab_conn)
        
        self.cmb_mode = QComboBox()
        self.cmb_mode.addItems(["Wi-Fi WebSocket", "Wired Serial USB"])
        self.cmb_mode.setCurrentText(self.config.get("mode", "Wi-Fi WebSocket"))
        
        self.input_ip = QLineEdit(self.config.get("ip", "192.168.4.1"))
        self.input_ip.setStyleSheet("background-color: white; border: 1px solid #808080; color: black;")
        self.input_port = QLineEdit(str(self.config.get("port", 81)))
        self.input_port.setStyleSheet("background-color: white; border: 1px solid #808080; color: black;")
        
        self.cmb_com = QComboBox()
        ports = [port.device for port in serial.tools.list_ports.comports()]
        self.cmb_com.addItems(ports)
        if self.config.get("com_port") in ports:
            self.cmb_com.setCurrentText(self.config.get("com_port"))
            
        self.cmb_baud = QComboBox()
        self.cmb_baud.addItems(["9600", "115200"])
        self.cmb_baud.setCurrentText(str(self.config.get("baud", 115200)))
        
        layout_conn.addRow("Connection Mode:", self.cmb_mode)
        layout_conn.addRow("Wi-Fi IP Address:", self.input_ip)
        layout_conn.addRow("Wi-Fi Port:", self.input_port)
        layout_conn.addRow("Serial COM Port:", self.cmb_com)
        layout_conn.addRow("Serial Baud Rate:", self.cmb_baud)
        self.tabs.addTab(self.tab_conn, "Link Mode")
        
        # Tab 2: Hardware Dynamic Thresholds
        self.tab_hw = QWidget()
        layout_hw = QFormLayout(self.tab_hw)
        
        self.slider_wd = QSlider(Qt.Horizontal)
        self.slider_wd.setRange(500, 10000)
        self.slider_wd.setValue(self.config.get("watchdog", 4000))
        self.lbl_wd_val = QLabel(f"{self.slider_wd.value()} ms")
        self.slider_wd.valueChanged.connect(lambda v: self.lbl_wd_val.setText(f"{v} ms"))
        
        self.slider_freq = QSlider(Qt.Horizontal)
        self.slider_freq.setRange(20, 500)
        self.slider_freq.setValue(self.config.get("interval", 100))
        self.lbl_freq_val = QLabel(f"{1000 / self.slider_freq.value():.1f} Hz ({self.slider_freq.value()}ms)")
        self.slider_freq.valueChanged.connect(lambda v: self.lbl_freq_val.setText(f"{1000 / v:.1f} Hz ({v}ms)"))
        
        layout_hw.addRow("Watchdog Timeout:", self.slider_wd)
        layout_hw.addRow("", self.lbl_wd_val)
        layout_hw.addRow("Telemetry Interval:", self.slider_freq)
        layout_hw.addRow("", self.lbl_freq_val)
        self.tabs.addTab(self.tab_hw, "ESP32 Limits")

        # Tab 3: Safety Limits
        self.tab_safety = QWidget()
        layout_safety = QFormLayout(self.tab_safety)
        
        self.slider_max_throttle = QSlider(Qt.Horizontal)
        self.slider_max_throttle.setRange(10, 100)
        self.slider_max_throttle.setValue(self.config.get("max_throttle_pct", 100))
        self.lbl_max_throttle_val = QLabel(f"{self.slider_max_throttle.value()} %")
        self.slider_max_throttle.valueChanged.connect(lambda v: self.lbl_max_throttle_val.setText(f"{v} %"))
        
        self.input_max_power = QLineEdit(str(self.config.get("max_power", 600.0)))
        self.input_max_power.setStyleSheet("background-color: white; border: 1px solid #808080; color: black;")
        
        layout_safety.addRow("Max Throttle Ceiling:", self.slider_max_throttle)
        layout_safety.addRow("", self.lbl_max_throttle_val)
        layout_safety.addRow("Max Power Limit (W):", self.input_max_power)
        # Tab 4: Calibration & Offsets
        self.tab_cal = QWidget()
        layout_cal = QFormLayout(self.tab_cal)
        layout_cal.setSpacing(6)
        
        self.sb_v_offset = QDoubleSpinBox()
        self.sb_v_offset.setRange(-50.0, 50.0)
        self.sb_v_offset.setSingleStep(0.0001)
        self.sb_v_offset.setDecimals(4)
        self.sb_v_offset.setSuffix(" V")
        self.sb_v_offset.setValue(float(self.config.get("voltage_offset", -1.0)))
        
        self.sb_v_scale = QDoubleSpinBox()
        self.sb_v_scale.setRange(0.0001, 10.0)
        self.sb_v_scale.setSingleStep(0.0001)
        self.sb_v_scale.setDecimals(4)
        self.sb_v_scale.setValue(float(self.config.get("voltage_scale", 1.0)))
        
        cal_v_box = QHBoxLayout()
        self.sb_meter_v = QDoubleSpinBox()
        self.sb_meter_v.setRange(0.0, 100.0)
        self.sb_meter_v.setSingleStep(0.0001)
        self.sb_meter_v.setDecimals(4)
        self.sb_meter_v.setSuffix(" V")
        self.sb_meter_v.setValue(12.35)
        
        btn_calc_v = QPushButton("Sync Multimeter")
        btn_calc_v.setStyleSheet(STYLE_BUTTON_CLASSIC)
        btn_calc_v.clicked.connect(self._sync_multimeter_voltage)
        cal_v_box.addWidget(self.sb_meter_v, 1)
        cal_v_box.addWidget(btn_calc_v)

        self.sb_i_offset = QDoubleSpinBox()
        self.sb_i_offset.setRange(-20.0, 20.0)
        self.sb_i_offset.setSingleStep(0.0001)
        self.sb_i_offset.setDecimals(4)
        self.sb_i_offset.setSuffix(" A")
        self.sb_i_offset.setValue(float(self.config.get("current_offset", 0.0)))

        self.sb_i_scale = QDoubleSpinBox()
        self.sb_i_scale.setRange(0.0001, 10.0)
        self.sb_i_scale.setSingleStep(0.0001)
        self.sb_i_scale.setDecimals(4)
        self.sb_i_scale.setValue(float(self.config.get("current_scale", 1.0)))

        btn_tare_esp = QPushButton("Tare Idle ESP Current")
        btn_tare_esp.setStyleSheet(STYLE_BUTTON_CLASSIC)
        btn_tare_esp.clicked.connect(self._tare_esp_current)

        # Thrust / Load Cell Calibration
        self.sb_t_offset = QDoubleSpinBox()
        self.sb_t_offset.setRange(-10000.0, 10000.0)
        self.sb_t_offset.setSingleStep(0.1)
        self.sb_t_offset.setDecimals(2)
        self.sb_t_offset.setSuffix(" g")
        self.sb_t_offset.setValue(float(self.config.get("thrust_offset", 0.0)))

        self.sb_t_scale = QDoubleSpinBox()
        self.sb_t_scale.setRange(0.0001, 100.0)
        self.sb_t_scale.setSingleStep(0.0001)
        self.sb_t_scale.setDecimals(4)
        self.sb_t_scale.setValue(float(self.config.get("thrust_scale", 1.0)))

        self.chk_reverse_thrust = QCheckBox("Invert Thrust Sign (Flip Load Cell Polarity)")
        self.chk_reverse_thrust.setChecked(self.config.get("reverse_thrust", False))

        layout_cal.addRow("Voltage Offset:", self.sb_v_offset)
        layout_cal.addRow("Voltage Multiplier:", self.sb_v_scale)
        layout_cal.addRow("Multimeter Calibration:", cal_v_box)
        layout_cal.addRow("Current Offset (ESP Tare):", self.sb_i_offset)
        layout_cal.addRow("Current Multiplier:", self.sb_i_scale)
        layout_cal.addRow("", btn_tare_esp)
        layout_cal.addRow("Thrust Offset (Tare):", self.sb_t_offset)
        layout_cal.addRow("Thrust Multiplier:", self.sb_t_scale)
        layout_cal.addRow("", self.chk_reverse_thrust)
        self.tabs.addTab(self.tab_cal, "Sensor Offsets")
        
        layout.addWidget(self.tabs)
        
        self.button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        layout.addWidget(self.button_box)
        
    def _sync_multimeter_voltage(self):
        raw_v = getattr(self.parent(), 'last_raw_voltage', 13.35)
        target = self.sb_meter_v.value()
        new_offset = target - (raw_v * self.sb_v_scale.value())
        self.sb_v_offset.setValue(round(new_offset, 4))

    def _tare_esp_current(self):
        raw_i = getattr(self.parent(), 'last_raw_current', 0.51)
        self.sb_i_offset.setValue(round(-raw_i * self.sb_i_scale.value(), 4))

    def get_settings(self):
        try:
            max_power = float(self.input_max_power.text().strip() or "600")
        except ValueError:
            max_power = 600.0
            
        return {
            "mode": self.cmb_mode.currentText(),
            "ip": self.input_ip.text().strip(),
            "port": int(self.input_port.text().strip() or "81"),
            "com_port": self.cmb_com.currentText(),
            "baud": int(self.cmb_baud.currentText() or "115200"),
            "watchdog": self.slider_wd.value(),
            "interval": self.slider_freq.value(),
            "max_throttle_pct": self.slider_max_throttle.value(),
            "max_power": max_power,
            "voltage_offset": self.sb_v_offset.value(),
            "voltage_scale": self.sb_v_scale.value(),
            "current_offset": self.sb_i_offset.value(),
            "current_scale": self.sb_i_scale.value(),
            "thrust_offset": self.sb_t_offset.value(),
            "thrust_scale": self.sb_t_scale.value(),
            "reverse_thrust": self.chk_reverse_thrust.isChecked()
        }


class DetailedSpecsDialog(QDialog):
    def __init__(self, parent, db_mgr, motor_model, motor_kv, motor_weight):
        super().__init__(parent)
        self.db = db_mgr
        self.motor_model = motor_model
        self.setWindowTitle(f"Datasheet Options - {motor_model}")
        self.resize(420, 260)
        self.setStyleSheet("""
            QDialog {
                background-color: #D4D0C8;
            }
            QLabel {
                font-weight: bold;
                font-size: 11px;
                color: black;
            }
            QLineEdit {
                background-color: white;
                color: black;
                border: 1px solid #808080;
                padding: 3px 5px;
                font-size: 11px;
            }
            QGroupBox {
                font-weight: bold;
                font-size: 11px;
                border: 1px solid #999999;
                margin-top: 8px;
                padding-top: 10px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 4px;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        # Title Banner
        lbl_title = QLabel(f"Export Performance Datasheet: {motor_model}")
        lbl_title.setStyleSheet("font-size: 12px; color: #000080;")
        layout.addWidget(lbl_title)

        form = QFormLayout()
        form.setSpacing(6)

        # 1. Main concise fields
        self.txt_photo = QLineEdit()
        self.txt_photo.setPlaceholderText("(Optional) Select motor photograph image...")
        btn_browse = QPushButton("Browse...")
        btn_browse.setStyleSheet(STYLE_BUTTON_CLASSIC)
        btn_browse.clicked.connect(self.browse_photo)

        photo_layout = QHBoxLayout()
        photo_layout.addWidget(self.txt_photo, 1)
        photo_layout.addWidget(btn_browse)

        self.txt_standard_props = QLineEdit("3s-7035/8040")
        self.txt_max_thrust_props = QLineEdit("3s-8043")

        form.addRow("Motor Photograph:", photo_layout)
        form.addRow("Standard Prop Note:", self.txt_standard_props)
        form.addRow("Max Thrust Prop Note:", self.txt_max_thrust_props)
        layout.addLayout(form)

        # 2. Collapsible / Optional Advanced Specs Group
        self.grp_advanced = QGroupBox("Advanced Dimensions & Specs (Optional)")
        self.grp_advanced.setCheckable(True)
        self.grp_advanced.setChecked(False) # Collapsed / unchecked by default
        
        adv_form = QFormLayout(self.grp_advanced)
        adv_form.setSpacing(4)
        
        self.txt_config = QLineEdit("12N14P")
        self.txt_stator_dia = QLineEdit("22mm")
        self.txt_stator_len = QLineEdit("12mm")
        self.txt_shaft_dia = QLineEdit("3mm")
        self.txt_dimensions = QLineEdit("Φ27×30mm")
        self.txt_idle_current = QLineEdit("0.5A")
        self.txt_max_current = QLineEdit("15A")
        self.txt_max_power = QLineEdit("160W")
        self.txt_resistance = QLineEdit("120mΩ")
        
        adv_form.addRow("Configuration:", self.txt_config)
        adv_form.addRow("Stator Dia x Len:", self.txt_stator_dia)
        adv_form.addRow("Shaft Diameter:", self.txt_shaft_dia)
        adv_form.addRow("Motor Dimensions:", self.txt_dimensions)
        adv_form.addRow("Idle Current @10V:", self.txt_idle_current)
        adv_form.addRow("Max Cont. Power (W):", self.txt_max_power)
        adv_form.addRow("Internal Resistance:", self.txt_resistance)
        
        layout.addWidget(self.grp_advanced)

        # Load existing if available
        if self.db:
            existing = self.db.get_motor_specs(motor_model)
            if existing:
                self.txt_config.setText(existing.get("configuration", "12N14P"))
                self.txt_stator_dia.setText(existing.get("stator_dia", "22mm"))
                self.txt_stator_len.setText(existing.get("stator_len", "12mm"))
                self.txt_shaft_dia.setText(existing.get("shaft_dia", "3mm"))
                self.txt_dimensions.setText(existing.get("dimensions", "Φ27×30mm"))
                self.txt_idle_current.setText(existing.get("idle_current", "0.5A"))
                self.txt_max_current.setText(existing.get("max_current", "15A"))
                self.txt_max_power.setText(existing.get("max_power", "160W"))
                self.txt_resistance.setText(existing.get("resistance", "120mΩ"))
                self.txt_standard_props.setText(existing.get("standard_props", "3s-7035/8040"))
                self.txt_max_thrust_props.setText(existing.get("max_thrust_props", "3s-8043"))
                self.txt_photo.setText(existing.get("photo_path", ""))

        # Dialog Buttons
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, self)
        buttons.button(QDialogButtonBox.Ok).setText("Generate Datasheet")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def browse_photo(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Select Motor Image", "", "Images (*.png *.jpg *.jpeg *.gif *.bmp)"
        )
        if file_path:
            self.txt_photo.setText(file_path)

    def get_specs(self):
        return {
            "has_advanced": self.grp_advanced.isChecked(),
            "configuration": self.txt_config.text(),
            "stator_dia": self.txt_stator_dia.text(),
            "stator_len": self.txt_stator_len.text(),
            "shaft_dia": self.txt_shaft_dia.text(),
            "dimensions": self.txt_dimensions.text(),
            "idle_current": self.txt_idle_current.text(),
            "max_current": self.txt_max_current.text(),
            "max_power": self.txt_max_power.text(),
            "resistance": self.txt_resistance.text(),
            "standard_props": self.txt_standard_props.text(),
            "max_thrust_props": self.txt_max_thrust_props.text(),
            "photo_path": self.txt_photo.text()
        }


class PreferencesDialog(QDialog):
    def __init__(self, parent=None, config=None):
        super().__init__(parent)
        self.config = config or {}
        self.setWindowTitle("System Preferences")
        self.resize(400, 480)
        
        # Style sheet matching the LabVIEW classic aesthetic
        self.setStyleSheet("""
            QDialog {
                background-color: #D4D0C8;
            }
            QLabel {
                color: black;
                font-weight: bold;
                font-size: 11px;
            }
            QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {
                background-color: white;
                color: black;
                border: 2px inset #808080;
                padding: 2px;
                font-family: 'Segoe UI', Tahoma, sans-serif;
                font-size: 11px;
            }
            QCheckBox {
                color: black;
                font-weight: bold;
                font-size: 11px;
            }
            QGroupBox {
                font-weight: bold;
                font-size: 11px;
                border: 1px solid #999999;
                margin-top: 10px;
                padding-top: 12px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 4px;
            }
        """)
        
        layout_main = QVBoxLayout(self)
        layout_main.setContentsMargins(15, 15, 15, 15)
        layout_main.setSpacing(10)
        
        form_general = QFormLayout()
        form_general.setSpacing(10)
        
        self.cmb_theme = QComboBox()
        self.cmb_theme.addItems(["Classic Light", "Classic Dark"])
        self.cmb_theme.setCurrentText(self.config.get("theme", "Classic Light"))
        form_general.addRow("Plot Background Theme:", self.cmb_theme)
        
        self.sb_watchdog = QSpinBox()
        self.sb_watchdog.setRange(1000, 30000)
        self.sb_watchdog.setSuffix(" milliseconds")
        self.sb_watchdog.setValue(self.config.get("watchdog", 4000))
        form_general.addRow("Heartbeat Watchdog Timeout:", self.sb_watchdog)
        
        self.sb_interval = QSpinBox()
        self.sb_interval.setRange(10, 1000)
        self.sb_interval.setSuffix(" milliseconds")
        self.sb_interval.setValue(self.config.get("interval", 100))
        form_general.addRow("Telemetry Sample Interval:", self.sb_interval)
        
        self.sb_max_power = QDoubleSpinBox()
        self.sb_max_power.setRange(50.0, 5000.0)
        self.sb_max_power.setSuffix(" Watts")
        self.sb_max_power.setValue(self.config.get("max_power", 600.0))
        form_general.addRow("Maximum Allowable Power:", self.sb_max_power)
        
        self.chk_auto_logging = QCheckBox()
        self.chk_auto_logging.setChecked(self.config.get("auto_logging", False))
        form_general.addRow("Enable Auto-Logging on Sweep:", self.chk_auto_logging)
        
        layout_main.addLayout(form_general)
        
        # Advanced / Hidden Options Group (Checkable to reveal)
        self.grp_cal = QGroupBox("Advanced Sensor Calibration & Offsets (Optional)")
        self.grp_cal.setCheckable(True)
        self.grp_cal.setChecked(False) # Collapsed / hidden by default as requested!
        
        cal_form = QFormLayout(self.grp_cal)
        cal_form.setSpacing(8)
        
        self.sb_v_offset = QDoubleSpinBox()
        self.sb_v_offset.setRange(-50.0, 50.0)
        self.sb_v_offset.setSingleStep(0.0001)
        self.sb_v_offset.setDecimals(4)
        self.sb_v_offset.setSuffix(" V")
        self.sb_v_offset.setValue(float(self.config.get("voltage_offset", -1.0)))
        
        self.sb_v_scale = QDoubleSpinBox()
        self.sb_v_scale.setRange(0.0001, 10.0)
        self.sb_v_scale.setSingleStep(0.0001)
        self.sb_v_scale.setDecimals(4)
        self.sb_v_scale.setValue(float(self.config.get("voltage_scale", 1.0)))
        
        cal_v_box = QHBoxLayout()
        self.sb_meter_v = QDoubleSpinBox()
        self.sb_meter_v.setRange(0.0, 100.0)
        self.sb_meter_v.setSingleStep(0.0001)
        self.sb_meter_v.setDecimals(4)
        self.sb_meter_v.setSuffix(" V")
        self.sb_meter_v.setValue(12.35)
        
        btn_calc_v = QPushButton("Sync Multimeter")
        btn_calc_v.setStyleSheet(STYLE_BUTTON_CLASSIC)
        btn_calc_v.clicked.connect(self._sync_multimeter_voltage)
        cal_v_box.addWidget(self.sb_meter_v, 1)
        cal_v_box.addWidget(btn_calc_v)
        
        self.sb_i_offset = QDoubleSpinBox()
        self.sb_i_offset.setRange(-20.0, 20.0)
        self.sb_i_offset.setSingleStep(0.0001)
        self.sb_i_offset.setDecimals(4)
        self.sb_i_offset.setSuffix(" A")
        self.sb_i_offset.setValue(float(self.config.get("current_offset", 0.0)))
        
        self.sb_i_scale = QDoubleSpinBox()
        self.sb_i_scale.setRange(0.0001, 10.0)
        self.sb_i_scale.setSingleStep(0.0001)
        self.sb_i_scale.setDecimals(4)
        self.sb_i_scale.setValue(float(self.config.get("current_scale", 1.0)))
        
        btn_tare_esp = QPushButton("Tare Idle ESP Current")
        btn_tare_esp.setStyleSheet(STYLE_BUTTON_CLASSIC)
        btn_tare_esp.clicked.connect(self._tare_esp_current)

        # Thrust / Load Cell Calibration
        self.sb_t_offset = QDoubleSpinBox()
        self.sb_t_offset.setRange(-10000.0, 10000.0)
        self.sb_t_offset.setSingleStep(0.1)
        self.sb_t_offset.setDecimals(2)
        self.sb_t_offset.setSuffix(" g")
        self.sb_t_offset.setValue(float(self.config.get("thrust_offset", 0.0)))

        self.sb_t_scale = QDoubleSpinBox()
        self.sb_t_scale.setRange(0.0001, 100.0)
        self.sb_t_scale.setSingleStep(0.0001)
        self.sb_t_scale.setDecimals(4)
        self.sb_t_scale.setValue(float(self.config.get("thrust_scale", 1.0)))

        self.chk_reverse_thrust = QCheckBox("Invert Thrust Sign (Flip Load Cell Polarity)")
        self.chk_reverse_thrust.setChecked(self.config.get("reverse_thrust", False))
        
        cal_form.addRow("Voltage Offset (V):", self.sb_v_offset)
        cal_form.addRow("Voltage Multiplier:", self.sb_v_scale)
        cal_form.addRow("Multimeter Calibration:", cal_v_box)
        cal_form.addRow("Current Offset (ESP Tare):", self.sb_i_offset)
        cal_form.addRow("Current Multiplier:", self.sb_i_scale)
        cal_form.addRow("", btn_tare_esp)
        cal_form.addRow("Thrust Offset (Tare):", self.sb_t_offset)
        cal_form.addRow("Thrust Multiplier:", self.sb_t_scale)
        cal_form.addRow("", self.chk_reverse_thrust)
        
        layout_main.addWidget(self.grp_cal)
        
        # Dialog buttons (OK / Cancel)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, self)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout_main.addWidget(buttons)

    def _sync_multimeter_voltage(self):
        raw_v = getattr(self.parent(), 'last_raw_voltage', 13.35)
        target = self.sb_meter_v.value()
        new_offset = target - (raw_v * self.sb_v_scale.value())
        self.sb_v_offset.setValue(round(new_offset, 4))

    def _tare_esp_current(self):
        raw_i = getattr(self.parent(), 'last_raw_current', 0.51)
        self.sb_i_offset.setValue(round(-raw_i * self.sb_i_scale.value(), 4))


class TwoPointVoltageDialog(QDialog):
    """
    2-Point Linear Voltage Calibration Wizard.
    Solves for exact Gain (m) and Offset (c) in: V_cal = m * V_raw + c
    Provides precision across the entire operating voltage range (e.g. 7V - 25V).
    """
    def __init__(self, parent=None, config=None):
        super().__init__(parent)
        self.parent_window = parent
        self.config = config or {}
        self.calculated_scale = 1.0
        self.calculated_offset = 0.0
        self.setWindowTitle("2-Point Linear Voltage Calibration Wizard")
        self.resize(440, 380)
        self.setStyleSheet("""
            QDialog { background-color: #D4D0C8; }
            QLabel { color: black; font-weight: bold; font-size: 11px; }
            QLineEdit, QDoubleSpinBox {
                background-color: white; color: black;
                border: 2px inset #808080; padding: 3px; font-size: 11px;
            }
            QGroupBox {
                font-weight: bold; font-size: 11px; border: 1px solid #999999;
                margin-top: 8px; padding-top: 10px;
            }
            QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        lbl_desc = QLabel(
            "Calibrate using 2 known voltage points (e.g., lower voltage and higher voltage)\n"
            "to calculate both the exact Gain Slope (m) and Additive Offset (c)."
        )
        lbl_desc.setStyleSheet("font-weight: normal; color: #000080; font-size: 10px;")
        layout.addWidget(lbl_desc)

        # Point 1 (Low Voltage)
        grp_pt1 = QGroupBox("Calibration Point 1 (e.g. Discharged / Lower Voltage)")
        form_pt1 = QFormLayout(grp_pt1)
        form_pt1.setSpacing(6)
        
        self.sb_pt1_meter = QDoubleSpinBox()
        self.sb_pt1_meter.setRange(0.0, 100.0)
        self.sb_pt1_meter.setDecimals(4)
        self.sb_pt1_meter.setSingleStep(0.0001)
        self.sb_pt1_meter.setValue(12.0900)
        
        self.sb_pt1_raw = QDoubleSpinBox()
        self.sb_pt1_raw.setRange(0.0, 100.0)
        self.sb_pt1_raw.setDecimals(4)
        self.sb_pt1_raw.setSingleStep(0.0001)
        self.sb_pt1_raw.setValue(12.8000)
        
        btn_sample_pt1 = QPushButton("Sample Live Raw Voltage")
        btn_sample_pt1.setStyleSheet(STYLE_BUTTON_CLASSIC)
        def sample_pt1():
            raw_v = getattr(self.parent_window, 'last_raw_voltage', 12.80)
            self.sb_pt1_raw.setValue(raw_v)
        btn_sample_pt1.clicked.connect(sample_pt1)

        form_pt1.addRow("Multimeter Actual (V):", self.sb_pt1_meter)
        form_pt1.addRow("Raw INA226 Sensor (V):", self.sb_pt1_raw)
        form_pt1.addRow("", btn_sample_pt1)
        layout.addWidget(grp_pt1)

        # Point 2 (High Voltage)
        grp_pt2 = QGroupBox("Calibration Point 2 (e.g. Fresh / Higher Voltage)")
        form_pt2 = QFormLayout(grp_pt2)
        form_pt2.setSpacing(6)
        
        self.sb_pt2_meter = QDoubleSpinBox()
        self.sb_pt2_meter.setRange(0.0, 100.0)
        self.sb_pt2_meter.setDecimals(4)
        self.sb_pt2_meter.setSingleStep(0.0001)
        self.sb_pt2_meter.setValue(12.3500)
        
        self.sb_pt2_raw = QDoubleSpinBox()
        self.sb_pt2_raw.setRange(0.0, 100.0)
        self.sb_pt2_raw.setDecimals(4)
        self.sb_pt2_raw.setSingleStep(0.0001)
        self.sb_pt2_raw.setValue(13.3500)
        
        btn_sample_pt2 = QPushButton("Sample Live Raw Voltage")
        btn_sample_pt2.setStyleSheet(STYLE_BUTTON_CLASSIC)
        def sample_pt2():
            raw_v = getattr(self.parent_window, 'last_raw_voltage', 13.35)
            self.sb_pt2_raw.setValue(raw_v)
        btn_sample_pt2.clicked.connect(sample_pt2)

        form_pt2.addRow("Multimeter Actual (V):", self.sb_pt2_meter)
        form_pt2.addRow("Raw INA226 Sensor (V):", self.sb_pt2_raw)
        form_pt2.addRow("", btn_sample_pt2)
        layout.addWidget(grp_pt2)

        # Buttons
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, self)
        buttons.button(QDialogButtonBox.Ok).setText("Calculate & Apply 2-Point Calibration")
        buttons.accepted.connect(self.calculate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def calculate_and_accept(self):
        v1_meter = self.sb_pt1_meter.value()
        v1_raw = self.sb_pt1_raw.value()
        v2_meter = self.sb_pt2_meter.value()
        v2_raw = self.sb_pt2_raw.value()

        if abs(v2_raw - v1_raw) < 0.05:
            QMessageBox.warning(
                self, "Calibration Error",
                "The two raw voltage points are too close to each other (<0.05V)!\n"
                "Please use two points with different voltages (e.g., a discharged pack and a charged pack)."
            )
            return

        # Solve system of linear equations:
        # v1_meter = m * v1_raw + c
        # v2_meter = m * v2_raw + c
        m = (v2_meter - v1_meter) / (v2_raw - v1_raw)
        c = v1_meter - (m * v1_raw)

        self.calculated_scale = round(m, 4)
        self.calculated_offset = round(c, 4)
        self.accept()

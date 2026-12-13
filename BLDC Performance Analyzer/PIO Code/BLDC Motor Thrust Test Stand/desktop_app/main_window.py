import os
import time
import csv
import json
import sqlite3
import html
import numpy as np
import pyqtgraph as pg

from PySide6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
                               QPushButton, QComboBox, QLabel, QGroupBox, QGridLayout, 
                               QFileDialog, QMessageBox, QCheckBox, QSlider, QLineEdit, 
                               QProgressBar, QFrame, QSplitter, QPlainTextEdit, QTableWidget, 
                               QTableWidgetItem, QListWidget, QDialog, QTabWidget, 
                               QFormLayout, QDialogButtonBox, QStatusBar, QSpinBox, 
                               QDoubleSpinBox, QTextBrowser, QInputDialog)
from PySide6.QtCore import Signal, Slot, Qt, QTimer, QUrl
from PySide6.QtGui import QFont, QAction

# Import modular components
from styles import (STYLE_BUTTON_CLASSIC, STYLE_BUTTON_CONNECT, STYLE_BUTTON_DISCONNECT,
                    STYLE_BUTTON_SWEEP_START, STYLE_BUTTON_SWEEP_ACTIVE, STYLE_BUTTON_KILL,
                    STYLE_LED_OFF, STYLE_LED_ON, STYLE_LED_WARN, STYLE_LED_ERROR)
from database import DatabaseManager
from workers import WebSocketWorker, SerialWorker
from widgets import ClickablePlotWidget
from dialogs import SettingsDialog, DetailedSpecsDialog, PreferencesDialog, TwoPointVoltageDialog

APP_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(APP_DIR, "daq_config.json")

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Aviators DAQ - Drone Configuration Analyzer")
        self.resize(1260, 780)
        self.setMinimumSize(950, 600)
        
        # Load local settings config
        self.config = self.load_configuration()
        
        # Initialize Database Manager
        self.db = DatabaseManager()
        
        # Plot Data Arrays
        self.time_x = []
        self.arr_throttle = []
        self.arr_thrust = []
        self.arr_voltage = []
        self.arr_current = []
        self.arr_power = []
        self.arr_efficiency = []
        self.arr_is_sweeping = []
        self.ptr = 0
        self.x_source = "time"
        self.x_axis_mode = "rolling"
        
        # Diagnostics
        self.packet_count = 0
        self.hz_counter = 0
        self.last_hz_time = time.time()
        self.connected_time_start = None
        self.max_points = 200
        self.x_axis_mode = "rolling"
        self.last_raw_voltage = 13.35
        self.last_raw_current = 0.51
        self.last_raw_thrust = 0.0
        
        # Active workers
        self.worker = None
        self.is_logging = False
        self.logged_data = []
        self.log_start_time = 0
        
        self.sweep_active = False
        self.sweep_start_throttle = 1000
        self.sweep_end_throttle = 2000

        # Heartbeat timer
        self.heartbeat_timer = QTimer()
        self.heartbeat_timer.setInterval(200)
        self.heartbeat_timer.timeout.connect(self.send_heartbeat)

        # Diagnostics LED updater
        self.led_timeout_timer = QTimer()
        self.led_timeout_timer.setInterval(500)
        self.led_timeout_timer.timeout.connect(self.check_led_liveness)
        self.last_packet_time = 0
        
        # UI updates timer
        self.status_bar_timer = QTimer()
        self.status_bar_timer.setInterval(1000)
        self.status_bar_timer.timeout.connect(self.update_status_bar)

        # Throttled plot update timer (decouples drawing from data RX rate)
        self.plot_update_timer = QTimer()
        self.plot_update_timer.setInterval(150) # Redraw at ~6.7 Hz (every 150ms)
        self.plot_update_timer.timeout.connect(self.update_plots)
        self.plot_update_timer.start()

        self.apply_classic_theme()
        
        # Build layout
        self.init_ui()
        self.create_menu_actions()
        self.apply_plot_theme()
        self.load_database_history()
        self.load_catalog_lists()
        
        self.led_timeout_timer.start()
        self.status_bar_timer.start()

    def load_configuration(self):
        default = {
            "mode": "Wi-Fi WebSocket",
            "ip": "192.168.4.1",
            "port": 81,
            "com_port": "",
            "baud": 115200,
            "watchdog": 4000,
            "interval": 100,
            "max_throttle_pct": 100,
            "max_power": 600.0,
            "theme": "Classic Light",
            "auto_logging": False,
            "voltage_offset": -1.0,
            "voltage_scale": 1.0,
            "current_offset": 0.0,
            "current_scale": 1.0,
            "thrust_offset": 0.0,
            "thrust_scale": 1.0,
            "reverse_thrust": False
        }
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, 'r') as file:
                    data = json.load(file)
                    default.update(data)
            except:
                pass
        return default

    def save_configuration(self):
        try:
            with open(CONFIG_FILE, 'w') as file:
                json.dump(self.config, file, indent=4)
        except Exception as e:
            self.log_console(f"Config Save Error: {e}", "error")

    def apply_classic_theme(self):
        # Applies classic LabVIEW grey and 3D bevel colors
        self.setStyleSheet("""
            QMainWindow {
                background-color: #D4D0C8;
            }
            QWidget {
                color: black;
                font-family: 'Segoe UI', Tahoma, sans-serif;
            }
            QGroupBox {
                border: 2px inset #FFFFFF;
                border-radius: 0px;
                margin-top: 10px;
                font-weight: bold;
                font-size: 11px;
                background-color: #D4D0C8;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 4px;
                color: #000080;
            }
            QPushButton {
                background-color: #E0E0E0;
                border: 2px outset #FFFFFF;
                color: black;
                font-weight: bold;
                font-size: 11px;
                padding: 4px 10px;
                min-height: 20px;
            }
            QPushButton:hover {
                background-color: #EEEEEE;
            }
            QPushButton:pressed {
                border: 2px inset #FFFFFF;
                background-color: #CCCCCC;
            }
            QPushButton:disabled {
                color: #808080;
                border: 2px outset #EEEEEE;
                background-color: #D3D3D3;
            }
            QLineEdit {
                background-color: white;
                border: 2px inset #808080;
                color: black;
                padding: 2px;
                font-family: 'Consolas', monospace;
                min-height: 18px;
            }
            QSlider::groove:horizontal {
                border: 2px inset #808080;
                height: 8px;
                background: #FFFFFF;
            }
            QSlider::handle:horizontal {
                background: #E0E0E0;
                border: 2px outset #FFFFFF;
                width: 12px;
                height: 20px;
                margin: -6px 0;
            }
            QSlider::handle:horizontal:pressed {
                border: 2px inset #FFFFFF;
            }
            QProgressBar {
                border: 2px inset #808080;
                border-radius: 0px;
                background: #FFFFFF;
                text-align: center;
                color: black;
                font-weight: bold;
                font-size: 10px;
            }
            QProgressBar::chunk {
                background-color: #000080;
            }
            QCheckBox {
                spacing: 8px;
                font-size: 11px;
                color: black;
            }
            QCheckBox::indicator {
                width: 12px;
                height: 12px;
                border: 2px inset #808080;
                background-color: white;
            }
            QCheckBox::indicator:checked {
                image: none;
                background-color: #000080;
                border: 3px solid white;
            }
            QComboBox {
                background-color: white;
                border: 2px inset #808080;
                border-radius: 0px;
                padding: 2px 4px;
                color: black;
            }
            QComboBox QAbstractItemView {
                background-color: white;
                color: black;
                selection-background-color: #000080;
                selection-color: white;
                border: 1px solid #808080;
            }
            QComboBox::drop-down {
                subcontrol-origin: padding;
                subcontrol-position: top right;
                width: 16px;
                border-left: 1px solid #808080;
            }
            QMenuBar {
                background-color: #D4D0C8;
                border-bottom: 1px solid #808080;
            }
            QMenuBar::item {
                spacing: 3px;
                padding: 4px 8px;
                background: transparent;
            }
            QMenuBar::item:selected {
                background: #B4B0A8;
            }
            QMenu {
                background-color: #D4D0C8;
                border: 1px solid #808080;
            }
            QMenu::item:selected {
                background-color: #000080;
                color: white;
            }
            QStatusBar {
                background-color: #D4D0C8;
                border-top: 1px solid #808080;
                font-size: 11px;
                color: black;
            }
        """)

    def init_ui(self):
        # 1. Main Tabbed Layout below Title Bar
        self.main_tabs = QTabWidget()
        self.setCentralWidget(self.main_tabs)
        self.main_tabs.setStyleSheet("""
            QTabWidget::pane {
                border: 2px inset #808080;
                background-color: #D4D0C8;
            }
            QTabBar::tab {
                font-weight: bold;
                font-size: 11px;
                padding: 6px 16px;
                background-color: #D4D0C8;
                border: 2px outset #FFFFFF;
                border-bottom: none;
                color: black;
            }
            QTabBar::tab:selected {
                background-color: #E0E0E0;
                border: 2px inset #FFFFFF;
                border-bottom: none;
            }
        """)

        # ------------------------------------------
        # TAB 1: Real-time Test Deck
        # ------------------------------------------
        live_tab = QWidget()
        layout_live = QVBoxLayout(live_tab)
        layout_live.setContentsMargins(6, 6, 6, 6)
        layout_live.setSpacing(6)

        # TOP TOOLBAR: STATUS & PERSISTENT ACTIONS
        top_header = QHBoxLayout()
        top_header.setSpacing(10)
        
        # Logo Label
        self.lbl_title_banner = QLabel("Aviators Test Deck")
        self.lbl_title_banner.setFont(QFont("Segoe UI", 13, QFont.Bold))
        self.lbl_title_banner.setStyleSheet("color: #000080; letter-spacing: 0.5px;")
        top_header.addWidget(self.lbl_title_banner)

        # Visual LED Indicators
        self.led_wifi = QLabel()
        self.led_wifi.setFixedSize(10, 10)
        self.led_wifi.setStyleSheet(STYLE_LED_OFF)
        self.lbl_led_wifi = QLabel("Link")
        self.lbl_led_wifi.setStyleSheet("font-size: 10px; font-weight: bold; color: black;")
        
        self.led_server = QLabel()
        self.led_server.setFixedSize(10, 10)
        self.led_server.setStyleSheet(STYLE_LED_OFF)
        self.lbl_led_server = QLabel("Stream")
        self.lbl_led_server.setStyleSheet("font-size: 10px; font-weight: bold; color: black;")

        self.led_hx711 = QLabel()
        self.led_hx711.setFixedSize(10, 10)
        self.led_hx711.setStyleSheet(STYLE_LED_OFF)
        self.lbl_led_hx711 = QLabel("Thrust")
        self.lbl_led_hx711.setStyleSheet("font-size: 10px; font-weight: bold; color: black;")

        self.led_ina226 = QLabel()
        self.led_ina226.setFixedSize(10, 10)
        self.led_ina226.setStyleSheet(STYLE_LED_OFF)
        self.lbl_led_ina226 = QLabel("Shunt")
        self.lbl_led_ina226.setStyleSheet("font-size: 10px; font-weight: bold; color: black;")

        # Connection Mode Label
        self.lbl_status = QLabel("Offline (Unconnected)")
        self.lbl_status.setFont(QFont("Segoe UI", 10, QFont.Bold))
        self.lbl_status.setStyleSheet("color: #FF0000;")

        top_header.addWidget(self.led_wifi)
        top_header.addWidget(self.lbl_led_wifi)
        top_header.addWidget(self.led_server)
        top_header.addWidget(self.lbl_led_server)
        top_header.addWidget(self.led_hx711)
        top_header.addWidget(self.lbl_led_hx711)
        top_header.addWidget(self.led_ina226)
        top_header.addWidget(self.lbl_led_ina226)
        top_header.addWidget(self.lbl_status)
        
        top_header.addStretch()

        # Connect Button
        self.btn_connect = QPushButton("Connect Rig")
        self.btn_connect.setStyleSheet(STYLE_BUTTON_CLASSIC)
        self.btn_connect.clicked.connect(self.toggle_connection)
        top_header.addWidget(self.btn_connect)

        # Zero Scale Button
        self.btn_tare = QPushButton("Zero/Tare Scale")
        self.btn_tare.setStyleSheet(STYLE_BUTTON_CLASSIC)
        self.btn_tare.setEnabled(False)
        self.btn_tare.clicked.connect(self.send_tare)
        top_header.addWidget(self.btn_tare)

        # Configure settings popup button
        self.btn_config = QPushButton("Configure...")
        self.btn_config.setStyleSheet(STYLE_BUTTON_CLASSIC)
        self.btn_config.clicked.connect(self.open_settings_dialog)
        top_header.addWidget(self.btn_config)

        # Emergency Shutdown Button
        self.btn_kill = QPushButton("EMERGENCY SHUTDOWN")
        self.btn_kill.setStyleSheet(STYLE_BUTTON_KILL)
        self.btn_kill.clicked.connect(self.trigger_kill)
        top_header.addWidget(self.btn_kill)

        layout_live.addLayout(top_header)

        # Horizontal divider
        div = QFrame()
        div.setFrameShape(QFrame.HLine)
        div.setFrameShadow(QFrame.Sunken)
        div.setStyleSheet("background-color: #808080;")
        layout_live.addWidget(div)

        # Splitting Left Sidebar and Live Charts Panel
        main_splitter = QSplitter(Qt.Horizontal)
        main_splitter.setStyleSheet("QSplitter::handle { background-color: #808080; width: 4px; }")

        # LEFT SIDEBAR COMPACT PANEL
        sidebar = QWidget()
        sidebar.setMinimumWidth(275)
        sidebar.setMaximumWidth(350)
        layout_sidebar = QVBoxLayout(sidebar)
        layout_sidebar.setContentsMargins(0, 0, 0, 0)
        layout_sidebar.setSpacing(8)
        layout_sidebar.setAlignment(Qt.AlignTop)

        self.sidebar_widget_wrapper = sidebar

        # A. Manual Fader Control
        group_manual = QGroupBox("1. Manual Fader Control")
        layout_manual = QVBoxLayout()
        layout_manual.setSpacing(6)
        
        self.chk_manual_lock = QCheckBox("Unlock Manual Slider")
        self.chk_manual_lock.setEnabled(False)
        self.chk_manual_lock.stateChanged.connect(self.toggle_manual_lock)
        
        self.slider_throttle = QSlider(Qt.Horizontal)
        self.slider_throttle.setRange(1000, 2000)
        self.slider_throttle.setValue(1000)
        self.slider_throttle.setEnabled(False)
        self.slider_throttle.valueChanged.connect(self.slider_moved)
        
        layout_presets = QGridLayout()
        layout_presets.setSpacing(4)
        presets = [("0%", 1000), ("25%", 1250), ("50%", 1500), ("75%", 1750), ("100%", 2000)]
        self.preset_buttons = []
        for idx, (label, val) in enumerate(presets):
            btn = QPushButton(label)
            btn.setEnabled(False)
            btn.setStyleSheet("padding: 2px; font-size: 10px; min-height: 18px;")
            btn.clicked.connect(lambda checked=False, v=val: self.set_throttle_value(v))
            layout_presets.addWidget(btn, 0, idx)
            self.preset_buttons.append(btn)
            
        layout_manual.addWidget(self.chk_manual_lock)
        layout_manual.addWidget(self.slider_throttle)
        layout_manual.addLayout(layout_presets)
        group_manual.setLayout(layout_manual)
        layout_sidebar.addWidget(group_manual)

        # B. Sweep Parameters
        group_sweep = QGroupBox("2. Sweep Parameters")
        layout_sweep = QGridLayout()
        layout_sweep.setSpacing(4)
        
        self.input_sweep_start = QLineEdit("0")
        self.input_sweep_end = QLineEdit("30")
        self.input_sweep_step = QLineEdit("10")
        self.input_sweep_dur = QLineEdit("1.5")
        
        self.btn_sweep_start = QPushButton("Start Test Sweep")
        self.btn_sweep_start.setStyleSheet(STYLE_BUTTON_CLASSIC)
        self.btn_sweep_start.setEnabled(False)
        self.btn_sweep_start.clicked.connect(self.start_sweep_test)
        
        self.progress_sweep = QProgressBar()
        self.progress_sweep.setValue(0)
        
        layout_sweep.addWidget(QLabel("Start %:"), 0, 0)
        layout_sweep.addWidget(self.input_sweep_start, 0, 1)
        layout_sweep.addWidget(QLabel("End %:"), 1, 0)
        layout_sweep.addWidget(self.input_sweep_end, 1, 1)
        layout_sweep.addWidget(QLabel("Step %:"), 2, 0)
        layout_sweep.addWidget(self.input_sweep_step, 2, 1)
        layout_sweep.addWidget(QLabel("Dur (s):"), 3, 0)
        layout_sweep.addWidget(self.input_sweep_dur, 3, 1)
        layout_sweep.addWidget(self.btn_sweep_start, 4, 0, 1, 2)
        layout_sweep.addWidget(self.progress_sweep, 5, 0, 1, 2)
        group_sweep.setLayout(layout_sweep)
        layout_sidebar.addWidget(group_sweep)

        # C. Logging
        group_log = QGroupBox("3. Logging Controls")
        layout_log = QVBoxLayout()
        layout_log.setSpacing(6)
        
        self.btn_log = QPushButton("Start Logging Run")
        self.btn_log.setStyleSheet(STYLE_BUTTON_CLASSIC)
        self.btn_log.setEnabled(False)
        self.btn_log.clicked.connect(self.toggle_logging)
        
        self.btn_export = QPushButton("Export Run CSV")
        self.btn_export.setStyleSheet(STYLE_BUTTON_CLASSIC)
        self.btn_export.setEnabled(False)
        self.btn_export.clicked.connect(self.export_data_csv)
        
        self.lbl_log_rows = QLabel("Log Count: 0 points")
        self.lbl_log_rows.setAlignment(Qt.AlignCenter)
        self.lbl_log_rows.setStyleSheet("color: black; font-weight: bold; font-size: 10px;")
        
        layout_log.addWidget(self.btn_log)
        layout_log.addWidget(self.btn_export)
        layout_log.addWidget(self.lbl_log_rows)
        group_log.setLayout(layout_log)
        layout_sidebar.addWidget(group_log)

        # D. Calibration Settings
        group_cal = QGroupBox("4. Calibration & Offsets")
        layout_cal = QFormLayout()
        layout_cal.setSpacing(4)
        
        self.input_weight = QLineEdit("500")
        self.btn_calibrate = QPushButton("Calibrate Scale")
        self.btn_calibrate.setStyleSheet(STYLE_BUTTON_CLASSIC)
        self.btn_calibrate.setEnabled(False)
        self.btn_calibrate.clicked.connect(self.send_calibrate)
        
        self.chk_invert_thrust = QCheckBox("Invert Thrust Sign")
        self.chk_invert_thrust.setChecked(self.config.get("reverse_thrust", False))
        self.chk_invert_thrust.stateChanged.connect(self.toggle_invert_thrust)
        
        layout_cal.addRow("Weight Ref (g):", self.input_weight)
        layout_cal.addRow("", self.btn_calibrate)
        layout_cal.addRow("", self.chk_invert_thrust)

        box_thrust_mult = QHBoxLayout()
        self.input_thrust_scale = QLineEdit(str(self.config.get("thrust_scale", 1.0)))
        self.btn_apply_thrust_scale = QPushButton("Apply Multiplier")
        self.btn_apply_thrust_scale.setStyleSheet(STYLE_BUTTON_CLASSIC)
        self.btn_apply_thrust_scale.clicked.connect(self.apply_thrust_scale_from_sidebar)
        box_thrust_mult.addWidget(self.input_thrust_scale, 1)
        box_thrust_mult.addWidget(self.btn_apply_thrust_scale)
        layout_cal.addRow("Thrust Mult:", box_thrust_mult)

        box_esp_scale = QHBoxLayout()
        self.input_esp_scale = QLineEdit("-7050.0")
        self.btn_send_esp_scale = QPushButton("Set ESP Factor")
        self.btn_send_esp_scale.setStyleSheet(STYLE_BUTTON_CLASSIC)
        self.btn_send_esp_scale.clicked.connect(self.send_esp_scale_from_sidebar)
        box_esp_scale.addWidget(self.input_esp_scale, 1)
        box_esp_scale.addWidget(self.btn_send_esp_scale)
        layout_cal.addRow("ESP Factor:", box_esp_scale)

        self.input_meter_v = QLineEdit("12.3500")
        self.btn_calibrate_v = QPushButton("Quick 1-Point Voltage")
        self.btn_calibrate_v.setStyleSheet(STYLE_BUTTON_CLASSIC)
        self.btn_calibrate_v.clicked.connect(self.calibrate_voltage_from_sidebar)
        
        self.btn_2point_v = QPushButton("2-Point Voltage Wizard...")
        self.btn_2point_v.setStyleSheet(STYLE_BUTTON_CLASSIC)
        self.btn_2point_v.clicked.connect(self.open_two_point_voltage_dialog)
        
        layout_cal.addRow("Multimeter (V):", self.input_meter_v)
        layout_cal.addRow("", self.btn_calibrate_v)
        layout_cal.addRow("", self.btn_2point_v)

        box_esp_i = QHBoxLayout()
        self.input_esp_current = QLineEdit(f"{abs(float(self.config.get('current_offset', -0.1585))):.4f}")
        self.btn_apply_esp_offset = QPushButton("Offset ESP Draw")
        self.btn_apply_esp_offset.setStyleSheet(STYLE_BUTTON_CLASSIC)
        self.btn_apply_esp_offset.clicked.connect(self.apply_esp_current_from_sidebar)
        box_esp_i.addWidget(self.input_esp_current, 1)
        box_esp_i.addWidget(self.btn_apply_esp_offset)
        layout_cal.addRow("ESP Draw (A):", box_esp_i)

        self.btn_tare_current = QPushButton("Tare All Idle Current")
        self.btn_tare_current.setStyleSheet(STYLE_BUTTON_CLASSIC)
        self.btn_tare_current.clicked.connect(self.tare_current_from_sidebar)
        layout_cal.addRow("", self.btn_tare_current)

        group_cal.setLayout(layout_cal)
        layout_sidebar.addWidget(group_cal)
        
        # E. Test Run Metadata Settings
        group_meta = QGroupBox("5. Test Run Metadata")
        layout_meta = QFormLayout()
        layout_meta.setSpacing(6)
        
        self.cmb_battery = QComboBox()
        self.cmb_battery.setEditable(True)
        
        self.cmb_propeller = QComboBox()
        self.cmb_propeller.setEditable(True)
        
        self.cmb_motor = QComboBox()
        self.cmb_motor.setEditable(True)
        
        self.input_motor_kv = QLineEdit("1400")
        
        self.input_motor_weight = QLineEdit("52")
        
        self.cmb_esc = QComboBox()
        self.cmb_esc.setEditable(True)
        
        self.input_notes = QLineEdit("")
        self.input_notes.setPlaceholderText("Optional test notes...")
        
        lbl_lipo = QLabel("LiPo Battery:")
        lbl_prop = QLabel("Propeller:")
        lbl_motor = QLabel("Motor Model:")
        lbl_kv = QLabel("Motor KV (rpm/V):")
        lbl_weight_g = QLabel("Motor Weight (g):")
        lbl_esc = QLabel("ESC Model:")
        lbl_notes = QLabel("Test Notes:")
        
        for lbl in [lbl_lipo, lbl_prop, lbl_motor, lbl_kv, lbl_weight_g, lbl_esc, lbl_notes]:
            lbl.setStyleSheet("font-size: 11px; font-weight: bold; color: black;")
        
        layout_meta.addRow(lbl_lipo, self.cmb_battery)
        layout_meta.addRow(lbl_prop, self.cmb_propeller)
        layout_meta.addRow(lbl_motor, self.cmb_motor)
        layout_meta.addRow(lbl_kv, self.input_motor_kv)
        layout_meta.addRow(lbl_weight_g, self.input_motor_weight)
        layout_meta.addRow(lbl_esc, self.cmb_esc)
        layout_meta.addRow(lbl_notes, self.input_notes)
        group_meta.setLayout(layout_meta)
        layout_sidebar.addWidget(group_meta)
        
        main_splitter.addWidget(sidebar)

        # RIGHT PANEL: DIGITAL DISPLAYS, GRAPHS & CONSOLE
        right_panel_container = QSplitter(Qt.Vertical)
        right_panel_container.setStyleSheet("QSplitter::handle { background-color: #808080; height: 4px; }")

        upper_dashboard = QWidget()
        layout_upper = QVBoxLayout(upper_dashboard)
        layout_upper.setContentsMargins(0, 0, 0, 0)
        layout_upper.setSpacing(6)

        # Digital Indicators Grid
        layout_cards = QGridLayout()
        layout_cards.setSpacing(4)
        
        self.card_thrust, self.lbl_val_thrust = self.create_digital_indicator("THRUST MEASURED", "g")
        self.card_throttle, self.lbl_val_throttle = self.create_digital_indicator("THROTTLE PULSE", "µs")
        self.card_power, self.lbl_val_power = self.create_digital_indicator("POWER DRAW", "W")
        self.card_voltage, self.lbl_val_voltage = self.create_digital_indicator("BUS VOLTAGE", "V")
        self.card_current, self.lbl_val_current = self.create_digital_indicator("CURRENT DRAW", "A")
        self.card_eff, self.lbl_val_eff = self.create_digital_indicator("PROPULSION EFFICIENCY", "g/W")

        layout_cards.addWidget(self.card_thrust, 0, 0)
        layout_cards.addWidget(self.card_throttle, 0, 1)
        layout_cards.addWidget(self.card_power, 0, 2)
        layout_cards.addWidget(self.card_voltage, 1, 0)
        layout_cards.addWidget(self.card_current, 1, 1)
        layout_cards.addWidget(self.card_eff, 1, 2)
        layout_upper.addLayout(layout_cards)

        # Plot Controls Toolbar
        self.toolbar_plots_widget = QWidget()
        toolbar_plots = QHBoxLayout(self.toolbar_plots_widget)
        toolbar_plots.setContentsMargins(0, 0, 0, 0)
        toolbar_plots.setSpacing(8)
        
        self.chk_show_thrust = QCheckBox("Thrust")
        self.chk_show_thrust.setChecked(True)
        self.chk_show_thrust.stateChanged.connect(self.update_plot_visibilities)
        self.chk_show_power = QCheckBox("Power")
        self.chk_show_power.setChecked(True)
        self.chk_show_power.stateChanged.connect(self.update_plot_visibilities)
        self.chk_show_elec = QCheckBox("Voltage/Current")
        self.chk_show_elec.setChecked(True)
        self.chk_show_elec.stateChanged.connect(self.update_plot_visibilities)
        self.chk_show_eff = QCheckBox("Efficiency")
        self.chk_show_eff.setChecked(True)
        self.chk_show_eff.stateChanged.connect(self.update_plot_visibilities)
        
        # Smooth telemetry option
        self.chk_smooth = QCheckBox("Smooth")
        self.chk_smooth.setChecked(False)
        self.chk_smooth.stateChanged.connect(self.update_plots)

        # X-Axis Source Selection (Time vs Throttle % Averaging)
        self.cmb_x_source = QComboBox()
        self.cmb_x_source.addItems(["Time", "Throttle %"])
        self.cmb_x_source.currentIndexChanged.connect(self.toggle_x_source)

        self.cmb_axis_mode = QComboBox()
        self.cmb_axis_mode.addItems(["Rolling", "Continuous"])
        self.cmb_axis_mode.currentIndexChanged.connect(self.toggle_axis_mode)
        
        self.btn_autofit = QPushButton("Auto-Fit View")
        self.btn_autofit.setStyleSheet(STYLE_BUTTON_CLASSIC)
        self.btn_autofit.clicked.connect(self.auto_fit_all_plots)
        
        self.btn_clear_plots = QPushButton("Clear Graphs")
        self.btn_clear_plots.setStyleSheet(STYLE_BUTTON_CLASSIC)
        self.btn_clear_plots.clicked.connect(self.clear_charts)
        
        toolbar_plots.addWidget(self.chk_show_thrust)
        toolbar_plots.addWidget(self.chk_show_power)
        toolbar_plots.addWidget(self.chk_show_elec)
        toolbar_plots.addWidget(self.chk_show_eff)
        toolbar_plots.addWidget(self.chk_smooth)
        toolbar_plots.addStretch()
        toolbar_plots.addWidget(QLabel("X-Axis:"))
        toolbar_plots.addWidget(self.cmb_x_source)
        toolbar_plots.addWidget(QLabel("Axis Limit:"))
        toolbar_plots.addWidget(self.cmb_axis_mode)
        toolbar_plots.addWidget(self.btn_autofit)
        toolbar_plots.addWidget(self.btn_clear_plots)
        
        layout_upper.addWidget(self.toolbar_plots_widget)

        # Graphs splitter
        self.plot_splitter_v = QSplitter(Qt.Vertical)
        self.plot_splitter_v.setStyleSheet("QSplitter::handle { background-color: #808080; height: 3px; }")
        
        self.plot_splitter_h1 = QSplitter(Qt.Horizontal)
        self.plot_splitter_h1.setStyleSheet("QSplitter::handle { background-color: #808080; width: 3px; }")
        
        self.plot_splitter_h2 = QSplitter(Qt.Horizontal)
        self.plot_splitter_h2.setStyleSheet("QSplitter::handle { background-color: #808080; width: 3px; }")

        # 4 Chart objects
        self.plot_thrust = self.create_labview_chart_plot("Thrust Curve (grams)", "Thrust", "g")
        self.curve_thrust = self.plot_thrust.plot(pen=pg.mkPen('#FF1744', width=2))
        
        self.plot_power = self.create_labview_chart_plot("Power Draw (Watts)", "Power", "W")
        self.curve_power = self.plot_power.plot(pen=pg.mkPen('#FF9100', width=2))
        
        self.plot_elec = self.create_labview_chart_plot("Voltage / Current", "Voltage / Current", "V / A")
        self.curve_voltage = self.plot_elec.plot(pen=pg.mkPen('#00E5FF', width=2), name="Voltage")
        self.curve_current = self.plot_elec.plot(pen=pg.mkPen('#00E676', width=2), name="Current")
        
        self.plot_eff = self.create_labview_chart_plot("Efficiency (g/W)", "Propulsion Efficiency", "g/W")
        self.curve_eff = self.plot_eff.plot(pen=pg.mkPen('#D500F9', width=2))

        self.plot_splitter_h1.addWidget(self.plot_thrust)
        self.plot_splitter_h1.addWidget(self.plot_power)
        self.plot_splitter_h2.addWidget(self.plot_elec)
        self.plot_splitter_h2.addWidget(self.plot_eff)
        
        self.plot_splitter_v.addWidget(self.plot_splitter_h1)
        self.plot_splitter_v.addWidget(self.plot_splitter_h2)
        layout_upper.addWidget(self.plot_splitter_v, 1)

        right_panel_container.addWidget(upper_dashboard)

        # D. Lower Collapsible Console Panel
        self.console_widget = QGroupBox("System Console & Diagnostics Log")
        self.console_widget.setStyleSheet("""
            QGroupBox {
                border: 2px inset #808080;
                margin-top: 10px;
                font-weight: bold;
                font-size: 11px;
                background-color: #D4D0C8;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 4px;
                color: #000080;
            }
        """)
        layout_console = QVBoxLayout(self.console_widget)
        layout_console.setContentsMargins(6, 6, 6, 6)
        layout_console.setSpacing(4)
        
        console_tools = QHBoxLayout()
        console_tools.setSpacing(6)
        self.btn_clear_console = QPushButton("Clear")
        self.btn_clear_console.clicked.connect(self.clear_console)
        self.chk_auto_scroll = QCheckBox("Auto-scroll")
        self.chk_auto_scroll.setChecked(True)
        console_tools.addWidget(self.btn_clear_console)
        console_tools.addWidget(self.chk_auto_scroll)
        console_tools.addStretch()
        layout_console.addLayout(console_tools)
        
        self.txt_console = QPlainTextEdit()
        self.txt_console.setReadOnly(True)
        self.txt_console.setFont(QFont("Courier New", 9))
        self.txt_console.setStyleSheet("background-color: #000000; border: 2px inset #808080; color: #FFFFFF;")
        layout_console.addWidget(self.txt_console)
        
        right_panel_container.addWidget(self.console_widget)
        right_panel_container.setSizes([550, 150])

        main_splitter.addWidget(right_panel_container)
        main_splitter.setCollapsible(0, False)
        main_splitter.setSizes([275, 950])
        main_splitter.setStretchFactor(0, 0)
        main_splitter.setStretchFactor(1, 1)
        layout_live.addWidget(main_splitter)
        
        # Add tab 1 to top tab widget
        self.main_tabs.addTab(live_tab, "Real-time Test Deck")
        
        # ------------------------------------------
        # TAB 2: Historical Database
        # ------------------------------------------
        db_tab = QWidget()
        layout_db = QHBoxLayout(db_tab)
        layout_db.setContentsMargins(8, 8, 8, 8)
        layout_db.setSpacing(8)
        
        self.tbl_history = QTableWidget(0, 10)
        self.tbl_history.setHorizontalHeaderLabels([
            "Run ID", "Timestamp", "Battery Type", "Propeller", "Motor Model", "ESC Model", "Motor KV", "Motor Weight", "Test Notes", "Points Count"
        ])
        self.tbl_history.setStyleSheet("background-color: white; color: black; border: 1px solid #808080;")
        
        from PySide6.QtWidgets import QHeaderView
        self.tbl_history.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl_history.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        layout_db.addWidget(self.tbl_history, 1)
        
        db_tools = QVBoxLayout()
        db_tools.setSpacing(6)
        db_tools.setAlignment(Qt.AlignTop)
        
        self.btn_db_refresh = QPushButton("Refresh List")
        self.btn_db_refresh.setStyleSheet(STYLE_BUTTON_CLASSIC)
        self.btn_db_refresh.clicked.connect(self.load_database_history)
        
        self.btn_db_export = QPushButton("Export Selected")
        self.btn_db_export.setStyleSheet(STYLE_BUTTON_CLASSIC)
        self.btn_db_export.clicked.connect(self.export_db_run)
        
        self.btn_db_datasheet = QPushButton("Export Datasheet")
        self.btn_db_datasheet.setStyleSheet(STYLE_BUTTON_CLASSIC)
        self.btn_db_datasheet.clicked.connect(self.export_datasheet_html)
        
        self.btn_db_delete = QPushButton("Delete Selected")
        self.btn_db_delete.setStyleSheet(STYLE_BUTTON_CLASSIC)
        self.btn_db_delete.clicked.connect(self.delete_db_run)
        
        db_tools.addWidget(self.btn_db_refresh)
        db_tools.addWidget(self.btn_db_export)
        db_tools.addWidget(self.btn_db_datasheet)
        db_tools.addWidget(self.btn_db_delete)
        db_tools.addStretch()
        
        layout_db.addLayout(db_tools)
        self.main_tabs.addTab(db_tab, "Historical Database")
        
        # ------------------------------------------
        # TAB 3: Inventory
        # ------------------------------------------
        meta_tab = QWidget()
        layout_meta_tab = QHBoxLayout(meta_tab)
        layout_meta_tab.setContentsMargins(8, 8, 8, 8)
        layout_meta_tab.setSpacing(10)
        
        # 1. Batteries Catalog
        col_bat = QVBoxLayout()
        lbl_col_bat = QLabel("1. Batteries List")
        lbl_col_bat.setStyleSheet("font-weight: bold; font-size: 11px; color: #000080;")
        self.lst_batteries = QListWidget()
        self.lst_batteries.setStyleSheet("background-color: white; color: black; border: 1px solid #808080;")
        self.txt_add_battery = QLineEdit()
        self.txt_add_battery.setPlaceholderText("New Battery...")
        self.txt_add_battery.setStyleSheet("font-size: 10px; background-color: white; color: black; border: 1px solid #808080;")
        btn_add_bat = QPushButton("Add")
        btn_add_bat.setStyleSheet(STYLE_BUTTON_CLASSIC)
        btn_add_bat.clicked.connect(self.add_catalog_battery)
        btn_rem_bat = QPushButton("Remove Selected")
        btn_rem_bat.setStyleSheet(STYLE_BUTTON_CLASSIC)
        btn_rem_bat.clicked.connect(self.remove_catalog_battery)
        
        add_layout_bat = QHBoxLayout()
        add_layout_bat.addWidget(self.txt_add_battery, 1)
        add_layout_bat.addWidget(btn_add_bat)
        
        col_bat.addWidget(lbl_col_bat)
        col_bat.addWidget(self.lst_batteries)
        col_bat.addLayout(add_layout_bat)
        col_bat.addWidget(btn_rem_bat)
        layout_meta_tab.addLayout(col_bat)
        
        # 2. Propellers Catalog
        col_prop = QVBoxLayout()
        lbl_col_prop = QLabel("2. Propellers List")
        lbl_col_prop.setStyleSheet("font-weight: bold; font-size: 11px; color: #000080;")
        self.lst_props = QListWidget()
        self.lst_props.setStyleSheet("background-color: white; color: black; border: 1px solid #808080;")
        self.txt_add_prop = QLineEdit()
        self.txt_add_prop.setPlaceholderText("New Propeller...")
        self.txt_add_prop.setStyleSheet("font-size: 10px; background-color: white; color: black; border: 1px solid #808080;")
        btn_add_prop = QPushButton("Add")
        btn_add_prop.setStyleSheet(STYLE_BUTTON_CLASSIC)
        btn_add_prop.clicked.connect(self.add_catalog_prop)
        btn_rem_prop = QPushButton("Remove Selected")
        btn_rem_prop.setStyleSheet(STYLE_BUTTON_CLASSIC)
        btn_rem_prop.clicked.connect(self.remove_catalog_prop)
        
        add_layout_prop = QHBoxLayout()
        add_layout_prop.addWidget(self.txt_add_prop, 1)
        add_layout_prop.addWidget(btn_add_prop)
        
        col_prop.addWidget(lbl_col_prop)
        col_prop.addWidget(self.lst_props)
        col_prop.addLayout(add_layout_prop)
        col_prop.addWidget(btn_rem_prop)
        layout_meta_tab.addLayout(col_prop)
        
        # 3. Motors Catalog
        col_mot = QVBoxLayout()
        lbl_col_mot = QLabel("3. Motors List")
        lbl_col_mot.setStyleSheet("font-weight: bold; font-size: 11px; color: #000080;")
        self.lst_motors = QListWidget()
        self.lst_motors.setStyleSheet("background-color: white; color: black; border: 1px solid #808080;")
        self.txt_add_motor = QLineEdit()
        self.txt_add_motor.setPlaceholderText("New Motor Model...")
        self.txt_add_motor.setStyleSheet("font-size: 10px; background-color: white; color: black; border: 1px solid #808080;")
        btn_add_mot = QPushButton("Add")
        btn_add_mot.setStyleSheet(STYLE_BUTTON_CLASSIC)
        btn_add_mot.clicked.connect(self.add_catalog_motor)
        btn_rem_mot = QPushButton("Remove Selected")
        btn_rem_mot.setStyleSheet(STYLE_BUTTON_CLASSIC)
        btn_rem_mot.clicked.connect(self.remove_catalog_motor)
        
        add_layout_mot = QHBoxLayout()
        add_layout_mot.addWidget(self.txt_add_motor, 1)
        add_layout_mot.addWidget(btn_add_mot)
        
        col_mot.addWidget(lbl_col_mot)
        col_mot.addWidget(self.lst_motors)
        col_mot.addLayout(add_layout_mot)
        col_mot.addWidget(btn_rem_mot)
        layout_meta_tab.addLayout(col_mot)
        
        # 4. ESCs Catalog
        col_esc = QVBoxLayout()
        lbl_col_esc = QLabel("4. ESCs List")
        lbl_col_esc.setStyleSheet("font-weight: bold; font-size: 11px; color: #000080;")
        self.lst_escs = QListWidget()
        self.lst_escs.setStyleSheet("background-color: white; color: black; border: 1px solid #808080;")
        self.txt_add_esc = QLineEdit()
        self.txt_add_esc.setPlaceholderText("New ESC Model...")
        self.txt_add_esc.setStyleSheet("font-size: 10px; background-color: white; color: black; border: 1px solid #808080;")
        btn_add_esc = QPushButton("Add")
        btn_add_esc.setStyleSheet(STYLE_BUTTON_CLASSIC)
        btn_add_esc.clicked.connect(self.add_catalog_esc)
        btn_rem_esc = QPushButton("Remove Selected")
        btn_rem_esc.setStyleSheet(STYLE_BUTTON_CLASSIC)
        btn_rem_esc.clicked.connect(self.remove_catalog_esc)
        
        add_layout_esc = QHBoxLayout()
        add_layout_esc.addWidget(self.txt_add_esc, 1)
        add_layout_esc.addWidget(btn_add_esc)
        
        col_esc.addWidget(lbl_col_esc)
        col_esc.addWidget(self.lst_escs)
        col_esc.addLayout(add_layout_esc)
        col_esc.addWidget(btn_rem_esc)
        layout_meta_tab.addLayout(col_esc)
        
        self.main_tabs.addTab(meta_tab, "Inventory")
        
        # ------------------------------------------
        # TAB 4: Calculation Theory
        # ------------------------------------------
        theory_tab = QWidget()
        layout_theory = QVBoxLayout(theory_tab)
        layout_theory.setContentsMargins(8, 8, 8, 8)
        layout_theory.setSpacing(4)
        self.txt_theory = QTextBrowser()
        self.txt_theory.setReadOnly(True)
        self.txt_theory.setStyleSheet("background-color: #FFFFFF; border: 2px inset #808080; color: #000000;")
        
        # Load LaTeX formulas into QTextBrowser document resources
        from latex_renderer import get_rendered_formulas
        from PySide6.QtCore import QUrl
        doc = self.txt_theory.document()
        doc.setBaseUrl(QUrl("app:/"))
        fmt, formulas = get_rendered_formulas()
        for name, data_bytes in formulas.items():
            doc.addResource(2, QUrl(f"app:/{name}.{fmt}"), data_bytes)
        
        theory_html = r'''
        <html>
        <head>
        <style>
            body {
                font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
                font-size: 11px;
                color: #000000;
                line-height: 1.4;
                background-color: #FFFFFF;
                margin: 12px;
            }
            .section-header {
                font-size: 13px;
                font-weight: bold;
                color: #000080;
                border-bottom: 2px solid #808080;
                padding-bottom: 3px;
                margin-top: 15px;
                margin-bottom: 10px;
            }
            .sub-header {
                font-size: 11px;
                font-weight: bold;
                color: #0000FF;
                margin-top: 8px;
                margin-bottom: 4px;
            }
            .formula-box {
                background-color: #F8F9FA;
                border: 1px solid #C0C0C0;
                padding: 10px;
                margin: 6px 0;
                text-align: center;
            }
            .latex-box {
                background-color: #F8F9FA;
                border: 1px dashed #A0A0A0;
                padding: 4px 6px;
                margin: 4px 0 8px 0;
                font-family: 'Courier New', monospace;
                color: #A11;
                font-size: 10px;
            }
            .variables {
                font-style: italic;
                color: #404040;
                margin-bottom: 12px;
                font-size: 10px;
            }
        </style>
        </head>
        <body>
        
        <h2 style="color: #000080; margin-top:0; border-bottom: 2px double #808080; padding-bottom: 4px;">UAV Propulsion & Sizing Theory Reference Manual</h2>
        <p>This reference documents the mathematical foundations governing UAV power distribution, propeller aerodynamics, flight dynamics, and system sizing.</p>

        <!-- PART I -->
        <div class="section-header">PART I: TELEMETRY & INSTRUMENTATION CALIBRATION</div>
        
        <div class="sub-header">1.1 Electrical Power Draw</div>
        <p>Calculates the instantaneous electrical power supplied to the electronic speed controller (ESC) and motor.</p>
        <div class="formula-box">
            <img src="eqn_power.svg" alt="Power Formula" />
        </div>
        <div class="latex-box">LaTeX: P_e = V \times I</div>
        <div class="variables">Where: V = Input potential (Volts), I = Loop current draw (Amperes), P<sub>e</sub> = Electrical Power (Watts)</div>

        <div class="sub-header">1.2 HX711 Load Cell Calibration</div>
        <p>Converts the analog-to-digital converter (ADC) raw output from the strain-gauge load cell to absolute mass units.</p>
        <div class="formula-box">
            <img src="eqn_thrust.svg" alt="Thrust Formula" />
        </div>
        <div class="latex-box">LaTeX: T_g = \frac{\text{ADC}_{\text{raw}} - \text{ADC}_{\text{tare}}}{\text{Calibration Factor}}</div>
        <div class="variables">Where: ADC<sub>raw</sub> = Current reading, ADC<sub>tare</sub> = Zero-load offset, Calibration Factor = Slope coefficient</div>

        <div class="sub-header">1.3 Propulsion Efficiency Index</div>
        <p>Measures the conversion of electrical energy into static thrust force, denoting system economy.</p>
        <div class="formula-box">
            <img src="eqn_efficiency.svg" alt="Efficiency Formula" />
        </div>
        <div class="latex-box">LaTeX: \eta = \frac{T_g}{P_e}</div>
        <div class="variables">Where: T<sub>g</sub> = Thrust force (grams), P<sub>e</sub> = Electrical Power draw (Watts), &eta; = Specific thrust</div>

        <div class="sub-header">1.4 Throttle Signal Mapping</div>
        <p>Translates the controller duty cycle ratio into microsecond-duration command pulses sent to the ESC.</p>
        <div class="formula-box">
            <img src="eqn_throttle.svg" alt="Throttle Formula" />
        </div>
        <div class="latex-box">LaTeX: t_{\text{us}} = t_{\text{min}} + D \times (t_{\text{max}} - t_{\text{min}})</div>
        <div class="variables">Where: D = Duty cycle [0.0 - 1.0], t<sub>min</sub> = ESC lower endpoint (1000&mu;s), t<sub>max</sub> = ESC upper endpoint (2000&mu;s)</div>

        <!-- PART II -->
        <div class="section-header">PART II: AERODYNAMICS & PROPELLER PERFORMANCE</div>
        
        <div class="sub-header">2.1 Disk Loading (DL) & Power Loading (PL)</div>
        <p>Defines the pressure across the propeller disc area and thrust yielded per unit aerodynamic power.</p>
        <div class="formula-box">
            <img src="eqn_disk_loading.svg" alt="Disk Loading" />
            <span style="display:inline-block; width: 40px;"></span>
            <img src="eqn_power_loading.svg" alt="Power Loading" />
        </div>
        <div class="latex-box">LaTeX: DL = \frac{T_g}{A_{\text{disk}}} = \frac{4 \, T_g}{\pi \, d_{\text{prop}}^2} \quad,\quad PL = \frac{T_g}{P_{\text{aero}}}</div>
        <div class="variables">Where: d<sub>prop</sub> = Propeller diameter (m), A<sub>disk</sub> = Actuator area (m&sup2;), PL = Power Loading (g/W)</div>

        <div class="sub-header">2.2 Propeller Tip Speed & Mach Noise Limit</div>
        <p>Calculates the speed of the propeller tips relative to the surrounding air. Tip speed must remain below Mach 0.65 to avoid high-noise drag stall.</p>
        <div class="formula-box">
            <img src="eqn_tip_speed.svg" alt="Tip Speed" />
        </div>
        <div class="latex-box">LaTeX: v_{\text{tip}} = \frac{\pi \times d_{\text{prop}} \times \text{RPM}}{60}</div>
        <div class="variables">Where: d<sub>prop</sub> = Diameter (m), RPM = Revolutions per minute, v<sub>tip</sub> = Tip speed (Limit: &lt; 220 m/s at sea level)</div>

        <div class="sub-header">2.3 Thrust & Power Coefficients (Ct, Cp)</div>
        <p>Dimensionless factors representing the aerodynamic lift and drag efficiency of a specific propeller geometry.</p>
        <div class="formula-box">
            <img src="eqn_ct.svg" alt="Ct Formula" /><br><br>
            <img src="eqn_cp.svg" alt="Cp Formula" />
        </div>
        <div class="latex-box">LaTeX: C_T = \frac{T_N}{\rho \cdot n^2 \cdot d_{\text{prop}}^4} \quad,\quad C_P = \frac{P_W}{\rho \cdot n^3 \cdot d_{\text{prop}}^5}</div>
        <div class="variables">Where: T<sub>N</sub> = Thrust force (Newtons), P<sub>W</sub> = Power (Watts), &rho; = Density of air (1.225 kg/m&sup3;), n = Revolutions per second</div>

        <div class="sub-header">2.4 Aerodynamic Slip & Pitch Speed</div>
        <p>Pitch speed is the theoretical speed of the propeller column. Slip represents structural losses between pitch and actual speed.</p>
        <div class="formula-box">
            <img src="eqn_pitch_speed.svg" alt="Pitch Speed" />
        </div>
        <div class="latex-box">LaTeX: v_{\text{pitch}} = (p_{\text{inch}} \times 0.0254) \times \frac{\text{RPM}}{60}</div>
        <div class="variables">Where: p<sub>inch</sub> = Propeller pitch (inches), 0.0254 = Inches to meters conversion factor</div>

        <!-- PART III -->
        <div class="section-header">PART III: SYSTEM SIZING & POWER SYSTEMS</div>
        
        <div class="sub-header">3.1 Takeoff Mass & Thrust-to-Weight Ratio (TWR)</div>
        <p>Determines system maneuverability and vertical acceleration capability under maximum load.</p>
        <div class="formula-box">
            <img src="eqn_twr.svg" alt="TWR Formula" />
        </div>
        <div class="latex-box">LaTeX: \text{TWR} = \frac{N \times T_{\text{motor\_max}}}{m_{\text{total}}}</div>
        <div class="variables">Where: N = Motor count, T<sub>motor_max</sub> = Max thrust (grams), m<sub>total</sub> = All-up mass (grams) (Ideal TWR &ge; 2.0)</div>

        <div class="sub-header">3.2 Motor KV & S-Voltage Selection</div>
        <p>Sizing electrical voltage cell count (S) against the motor rotation constant to hit the desired RPM range.</p>
        <div class="formula-box">
            <img src="eqn_rpm_noload.svg" alt="RPM no load" />
        </div>
        <div class="latex-box">LaTeX: \text{RPM}_{\text{no\_load}} = KV \times V_{\text{nominal}} = KV \times (N_S \times 3.7)</div>
        <div class="variables">Where: KV = Rotational speed constant (RPM/Volt), N<sub>S</sub> = Series cell count (S)</div>

        <div class="sub-header">3.3 Battery Capacity & Flight Time Sizing</div>
        <p>Estimates maximum flight endurance under steady hover conditions, utilizing a safety discharge floor.</p>
        <div class="formula-box">
            <img src="eqn_flight_time.svg" alt="Flight Time" />
        </div>
        <div class="latex-box">LaTeX: t_{\text{flight}} = \frac{C_{\text{ah}} \times D_{\text{safety}}}{I_{\text{hover}}} \times 60</div>
        <div class="variables">Where: C<sub>ah</sub> = Capacity (Ah), D<sub>safety</sub> = Usable threshold (typically 0.8), I<sub>hover</sub> = Combined vehicle hover current (A)</div>

        <div class="sub-header">3.4 ESC Selection & Cabling AWG Sizing</div>
        <p>Defines safe current headroom for speed controllers and wire gauges to limit thermal losses.</p>
        <div class="formula-box">
            <img src="eqn_esc_limit.svg" alt="ESC limit" />
        </div>
        <div class="latex-box">LaTeX: I_{\text{esc\_limit}} \ge 1.25 \times I_{\text{motor\_max}}</div>
        <div class="variables">Where: I<sub>esc_limit</sub> = Rated ESC amp capacity, I<sub>motor_max</sub> = Peak current draw at 100% throttle</div>

        <!-- PART IV -->
        <div class="section-header">PART IV: FLIGHT DYNAMICS & CONTROL SIZING</div>
        
        <div class="sub-header">4.1 Roll/Pitch/Yaw Torque Requirements</div>
        <p>Establishes rotational acceleration capabilities about the roll, pitch, and yaw frame axes.</p>
        <div class="formula-box">
            <img src="eqn_torque.svg" alt="Torque Formula" />
        </div>
        <div class="latex-box">LaTeX: \tau_{\text{roll/pitch}} = \Delta T \times L_{\text{arm}} \times \cos(\phi)</div>
        <div class="variables">Where: &Delta;T = Differential thrust (N), L<sub>arm</sub> = Distance from hub center (m), &phi; = Arm layout angle</div>

        <div class="sub-header">4.2 Moment of Inertia (MOI) Approximation</div>
        <p>Estimates frame resistance to rotation, critical for tuning stability and gain loops.</p>
        <div class="formula-box">
            <img src="eqn_moi.svg" alt="MOI Formula" />
        </div>
        <div class="latex-box">LaTeX: I_{xx} \approx 2 \times m_{\text{motor}} \times (L_{\text{arm}} \cdot \sin(\theta_a))^2</div>
        <div class="variables">Where: m<sub>motor</sub> = Mass of single motor (kg), L<sub>arm</sub> = Distance (m), &theta;<sub>a</sub> = Corner arm angle</div>

        <div class="sub-header">4.3 Drag Force & Bank Angle Sizing</div>
        <p>Defines translational drag limitations and steady-state tilt angle required to balance turning force.</p>
        <div class="formula-box">
            <img src="eqn_drag.svg" alt="Drag Formula" /><br><br>
            <img src="eqn_bank_angle.svg" alt="Bank Angle Formula" />
        </div>
        <div class="latex-box">LaTeX: F_d = \frac{1}{2} C_D \, \rho \, A \, v^2 \quad,\quad \theta_{\text{bank}} = \arctan\left(\frac{v^2}{g \cdot R}\right)</div>
        <div class="variables">Where: C<sub>D</sub> = Drag coefficient, A = Projected surface area (m&sup2;), v = Speed (m/s), R = Turning radius (m), g = Gravity (9.81 m/s&sup2;)</div>

        <div class="sub-header">4.4 Reynolds Number & Propeller Stall Sizing</div>
        <p>Measures the ratio of inertial to viscous forces, determining blade boundary layer stall behavior.</p>
        <div class="formula-box">
            <img src="eqn_reynolds.svg" alt="Reynolds Number" />
        </div>
        <div class="latex-box">LaTeX: Re = \frac{\rho \times v_{\text{tip}} \times c}{\mu}</div>
        <div class="variables">Where: c = Mean blade chord width (m), &mu; = Dynamic viscosity of air (1.81 &times; 10<sup>-5</sup> Pa&middot;s)</div>

        </body>
        </html>
'''
        self.txt_theory.setHtml(theory_html.replace('.svg', f'.{fmt}'))
        layout_theory.addWidget(self.txt_theory)
        
        self.main_tabs.addTab(theory_tab, "Calculation Theory")
        
        # Setup Status Bar
        self.lbl_status_bar = QLabel("Offline | Mode: Wi-Fi WebSocket | Buffer: 200 points | Packets: 0 | Frequency: 0.0 Hertz")
        self.statusBar().addWidget(self.lbl_status_bar)

    # --- MENU ACTIONS ---
    def create_menu_actions(self):
        menubar = self.menuBar()
        
        # File menu
        menu_file = menubar.addMenu("File")
        
        act_export = QAction("Export Run CSV...", self)
        act_export.triggered.connect(self.export_data_csv)
        menu_file.addAction(act_export)
        
        act_clear_data = QAction("Reset Logging Buffer", self)
        act_clear_data.triggered.connect(self.clear_charts)
        menu_file.addAction(act_clear_data)
        
        menu_file.addSeparator()
        
        act_settings = QAction("Configure Settings...", self)
        act_settings.triggered.connect(self.open_settings_dialog)
        menu_file.addAction(act_settings)
        
        act_preferences = QAction("Preferences...", self)
        act_preferences.triggered.connect(self.show_preferences_dialog)
        menu_file.addAction(act_preferences)
        
        menu_file.addSeparator()
        
        act_exit = QAction("Exit", self)
        act_exit.triggered.connect(self.close)
        menu_file.addAction(act_exit)
        
        # View Menu
        menu_view = menubar.addMenu("View")
        
        self.act_view_sidebar = QAction("Show Left Sidebar", self, checkable=True)
        self.act_view_sidebar.setChecked(True)
        self.act_view_sidebar.triggered.connect(self.toggle_sidebar_visibility)
        menu_view.addAction(self.act_view_sidebar)
        
        self.act_view_console = QAction("Show Debug Console", self, checkable=True)
        self.act_view_console.setChecked(True)
        self.act_view_console.triggered.connect(self.toggle_console_visibility)
        menu_view.addAction(self.act_view_console)
        
        menu_view.addSeparator()
        
        self.act_view_grid = QAction("Show Gridlines", self, checkable=True)
        self.act_view_grid.setChecked(True)
        self.act_view_grid.triggered.connect(self.toggle_gridlines)
        menu_view.addAction(self.act_view_grid)
        
        self.act_view_legend = QAction("Show Plot Legend", self, checkable=True)
        self.act_view_legend.setChecked(True)
        self.act_view_legend.triggered.connect(self.toggle_legends)
        menu_view.addAction(self.act_view_legend)
        
        self.act_view_toolbar = QAction("Show Plot Controls Toolbar", self, checkable=True)
        self.act_view_toolbar.setChecked(True)
        self.act_view_toolbar.triggered.connect(self.toggle_plot_toolbar)
        menu_view.addAction(self.act_view_toolbar)
        
        menu_view.addSeparator()
        
        act_view_autofit = QAction("Auto-Fit All Plots", self)
        act_view_autofit.triggered.connect(self.auto_fit_all_plots)
        menu_view.addAction(act_view_autofit)
        
        # Tools Menu
        menu_tools = menubar.addMenu("Tools")
        
        act_tare = QAction("Zero/Tare Scale", self)
        act_tare.triggered.connect(self.send_tare)
        menu_tools.addAction(act_tare)
        
        act_cal = QAction("Calibrate Scale...", self)
        act_cal.triggered.connect(self.send_calibrate)
        menu_tools.addAction(act_cal)
        
        menu_tools.addSeparator()
        
        act_reboot = QAction("Reboot Rig (ESP32)", self)
        act_reboot.triggered.connect(self.send_reboot_command)
        menu_tools.addAction(act_reboot)
        
        # Help Menu
        menu_help = menubar.addMenu("Help")
        act_about = QAction("About Team Aviators...", self)
        act_about.triggered.connect(self.show_about_dialog)
        menu_help.addAction(act_about)

    # --- LABVIEW UI DIGITAL Readouts ---
    def create_digital_indicator(self, title, unit=""):
        card = QWidget()
        card.setStyleSheet("background-color: #D4D0C8; border: none;")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(2)
        
        lbl_title = QLabel(title)
        lbl_title.setStyleSheet("font-size: 9px; font-weight: bold; color: black; background: transparent;")
        
        indicator = QFrame()
        indicator.setObjectName("DigitalBox")
        indicator.setStyleSheet("""
            QFrame#DigitalBox {
                background-color: #0d0d0d;
                border: 2px inset #808080;
                border-radius: 4px;
            }
        """)
        layout_ind = QHBoxLayout(indicator)
        layout_ind.setContentsMargins(6, 2, 6, 2)
        layout_ind.setSpacing(4)
        
        lbl_val = QLabel("0.0")
        lbl_val.setStyleSheet("font-size: 22px; font-weight: bold; font-family: 'Consolas', 'Courier New', monospace; color: #39FF14; background: transparent;")
        lbl_val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        
        lbl_unit = QLabel(unit)
        lbl_unit.setStyleSheet("font-size: 11px; font-weight: bold; font-family: 'Segoe UI', sans-serif; color: #1E821E; background: transparent; padding-top: 6px;")
        lbl_unit.setFixedWidth(30)
        lbl_unit.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        
        layout_ind.addWidget(lbl_val, 1)
        layout_ind.addWidget(lbl_unit)
        
        layout.addWidget(lbl_title)
        layout.addWidget(indicator)
        return card, lbl_val

    def create_labview_chart_plot(self, title, y_label, y_units):
        plot = ClickablePlotWidget(title=title)
        plot.showGrid(x=True, y=True, alpha=0.3)
        plot.enableAutoRange(axis='x', enable=True)
        plot.enableAutoRange(axis='y', enable=True)
        
        # Style text and line pens
        plot.getAxis('left').setTextPen("black")
        plot.getAxis('bottom').setTextPen("black")
        
        # Disable SI prefix scaling to keep raw units (g, W, V, A, g/W)
        plot.getAxis('left').enableAutoSIPrefix(False)
        
        # Bold black axis labels on grey background
        label_style = {'color': '#000000', 'font-size': '9pt', 'font-weight': 'bold'}
        plot.setLabel('left', y_label, units=y_units, **label_style)
        plot.setLabel('bottom', 'Time', units='samples', **label_style)
        
        # Add a Y=0 baseline reference line
        zero_line = pg.InfiniteLine(pos=0, angle=0, pen=pg.mkPen(color='#666666', width=1, style=Qt.DashLine))
        plot.addItem(zero_line)
        
        # Enable top and right axis lines to form a clean bounding box frame
        plot.getPlotItem().showAxis('right', True)
        plot.getPlotItem().showAxis('top', True)
        plot.getPlotItem().getAxis('left').setPen(pg.mkPen("black", width=2))
        plot.getPlotItem().getAxis('bottom').setPen(pg.mkPen("black", width=2))
        plot.getPlotItem().getAxis('right').setPen(pg.mkPen("black", width=2))
        plot.getPlotItem().getAxis('top').setPen(pg.mkPen("black", width=2))
        
        # Hide values on top and right borders (keeping just the border lines)
        plot.getPlotItem().getAxis('right').setStyle(showValues=False)
        plot.getPlotItem().getAxis('top').setStyle(showValues=False)
        
        # Set outer widget background to LabVIEW light grey, and inner ViewBox background to black
        plot.setBackground("#D4D0C8")
        plot.getPlotItem().getViewBox().setBackgroundColor("#000000")
        
        plot.setTitle(title, color="black", size="9pt")
        plot.setStyleSheet("border: 2px inset #808080; padding: 4px;")
        return plot

    # --- CONSOLE WRITER ---
    def log_console(self, text, severity="info"):
        import html
        timestamp = time.strftime("[%H:%M:%S]")
        if severity == "cmd":
            color = "#00E5FF" # Cyan
            prefix = "-> "
        elif severity == "status":
            color = "#00FF00" # Green
            prefix = "<- "
        elif severity == "error":
            color = "#FF0000" # Red
            prefix = "[ERROR] "
        else:
            color = "#FFFFFF" # White
            prefix = ""
            
        # Escape HTML characters so QPlainTextEdit doesn't treat symbols like "<-" as tags
        prefix_escaped = html.escape(prefix)
        text_escaped = html.escape(text)
        
        formatted = f'<font color="{color}">{timestamp} {prefix_escaped}{text_escaped}</font>'
        self.txt_console.appendHtml(formatted)
        
        if self.chk_auto_scroll.isChecked():
            self.txt_console.ensureCursorVisible()

    def clear_console(self):
        self.txt_console.clear()

    def copy_console_logs(self):
        QApplication.clipboard().setText(self.txt_console.toPlainText())
        self.log_console("Logs copied.")

    # --- VIEW CONTROL SLOTS ---
    @Slot()
    def update_plot_visibilities(self):
        show_t = self.chk_show_thrust.isChecked()
        show_p = self.chk_show_power.isChecked()
        show_e = self.chk_show_elec.isChecked()
        show_ef = self.chk_show_eff.isChecked()
        
        self.plot_thrust.setVisible(show_t)
        self.plot_power.setVisible(show_p)
        self.plot_elec.setVisible(show_e)
        self.plot_eff.setVisible(show_ef)
        
        self.plot_splitter_h1.setVisible(show_t or show_p)
        self.plot_splitter_h2.setVisible(show_e or show_ef)

    @Slot(int)
    def toggle_axis_mode(self, index):
        self.x_axis_mode = "rolling" if index == 0 else "whole"
        self.log_console(f"X-Axis mode set to: {self.x_axis_mode}")

    @Slot(int)
    def toggle_x_source(self, index):
        self.x_source = "time" if index == 0 else "throttle"
        self.log_console(f"X-Axis source set to: {self.x_source.upper()}")
        
        # Update axis labels on all plots dynamically
        label_style = {'color': '#000000', 'font-size': '9pt', 'font-weight': 'bold'}
        if self.x_source == "time":
            x_label = "Time"
            x_units = "samples"
        else:
            x_label = "Throttle"
            x_units = "percentage"
            
        self.plot_thrust.setLabel('bottom', x_label, units=x_units, **label_style)
        self.plot_power.setLabel('bottom', x_label, units=x_units, **label_style)
        self.plot_elec.setLabel('bottom', x_label, units=x_units, **label_style)
        self.plot_eff.setLabel('bottom', x_label, units=x_units, **label_style)
        
        self.update_plots()

    def update_plots(self):
        if len(self.time_x) == 0:
            return
            
        # 1. Sweep Filtering (Crop out idle/pre-test points only if an active sweep is currently running)
        if self.sweep_active:
            # Extract indices recorded only during the active sweep sequence
            indices = [idx for idx, val in enumerate(self.arr_is_sweeping) if val]
        else:
            # Real-time live manual tracking (always shows current actual values)
            indices = list(range(len(self.time_x)))
            
        if not indices:
            return
            
        raw_x_time = [self.time_x[idx] for idx in indices]
        raw_throttle = [self.arr_throttle[idx] for idx in indices]
        raw_t = [self.arr_thrust[idx] for idx in indices]
        raw_p = [self.arr_power[idx] for idx in indices]
        raw_v = [self.arr_voltage[idx] for idx in indices]
        raw_i = [self.arr_current[idx] for idx in indices]
        raw_e = [self.arr_efficiency[idx] for idx in indices]
            
        # 2. X-Axis Source Selection & Group Averaging (In throttle mode, get a clean single-valued curve)
        if self.x_source == "throttle":
            from collections import defaultdict
            grouped_t = defaultdict(list)
            grouped_p = defaultdict(list)
            grouped_v = defaultdict(list)
            grouped_i = defaultdict(list)
            grouped_e = defaultdict(list)
            
            for idx in range(len(raw_throttle)):
                tx = raw_throttle[idx]
                grouped_t[tx].append(raw_t[idx])
                grouped_p[tx].append(raw_p[idx])
                grouped_v[tx].append(raw_v[idx])
                grouped_i[tx].append(raw_i[idx])
                grouped_e[tx].append(raw_e[idx])
                
            sorted_x = sorted(grouped_t.keys())
            plot_x = sorted_x
            plot_t = [sum(grouped_t[x]) / len(grouped_t[x]) for x in sorted_x]
            plot_p = [sum(grouped_p[x]) / len(grouped_p[x]) for x in sorted_x]
            plot_v = [sum(grouped_v[x]) / len(grouped_v[x]) for x in sorted_x]
            plot_i = [sum(grouped_i[x]) / len(grouped_i[x]) for x in sorted_x]
            plot_e = [sum(grouped_e[x]) / len(grouped_e[x]) for x in sorted_x]
        else:
            # Time-based plotting
            plot_x = raw_x_time
            plot_t = raw_t
            plot_p = raw_p
            plot_v = raw_v
            plot_i = raw_i
            plot_e = raw_e
            
            # Apply rolling buffer if rolling mode is enabled
            if self.x_axis_mode == "rolling" and len(plot_x) > self.max_points:
                plot_x = plot_x[-self.max_points:]
                plot_t = plot_t[-self.max_points:]
                plot_p = plot_p[-self.max_points:]
                plot_v = plot_v[-self.max_points:]
                plot_i = plot_i[-self.max_points:]
                plot_e = plot_e[-self.max_points:]

        # 3. Optional Signal Processing: Moving Average Smoothing (5-point SMA)
        if self.chk_smooth.isChecked():
            def smooth_data(data, window=5):
                if len(data) < window:
                    return data
                arr = np.array(data, dtype=float)
                res = np.convolve(arr, np.ones(window)/window, mode='valid')
                pad_len = len(data) - len(res)
                if pad_len > 0:
                    res = np.concatenate(([res[0]] * pad_len, res))
                return res
                
            plot_t = smooth_data(plot_t)
            plot_p = smooth_data(plot_p)
            plot_v = smooth_data(plot_v)
            plot_i = smooth_data(plot_i)
            plot_e = smooth_data(plot_e)

        # 4. Update plot curves
        if self.chk_show_thrust.isChecked():
            self.curve_thrust.setData(plot_x, plot_t)
            if len(plot_t) > 0:
                self.plot_thrust.setTitle(f"Thrust Curve (Live: {plot_t[-1]:.2f} g)", color="black", size="9pt")
        if self.chk_show_power.isChecked():
            self.curve_power.setData(plot_x, plot_p)
            if len(plot_p) > 0:
                self.plot_power.setTitle(f"Power Draw (Live: {plot_p[-1]:.2f} W)", color="black", size="9pt")
        if self.chk_show_elec.isChecked():
            self.curve_voltage.setData(plot_x, plot_v)
            self.curve_current.setData(plot_x, plot_i)
        if self.chk_show_eff.isChecked():
            self.curve_eff.setData(plot_x, plot_e)

        # 5. Maintain X-Axis and dynamic Y-axis live tracking
        if len(plot_x) > 0:
            if self.x_source == "throttle":
                x_min, x_max = 0, 100
                x_pad = 0.02
            elif self.x_axis_mode == "rolling":
                x_min = plot_x[0]
                x_max = plot_x[-1] if len(plot_x) > 1 else plot_x[0] + 1
                x_pad = 0.01
            else: # "whole"
                x_min = min(plot_x)
                x_max = max(plot_x) if max(plot_x) > x_min else x_min + 1
                x_pad = 0.02

            for plot in [self.plot_thrust, self.plot_power, self.plot_elec, self.plot_eff]:
                plot.setXRange(x_min, x_max, padding=x_pad)

        # Dynamic Y-axis auto-ranging based on visible data
        if len(plot_t) > 0 and self.chk_show_thrust.isChecked():
            min_y = float(min(plot_t))
            max_y = float(max(plot_t))
            # Include 0 line in view if data is near zero
            y_low = min(min_y, 0.0) if min_y >= -15.0 else min_y
            y_high = max(max_y, 0.0) if max_y <= 15.0 else max_y
            span = max(10.0, y_high - y_low)
            pad = span * 0.1
            self.plot_thrust.setYRange(y_low - pad, y_high + pad, padding=0)

        if len(plot_p) > 0 and self.chk_show_power.isChecked():
            min_y = float(min(plot_p))
            max_y = float(max(plot_p))
            y_low = min(min_y, 0.0)
            y_high = max(max_y, 5.0)
            span = max(5.0, y_high - y_low)
            pad = span * 0.1
            self.plot_power.setYRange(y_low - pad, y_high + pad, padding=0)

        if (len(plot_v) > 0 or len(plot_i) > 0) and self.chk_show_elec.isChecked():
            vals = []
            if len(plot_v) > 0: vals.extend(plot_v)
            if len(plot_i) > 0: vals.extend(plot_i)
            min_y = float(min(vals))
            max_y = float(max(vals))
            span = max(2.0, max_y - min_y)
            pad = span * 0.1
            self.plot_elec.setYRange(min(0.0, min_y) - pad, max_y + pad, padding=0)

        if len(plot_e) > 0 and self.chk_show_eff.isChecked():
            min_y = float(min(plot_e))
            max_y = float(max(plot_e))
            span = max(2.0, max_y - min_y)
            pad = span * 0.1
            self.plot_eff.setYRange(min(0.0, min_y) - pad, max_y + pad, padding=0)

    @Slot(int)
    def change_buffer_size(self, value):
        self.max_points = value
        self.lbl_buffer_val.setText(str(value))

    @Slot()
    def clear_charts(self):
        self.time_x.clear()
        self.arr_throttle.clear()
        self.arr_thrust.clear()
        self.arr_voltage.clear()
        self.arr_current.clear()
        self.arr_power.clear()
        self.arr_efficiency.clear()
        self.arr_is_sweeping.clear()
        self.ptr = 0
        
        self.curve_thrust.setData([], [])
        self.curve_power.setData([], [])
        self.curve_voltage.setData([], [])
        self.curve_current.setData([], [])
        self.curve_eff.setData([], [])
        self.log_console("Graphs cleared.")

    @Slot(bool)
    def toggle_sidebar_visibility(self, visible):
        self.sidebar_widget_wrapper.setVisible(visible)
        self.act_view_sidebar.setChecked(visible)
 
    @Slot(bool)
    def toggle_console_visibility(self, visible):
        self.console_widget.setVisible(visible)
        self.act_view_console.setChecked(visible)
        
    @Slot(bool)
    def toggle_gridlines(self, show):
        for plot in [self.plot_thrust, self.plot_power, self.plot_elec, self.plot_eff]:
            plot.showGrid(x=show, y=show, alpha=0.3 if show else 0.0)

    @Slot(bool)
    def toggle_legends(self, show):
        if hasattr(self, 'plot_elec_legend') and self.plot_elec_legend:
            self.plot_elec_legend.setVisible(show)

    @Slot(bool)
    def toggle_plot_toolbar(self, show):
        if hasattr(self, 'toolbar_plots_widget') and self.toolbar_plots_widget:
            self.toolbar_plots_widget.setVisible(show)

    @Slot()
    def auto_fit_all_plots(self):
        for plot in [self.plot_thrust, self.plot_power, self.plot_elec, self.plot_eff]:
            plot.getPlotItem().enableAutoRange(axis='x', enable=True)
            plot.getPlotItem().enableAutoRange(axis='y', enable=True)
            plot.getPlotItem().autoRange()
        self.update_plots()
        self.log_console("All charts auto-fitted to data.")

    # --- HARDWARE LED STATUS INACTIVITY ---
    @Slot()
    def check_led_liveness(self):
        now = time.time()
        if now - self.last_packet_time > 1.5:
            self.led_server.setStyleSheet(STYLE_LED_ERROR)
            self.led_hx711.setStyleSheet(STYLE_LED_OFF)
            self.led_ina226.setStyleSheet(STYLE_LED_OFF)
            if self.worker is None:
                self.led_wifi.setStyleSheet(STYLE_LED_OFF)
            else:
                self.led_wifi.setStyleSheet(STYLE_LED_WARN)

    # --- REAL-TIME STATUS BAR STATS ---
    @Slot()
    def update_status_bar(self):
        now = time.time()
        dt = now - self.last_hz_time
        if dt > 0.5:
            rate = self.hz_counter / dt
            self.hz_counter = 0
            self.last_hz_time = now
        else:
            rate = 0.0
            
        mode = self.config.get("mode", "Wi-Fi WebSocket")
        status_text = "Connected" if self.worker else "Offline"
        
        uptime_str = "0:00"
        if self.worker and self.connected_time_start:
            el = int(now - self.connected_time_start)
            m = el // 60
            s = el % 60
            uptime_str = f"{m}:{s:02d}"
            
        log_txt = f" | Logs: {len(self.logged_data)} points" if self.is_logging else ""
        
        self.lbl_status_bar.setText(
            f"Status: {status_text} | Link: {mode} | Buffer: {self.max_points} points"
            f" | Packets: {self.packet_count} | Uptime: {uptime_str} | Rate: {rate:.1f} Hertz{log_txt}"
        )
        
        # Check action toggles
        self.act_view_sidebar.setChecked(self.sidebar_widget_wrapper.isVisible())
        self.act_view_console.setChecked(self.console_widget.isVisible())

    # --- CONNECTION HANDLING ---
    def toggle_connection(self):
        if self.worker is None or not self.worker.isRunning():
            self.clear_charts()
            self.packet_count = 0
            self.hz_counter = 0
            
            mode = self.config.get("mode", "Wi-Fi WebSocket")
            
            if mode == "Wi-Fi WebSocket":
                ip = self.config.get("ip", "192.168.4.1")
                port = self.config.get("port", 81)
                self.log_console(f"Opening WebSocket connection: {ip}:{port}...")
                self.worker = WebSocketWorker(ip, port)
            else:
                port = self.config.get("com_port", "")
                baud = self.config.get("baud", 115200)
                if not port:
                    QMessageBox.warning(self, "Connection Error", "Please configure serial COM Port under Configure Settings!")
                    return
                self.log_console(f"Opening Serial connection: {port} at {baud} baud...")
                self.worker = SerialWorker(port, baud)
                
            self.worker.data_received.connect(self.handle_telemetry_data)
            self.worker.status_received.connect(self.handle_status_update)
            self.worker.error_received.connect(self.handle_connection_error)
            self.worker.op_error_received.connect(self.handle_op_error)
            
            self.lbl_status.setText("Connecting...")
            self.lbl_status.setStyleSheet("font-weight: bold; color: orange; font-size: 11px;")
            self.btn_connect.setEnabled(False)
            self.led_wifi.setStyleSheet(STYLE_LED_WARN)
            
            self.worker.start()
        else:
            self.close_websocket_connection()

    def close_websocket_connection(self):
        self.heartbeat_timer.stop()
        if self.worker:
            self.worker.stop()
            self.worker.wait(500)
            self.worker = None
            
        self.btn_connect.setText("Connect Rig")
        self.btn_connect.setEnabled(True)
        self.btn_connect.setStyleSheet(STYLE_BUTTON_CONNECT)
        self.lbl_status.setText("Offline (Unconnected)")
        self.lbl_status.setStyleSheet("font-weight: bold; color: red; font-size: 11px;")
        
        self.led_wifi.setStyleSheet(STYLE_LED_OFF)
        self.led_server.setStyleSheet(STYLE_LED_OFF)
        self.led_hx711.setStyleSheet(STYLE_LED_OFF)
        self.led_ina226.setStyleSheet(STYLE_LED_OFF)
        self.log_console("Link connection closed.")
        
        if self.is_logging:
            self.toggle_logging()
            
        self.btn_tare.setEnabled(False)
        self.btn_calibrate.setEnabled(False)
        self.chk_manual_lock.setChecked(False)
        self.chk_manual_lock.setEnabled(False)
        self.slider_throttle.setEnabled(False)
        for btn in self.preset_buttons:
            btn.setEnabled(False)
        self.btn_sweep_start.setEnabled(False)
        self.btn_log.setEnabled(False)
        self.btn_kill.setEnabled(False)
        
        self.progress_sweep.setValue(0)
        self.sweep_active = False
        self.connected_time_start = None

    # --- TELEMETRY RX HANDLING ---
    @Slot(dict)
    def handle_telemetry_data(self, data):
        self.last_packet_time = time.time()
        self.packet_count += 1
        self.hz_counter += 1
        
        if not self.connected_time_start:
            self.connected_time_start = time.time()
            
        if self.lbl_status.text() == "Connecting...":
            self.confirm_established_connection()
            
        self.led_wifi.setStyleSheet(STYLE_LED_ON)
        self.led_server.setStyleSheet(STYLE_LED_ON)
        
        thr = data["throttle"]
        raw_v = float(data["voltage"])
        raw_i = float(data["current"])
        raw_t = float(data["thrust"])
        
        self.last_raw_voltage = raw_v
        self.last_raw_current = raw_i
        self.last_raw_thrust = raw_t

        if self.config.get("reverse_thrust", False):
            raw_t = -raw_t

        # Apply configurable sensor offsets and scale calibration
        v_scale = float(self.config.get("voltage_scale", 1.0))
        v_offset = float(self.config.get("voltage_offset", 0.0))
        i_scale = float(self.config.get("current_scale", 1.0))
        i_offset = float(self.config.get("current_offset", 0.0))
        t_scale = float(self.config.get("thrust_scale", 1.0))
        t_offset = float(self.config.get("thrust_offset", 0.0))

        v = max(0.0, (raw_v * v_scale) + v_offset)
        i = max(0.0, (raw_i * i_scale) + i_offset)
        p = v * i
        t_cal = (raw_t * t_scale) + t_offset
        t = t_cal # Use actual calibrated thrust without clamping to 0
        e = (t / p) if (p > 0.1 and t > 0.0) else 0.0

        if not self.btn_tare.isEnabled():
            self.btn_tare.setEnabled(True)
        if not self.btn_calibrate.isEnabled():
            self.btn_calibrate.setEnabled(True)

        # Parse Active indicators
        if abs(t) > 0.1 or self.ptr > 0:
            self.led_hx711.setStyleSheet(STYLE_LED_ON)
        if v > 1.0:
            self.led_ina226.setStyleSheet(STYLE_LED_ON)

        # Alert if power limit exceeded
        max_p = self.config.get("max_power", 600.0)
        if p > max_p:
            self.log_console(f"POWER EXCEEDED: ({p:.1f}W) exceeds setting ({max_p:.1f}W)!", "error")
            self.card_power.setStyleSheet("border: 2px solid red; background-color: #300000;")
        else:
            self.card_power.setStyleSheet("border: none; background-color: transparent;")

        # Update labels
        self.lbl_val_throttle.setText(f"{int(thr)}")
        self.lbl_val_voltage.setText(f"{v:.4f}")
        self.lbl_val_current.setText(f"{i:.4f}")
        self.lbl_val_power.setText(f"{p:.2f}")
        self.lbl_val_thrust.setText(f"{t:.2f}")
        self.lbl_val_eff.setText(f"{e:.2f}")

        # Data accumulation
        self.time_x.append(self.ptr)
        self.arr_throttle.append(float(thr - 1000) / 10.0)
        self.arr_thrust.append(t)
        self.arr_voltage.append(v)
        self.arr_current.append(i)
        self.arr_power.append(p)
        self.arr_efficiency.append(e)
        self.arr_is_sweeping.append(self.sweep_active)
        self.ptr += 1
        
        # Capping memory buffers when not actively logging a run to prevent memory bloat/lag crashes
        if not self.is_logging and len(self.time_x) > 2000:
            self.time_x.pop(0)
            self.arr_throttle.pop(0)
            self.arr_thrust.pop(0)
            self.arr_voltage.pop(0)
            self.arr_current.pop(0)
            self.arr_power.pop(0)
            self.arr_efficiency.pop(0)
            self.arr_is_sweeping.pop(0)

        # Handle progress bars
        if self.sweep_active:
            span = self.sweep_end_throttle - self.sweep_start_throttle
            if span != 0:
                percent = int(abs(thr - self.sweep_start_throttle) / abs(span) * 100)
                self.progress_sweep.setValue(min(max(percent, 0), 100))

        # Handle Logging
        if self.is_logging:
            elapsed = round(time.time() - self.log_start_time, 2)
            self.logged_data.append([elapsed, thr, v, i, p, t, e])
            self.lbl_log_rows.setText(f"Log Count: {len(self.logged_data)} points")



    def confirm_established_connection(self):
        self.btn_connect.setEnabled(True)
        self.btn_connect.setText("Disconnect")
        self.btn_connect.setStyleSheet(STYLE_BUTTON_DISCONNECT)
        self.lbl_status.setText("Connected (Online)")
        self.lbl_status.setStyleSheet("font-weight: bold; color: green; font-size: 11px;")
        self.led_wifi.setStyleSheet(STYLE_LED_ON)
        
        # Start keeps
        self.heartbeat_timer.start()
        
        # Sync variables dynamically
        self.send_watchdog_rate()
        self.send_frequency_rate()
        
        self.btn_tare.setEnabled(True)
        self.btn_calibrate.setEnabled(True)
        self.chk_manual_lock.setEnabled(True)
        self.btn_sweep_start.setEnabled(True)
        self.btn_log.setEnabled(True)
        self.btn_kill.setEnabled(True)

    @Slot(dict)
    def handle_status_update(self, status_data):
        status = status_data.get("status", "")
        msg = status_data.get("msg", "")
        
        self.log_console(f"ESP32 status: {status} - {msg}", "status")
        
        if self.lbl_status.text() == "Connecting...":
            self.confirm_established_connection()
            
        self.lbl_status.setText(f"{status}: {msg}")
        
        # Parse Sweep State
        if status == "IDLE":
            self.progress_sweep.setValue(100 if self.sweep_active else 0)
            self.sweep_active = False
            self.btn_sweep_start.setEnabled(True)
            self.btn_sweep_start.setText("Start Test Sweep")
            self.btn_sweep_start.setStyleSheet(STYLE_BUTTON_SWEEP_START)
            self.chk_manual_lock.setEnabled(True)
            self.input_sweep_start.setEnabled(True)
            self.input_sweep_end.setEnabled(True)
            self.input_sweep_step.setEnabled(True)
            self.input_sweep_dur.setEnabled(True)
            
            if self.config.get("auto_logging", False) and self.is_logging:
                self.log_console("Sweep idle detected. Auto-stopping log...")
                self.toggle_logging()
                
        elif status == "SWEEPING":
            self.sweep_active = True
            self.btn_sweep_start.setEnabled(False)
            self.btn_sweep_start.setText("Sweeping Active")
            self.btn_sweep_start.setStyleSheet(STYLE_BUTTON_SWEEP_ACTIVE)
            self.chk_manual_lock.setChecked(False)
            self.chk_manual_lock.setEnabled(False)
            self.input_sweep_start.setEnabled(False)
            self.input_sweep_end.setEnabled(False)
            self.input_sweep_step.setEnabled(False)
            self.input_sweep_dur.setEnabled(False)
            
            if self.config.get("auto_logging", False) and not self.is_logging:
                self.log_console("Sweep active detected. Auto-starting log...")
                self.toggle_logging()
                
        elif status == "KILLED":
            self.sweep_active = False
            self.progress_sweep.setValue(0)
            self.chk_manual_lock.setChecked(False)
            self.chk_manual_lock.setEnabled(True)
            self.btn_sweep_start.setEnabled(True)
            self.btn_sweep_start.setText("Start Test Sweep")
            self.btn_sweep_start.setStyleSheet(STYLE_BUTTON_SWEEP_START)
            self.input_sweep_start.setEnabled(True)
            self.input_sweep_end.setEnabled(True)
            self.input_sweep_step.setEnabled(True)
            self.log_console("Safety Intercept: Rig Emergency Kill Command executed by ESP32!", "error")
            
            if self.config.get("auto_logging", False) and self.is_logging:
                self.log_console("Safety kill intercepted. Auto-stopping log...")
                self.toggle_logging()
        elif status in ["TARED", "CALIBRATED", "SCALE_SET", "CAL_INFO"]:
            self.btn_tare.setText("Zero/Tare Scale")
            self.btn_tare.setEnabled(True)
            self.btn_calibrate.setText("Calibrate Scale")
            self.btn_calibrate.setEnabled(True)

    @Slot(str)
    def handle_op_error(self, msg):
        self.log_console(f"ESP32 ERROR: {msg}", "error")
        self.btn_tare.setText("Zero/Tare Scale")
        self.btn_tare.setEnabled(True)
        self.btn_calibrate.setText("Calibrate Scale")
        self.btn_calibrate.setEnabled(True)
        self.btn_sweep_start.setText("Start Test Sweep")
        self.btn_sweep_start.setEnabled(True)
        self.btn_sweep_start.setStyleSheet(STYLE_BUTTON_SWEEP_START)
        QMessageBox.warning(self, "Rig Warning", f"ESP32 reported an error:\n{msg}")

    @Slot(str)
    def handle_connection_error(self, err_msg):
        self.log_console(f"DISCONNECT / SOCK ERROR: {err_msg}", "error")
        self.close_websocket_connection()
        self.lbl_status.setText(f"Error: {err_msg}")
        self.lbl_status.setStyleSheet("font-weight: bold; color: red; font-size: 11px;")

    # --- SETTINGS FORM DIALOG MODAL ---
    @Slot()
    def open_settings_dialog(self):
        dial = SettingsDialog(self, self.config)
        if dial.exec() == QDialog.Accepted:
            new_settings = dial.get_settings()
            wd_changed = (new_settings["watchdog"] != self.config.get("watchdog"))
            freq_changed = (new_settings["interval"] != self.config.get("interval"))
            
            self.config.update(new_settings)
            self.save_configuration()
            self.log_console("Settings updated locally.")
            
            if hasattr(self, 'chk_invert_thrust'):
                self.chk_invert_thrust.blockSignals(True)
                self.chk_invert_thrust.setChecked(self.config.get("reverse_thrust", False))
                self.chk_invert_thrust.blockSignals(False)
            
            # Sync settings if connection is alive
            if self.worker:
                if wd_changed:
                    self.send_watchdog_rate()
                if freq_changed:
                    self.send_frequency_rate()
                    
    # --- SYSTEM PREFERENCES DIALOG MODAL ---
    @Slot()
    def show_preferences_dialog(self):
        dialog = PreferencesDialog(self, self.config)
        if dialog.exec() == QDialog.Accepted:
            new_theme = dialog.cmb_theme.currentText()
            wd_changed = (dialog.sb_watchdog.value() != self.config.get("watchdog"))
            freq_changed = (dialog.sb_interval.value() != self.config.get("interval"))
            
            self.config["theme"] = new_theme
            self.config["watchdog"] = dialog.sb_watchdog.value()
            self.config["interval"] = dialog.sb_interval.value()
            self.config["max_power"] = dialog.sb_max_power.value()
            self.config["auto_logging"] = dialog.chk_auto_logging.isChecked()
            self.config["voltage_offset"] = dialog.sb_v_offset.value()
            self.config["voltage_scale"] = dialog.sb_v_scale.value()
            self.config["current_offset"] = dialog.sb_i_offset.value()
            self.config["current_scale"] = dialog.sb_i_scale.value()
            self.config["thrust_offset"] = dialog.sb_t_offset.value()
            self.config["thrust_scale"] = dialog.sb_t_scale.value()
            self.config["reverse_thrust"] = dialog.chk_reverse_thrust.isChecked()
            
            self.save_configuration()
            self.log_console("Preferences updated locally.")
            
            if hasattr(self, 'chk_invert_thrust'):
                self.chk_invert_thrust.blockSignals(True)
                self.chk_invert_thrust.setChecked(self.config["reverse_thrust"])
                self.chk_invert_thrust.blockSignals(False)
            
            # Sync settings if connection is alive
            if self.worker:
                if wd_changed:
                    self.send_watchdog_rate()
                if freq_changed:
                    self.send_frequency_rate()
                    
            # Apply the plot theme immediately
            self.apply_plot_theme()

    def apply_plot_theme(self):
        theme = self.config.get("theme", "Classic Light")
        
        # Always use a black inner background for the ViewBox chart area
        bg_color = "#000000"
        
        # Color definitions
        if theme == "Classic Light":
            pen_thrust = pg.mkPen('#FF1744', width=2.5)
            pen_power = pg.mkPen('#EF6C00', width=2)
            pen_voltage = pg.mkPen('#1565C0', width=2)
            pen_current = pg.mkPen('#2E7D32', width=2)
            pen_eff = pg.mkPen('#6A1B9A', width=2)
            text_pen_color = "black"
            label_color = "black"
        else:
            pen_thrust = pg.mkPen('#FF1744', width=2)
            pen_power = pg.mkPen('#FF9100', width=2)
            pen_voltage = pg.mkPen('#00E5FF', width=2)
            pen_current = pg.mkPen('#00E676', width=2)
            pen_eff = pg.mkPen('#D500F9', width=2)
            text_pen_color = "white"
            label_color = "white"

        label_style = {'color': label_color, 'font-size': '9pt', 'font-weight': 'bold'}
        grid_pen = pg.mkPen(color=(255, 255, 255, 60), width=1) # Thin white grid/axis lines

        for p_widget in [self.plot_thrust, self.plot_power, self.plot_elec, self.plot_eff]:
            p_widget.getPlotItem().getViewBox().setBackgroundColor(bg_color)
            
            # Setup axis lines and ticks to be thin semi-transparent white (making the gridlines thin white!)
            p_widget.getAxis('left').setPen(grid_pen)
            p_widget.getAxis('bottom').setPen(grid_pen)
            p_widget.getAxis('right').setPen(grid_pen)
            p_widget.getAxis('top').setPen(grid_pen)
            
            # Setup tick labels text color
            p_widget.getAxis('left').setTextPen(text_pen_color)
            p_widget.getAxis('bottom').setTextPen(text_pen_color)
            
            # Set grid transparency
            p_widget.getAxis('left').setGrid(60)
            p_widget.getAxis('bottom').setGrid(60)

        # Update axis labels and colors dynamically
        self.plot_thrust.setLabel('left', 'Thrust', units='g', **label_style)
        self.plot_power.setLabel('left', 'Power', units='W', **label_style)
        self.plot_elec.setLabel('left', 'Voltage / Current', units='V / A', **label_style)
        self.plot_eff.setLabel('left', 'Propulsion Efficiency', units='g/W', **label_style)
        
        x_label = "Time" if self.x_source == "time" else "Throttle"
        x_units = "samples" if self.x_source == "time" else "percentage"
        for p in [self.plot_thrust, self.plot_power, self.plot_elec, self.plot_eff]:
            p.setLabel('bottom', x_label, units=x_units, **label_style)

        # Update curve pens
        self.curve_thrust.setPen(pen_thrust)
        self.curve_power.setPen(pen_power)
        self.curve_voltage.setPen(pen_voltage)
        self.curve_current.setPen(pen_current)
        self.curve_eff.setPen(pen_eff)

    def send_watchdog_rate(self):
        ms = self.config.get("watchdog", 4000)
        self.log_console(f"Sending Watchdog change to ESP32: {ms} ms...")
        self.send_direct_command(f"W,{ms}")

    def send_frequency_rate(self):
        ms = self.config.get("interval", 100)
        self.log_console(f"Sending Telemetry Rate change to ESP32: {ms} ms...")
        self.send_direct_command(f"F,{ms}")

    def send_reboot_command(self):
        self.log_console("Rebooting ESP32 board...", "error")
        self.send_direct_command("X")

    # --- COMMAND WRAPPER SENDS ---
    def send_direct_command(self, cmd):
        if self.worker:
            self.log_console(f"Send command: {cmd}", "cmd")
            self.worker.send_command(cmd)

    def send_heartbeat(self):
        if self.worker:
            self.worker.send_command("H")

    def send_tare(self):
        if self.worker:
            self.btn_tare.setText("Taring...")
            self.btn_tare.setEnabled(False)
            self.send_direct_command("TARE")
        self.config["thrust_offset"] = 0.0
        self.save_configuration()
        self.log_console("Scale Zero/Tare requested. Local thrust offset reset to 0.00g.")

    def send_calibrate(self):
        weight_str = self.input_weight.text().strip()
        try:
            target_weight = float(weight_str)
            if target_weight <= 0:
                raise ValueError()
        except ValueError:
            QMessageBox.warning(self, "Calibrate", "Please enter a valid positive weight value in grams (e.g. 500)!")
            return

        reply = QMessageBox.question(
            self, "Confirm Scale Calibration",
            f"Calibrating Load Cell with Reference Weight: {target_weight:.2f} g\n\n"
            f"IMPORTANT PREREQUISITES:\n"
            f"1. Did you already ZERO/TARE the stand with 0g empty?\n"
            f"2. Is the {target_weight:.2f}g calibration weight physically placed on the load cell right now?\n\n"
            f"Click 'Yes' to proceed with calibration, or 'No' to cancel.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes
        )
        if reply != QMessageBox.Yes:
            return

        if self.worker:
            self.btn_calibrate.setText("Calibrating...")
            self.btn_calibrate.setEnabled(False)
            # ESP32 command takes float or integer (e.g. CAL,500 or CAL,500.0)
            self.send_direct_command(f"CAL,{target_weight}")
            
        self.config["thrust_offset"] = 0.0
        self.config["thrust_scale"] = 1.0
        self.save_configuration()
        self.log_console(f"Calibrate Scale dispatched with reference weight: {target_weight:.2f}g")

    def apply_thrust_scale_from_sidebar(self):
        try:
            factor = float(self.input_thrust_scale.text().strip())
            if factor == 0:
                raise ValueError()
        except ValueError:
            QMessageBox.warning(self, "Invalid Factor", "Please enter a valid non-zero thrust multiplier (e.g. 1.0000)!")
            return
        self.config["thrust_scale"] = factor
        self.save_configuration()
        self.log_console(f"Thrust multiplier updated to: {factor:.4f}")
        QMessageBox.information(self, "Thrust Multiplier Applied", f"Thrust multiplier set to {factor:.4f} and saved.")

    def send_esp_scale_from_sidebar(self):
        try:
            factor = float(self.input_esp_scale.text().strip())
            if abs(factor) < 0.0001:
                raise ValueError()
        except ValueError:
            QMessageBox.warning(self, "Invalid Scale Factor", "Please enter a non-zero scale factor (e.g. -7050.0)!")
            return
        if self.worker:
            self.send_direct_command(f"SET_SCALE,{factor}")
            self.log_console(f"Dispatched direct SET_SCALE to ESP32: {factor:.2f}")
            QMessageBox.information(self, "Factor Sent", f"Direct calibration factor {factor:.2f} sent to ESP32.")
        else:
            QMessageBox.warning(self, "Offline", "Rig is not connected. Please connect rig first!")

    def calibrate_voltage_from_sidebar(self):
        try:
            target_v = float(self.input_meter_v.text().strip())
        except ValueError:
            QMessageBox.warning(self, "Voltage Calibration", "Please enter a valid multimeter voltage (e.g. 12.3500)!")
            return
            
        raw_v = getattr(self, 'last_raw_voltage', 13.35)
        scale = float(self.config.get("voltage_scale", 1.0))
        offset = round(target_v - (raw_v * scale), 4)
        
        self.config["voltage_offset"] = offset
        self.save_configuration()
        self.log_console(f"Voltage Calibrated: Raw={raw_v:.4f}V -> Multimeter={target_v:.4f}V (Offset set to {offset:+.4f}V)")
        QMessageBox.information(
            self, "Voltage Calibrated", 
            f"Voltage calibrated successfully!\n\n"
            f"Multimeter Input: {target_v:.4f} V\n"
            f"Raw INA226 Reading: {raw_v:.4f} V\n"
            f"Calculated Offset: {offset:+.4f} V\n\n"
            f"Live BUS VOLTAGE display is now updated."
        )

    def apply_esp_current_from_sidebar(self):
        try:
            esp_i = float(self.input_esp_current.text().strip())
        except ValueError:
            QMessageBox.warning(self, "Current Offset", "Please enter a valid ESP current in Amps (e.g. 0.1585)!")
            return
        offset = round(-abs(esp_i), 4)
        self.config["current_offset"] = offset
        self.save_configuration()
        self.log_console(f"ESP Quiescent Current Offset Applied: -{abs(esp_i):.4f} A")
        QMessageBox.information(
            self, "ESP Current Offset Applied",
            f"ESP32 quiescent current offset set to {offset:+.4f} A.\n\n"
            f"The displayed current will subtract {abs(esp_i):.4f} A from raw readings,\n"
            f"so only motor and ESC draw are shown."
        )

    def tare_current_from_sidebar(self):
        raw_i = getattr(self, 'last_raw_current', 0.51)
        scale = float(self.config.get("current_scale", 1.0))
        offset = round(-raw_i * scale, 4)
        
        self.config["current_offset"] = offset
        self.save_configuration()
        if hasattr(self, 'input_esp_current'):
            self.input_esp_current.setText(f"{abs(offset):.4f}")
        self.log_console(f"All Idle Current Tared: Raw={raw_i:.4f}A -> Net Displayed=0.0000A (Offset set to {offset:+.4f}A)")
        QMessageBox.information(
            self, "Current Tared", 
            f"All idle circuit current tared successfully!\n\n"
            f"Idle Raw Current: {raw_i:.4f} A\n"
            f"Calculated Offset: {offset:+.4f} A\n\n"
            f"Net CURRENT DRAW display is now 0.0000 A."
        )

    def open_two_point_voltage_dialog(self):
        dial = TwoPointVoltageDialog(self, self.config)
        if dial.exec() == QDialog.Accepted:
            self.config["voltage_scale"] = dial.calculated_scale
            self.config["voltage_offset"] = dial.calculated_offset
            self.save_configuration()
            self.log_console(
                f"2-Point Voltage Calibration Applied: Scale={dial.calculated_scale:.4f}, Offset={dial.calculated_offset:+.4f}V "
                f"(Formula: V = {dial.calculated_scale:.4f} * V_raw + {dial.calculated_offset:+.4f})"
            )
            QMessageBox.information(
                self, "2-Point Calibration Successful",
                f"2-Point Linear Voltage Calibration Applied!\n\n"
                f"Derived Formula:\n"
                f"V_cal = ({dial.calculated_scale:.4f} * V_raw) + ({dial.calculated_offset:+.4f} V)\n\n"
                f"Both lower voltages (e.g. 12.09V) and higher voltages (e.g. 12.35V) will now display with exact multimeter precision."
            )

    def toggle_invert_thrust(self, state):
        inverted = (state == Qt.Checked.value)
        self.config["reverse_thrust"] = inverted
        self.save_configuration()
        self.log_console(f"Load cell thrust sign {'inverted (negative raw values inverted to positive)' if inverted else 'normal'}.")

    def toggle_manual_lock(self, state):
        enabled = (state == Qt.Checked.value)
        self.slider_throttle.setEnabled(enabled)
        for btn in self.preset_buttons:
            btn.setEnabled(enabled)
        if not enabled and self.worker:
            self.slider_throttle.setValue(1000)
            self.send_direct_command("T1000")

    def slider_moved(self, value):
        if self.worker and self.chk_manual_lock.isChecked():
            max_pct = self.config.get("max_throttle_pct", 100)
            max_us = 1000 + int(max_pct * 10)
            
            if value > max_us:
                value = max_us
                self.slider_throttle.setValue(max_us)
                self.log_console(f"Throttle limited to {max_pct}% ceiling.", "error")
                
            self.send_direct_command(f"T{value}")

    def set_throttle_value(self, val):
        max_pct = self.config.get("max_throttle_pct", 100)
        max_us = 1000 + int(max_pct * 10)
        if val > max_us:
            val = max_us
            self.log_console(f"Throttle preset limited to {max_pct}% ceiling.", "error")
            
        self.slider_throttle.setValue(val)
        if self.worker and self.chk_manual_lock.isChecked():
            self.send_direct_command(f"T{val}")

    def start_sweep_test(self):
        if self.worker:
            try:
                start_pct = float(self.input_sweep_start.text().strip())
                end_pct = float(self.input_sweep_end.text().strip())
                step_pct = float(self.input_sweep_step.text().strip())
                dur_s = float(self.input_sweep_dur.text().strip())
                
                max_pct = self.config.get("max_throttle_pct", 100)
                if end_pct > max_pct:
                    end_pct = max_pct
                    self.input_sweep_end.setText(str(int(max_pct)))
                    self.log_console(f"Sweep end truncated to {max_pct}% ceiling.", "error")
                
                if not (0 <= start_pct <= 100 and 0 <= end_pct <= 100 and 0 < step_pct <= 100 and dur_s >= 0.1):
                    raise ValueError
                
                start_us = int(1000 + start_pct * 10)
                end_us = int(1000 + end_pct * 10)
                step_us = int(step_pct * 10)
                dur_ms = int(dur_s * 1000)
                
                self.sweep_start_throttle = start_us
                self.sweep_end_throttle = end_us
                self.progress_sweep.setValue(0)
                
                self.btn_sweep_start.setText("Sweep Starting...")
                self.btn_sweep_start.setEnabled(False)
                self.btn_sweep_start.setStyleSheet(STYLE_BUTTON_SWEEP_ACTIVE)
                
                cmd = f"S,{start_us},{end_us},{step_us},{dur_ms}"
                self.send_direct_command(cmd)
            except ValueError:
                QMessageBox.warning(self, "Sweep Parameters", "Please check sweep parameter entries!\nStart & End: 0-100%\nStep: >0%\nDuration: >=0.1s")

    def trigger_kill(self):
        self.log_console("EMERGENCY KILL SIGN TRIGGERED!", "error")
        self.send_direct_command("X")

    # --- LOGGING MANAGEMENT ---
    def toggle_logging(self):
        if not self.is_logging:
            self.is_logging = True
            self.logged_data.clear()
            self.log_start_time = time.time()
            self.btn_log.setText("Stop Logging Run")
            self.btn_log.setStyleSheet(STYLE_BUTTON_DISCONNECT)
            self.btn_export.setEnabled(False)
            self.log_console("Log started.")
        else:
            self.is_logging = False
            self.btn_log.setText("Start Logging Run")
            self.btn_log.setStyleSheet(STYLE_BUTTON_CLASSIC)
            self.btn_export.setEnabled(True)
            self.log_console(f"Log stopped. Count: {len(self.logged_data)}")
            
            # Save run to SQLite database
            if len(self.logged_data) > 0:
                run_id = self.db.create_run(
                    self.cmb_battery.currentText(), 
                    self.cmb_propeller.currentText(),
                    self.cmb_motor.currentText(),
                    self.cmb_esc.currentText(),
                    self.input_motor_kv.text(),
                    self.input_motor_weight.text(),
                    self.input_notes.text()
                )
                self.db.add_telemetry(run_id, self.logged_data)
                self.log_console(f"Saved Run #{run_id} to SQL database history.")
                self.input_notes.clear()
                self.load_database_history()

    def export_data_csv(self):
        if not self.logged_data:
            return
        
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Export Flight Characterization Data", 
            "BLDC_Propulsion_Run.csv", "CSV Files (*.csv)"
        )
        
        if file_path:
            try:
                with open(file_path, mode='w', newline='') as file:
                    writer = csv.writer(file)
                    writer.writerow([
                        "Timestamp(s)", "Throttle(us)", "Voltage(V)", 
                        "Current(A)", "Power(W)", "Thrust(g)", "Efficiency(g/W)"
                    ])
                    writer.writerows(self.logged_data)
                QMessageBox.information(self, "Success", f"CSV file saved successfully to:\n{file_path}")
            except Exception as e:
                QMessageBox.critical(self, "File Save Error", f"Failed to export CSV file:\n{str(e)}")

    def load_database_history(self):
        self.tbl_history.setRowCount(0)
        rows = self.db.get_all_runs()
        self.tbl_history.setRowCount(len(rows))
        for row_idx, row in enumerate(rows):
            for col_idx, val in enumerate(row):
                item = QTableWidgetItem(str(val))
                item.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled) # Read-only
                item.setTextAlignment(Qt.AlignCenter)
                self.tbl_history.setItem(row_idx, col_idx, item)

    def export_db_run(self):
        selected_ranges = self.tbl_history.selectedRanges()
        if not selected_ranges:
            QMessageBox.warning(self, "Selection Required", "Please select a test run from the history list.")
            return
            
        row = selected_ranges[0].topRow()
        run_id_item = self.tbl_history.item(row, 0)
        if not run_id_item:
            return
            
        run_id = int(run_id_item.text())
        timestamp_item = self.tbl_history.item(row, 1)
        battery_item = self.tbl_history.item(row, 2)
        propeller_item = self.tbl_history.item(row, 3)
        motor_item = self.tbl_history.item(row, 4)
        esc_item = self.tbl_history.item(row, 5)
        kv_item = self.tbl_history.item(row, 6)
        weight_item = self.tbl_history.item(row, 7)
        
        # Build clean filename
        meta_str = f"Run_{run_id}_{battery_item.text()}_{propeller_item.text()}_{motor_item.text()}"
        file_name = meta_str.replace(" ", "_").replace("/", "-").replace("\\", "-").replace(":", "-") + ".csv"
        
        file_path, _ = QFileDialog.getSaveFileName(
            self, f"Export Run #{run_id} Database Telemetry", 
            file_name, "CSV Files (*.csv)"
        )
        
        if file_path:
            try:
                telemetry = self.db.get_run_telemetry(run_id)
                with open(file_path, mode='w', newline='') as file:
                    writer = csv.writer(file)
                    writer.writerow([
                        "Timestamp(s)", "Throttle(us)", "Voltage(V)", 
                        "Current(A)", "Power(W)", "Thrust(g)", "Efficiency(g/W)"
                    ])
                    writer.writerows(telemetry)
                QMessageBox.information(self, "Success", f"CSV file exported successfully to:\n{file_path}")
            except Exception as e:
                QMessageBox.critical(self, "File Save Error", f"Failed to export CSV file:\n{str(e)}")

    def load_catalog_lists(self):
        # Clear ListWidgets
        self.lst_batteries.clear()
        self.lst_props.clear()
        self.lst_motors.clear()
        self.lst_escs.clear()
        
        # Load from DB Catalog
        batteries = self.db.get_catalog_items("battery_catalog")
        props = self.db.get_catalog_items("propeller_catalog")
        motors = self.db.get_catalog_items("motor_catalog")
        escs = self.db.get_catalog_items("esc_catalog")
        
        # Populate ListWidgets
        self.lst_batteries.addItems(batteries)
        self.lst_props.addItems(props)
        self.lst_motors.addItems(motors)
        self.lst_escs.addItems(escs)
        
        # Sync Sidebar Comboboxes while preserving selected text
        for cmb, items in [
            (self.cmb_battery, batteries),
            (self.cmb_propeller, props),
            (self.cmb_motor, motors),
            (self.cmb_esc, escs)
        ]:
            curr = cmb.currentText()
            cmb.clear()
            cmb.addItems(items)
            cmb.setCurrentText(curr)

    def add_catalog_battery(self):
        txt = self.txt_add_battery.text().strip()
        if txt and self.db.add_catalog_item("battery_catalog", txt):
            self.txt_add_battery.clear()
            self.load_catalog_lists()
            
    def add_catalog_prop(self):
        txt = self.txt_add_prop.text().strip()
        if txt and self.db.add_catalog_item("propeller_catalog", txt):
            self.txt_add_prop.clear()
            self.load_catalog_lists()
            
    def add_catalog_motor(self):
        txt = self.txt_add_motor.text().strip()
        if txt and self.db.add_catalog_item("motor_catalog", txt):
            self.txt_add_motor.clear()
            self.load_catalog_lists()
            
    def add_catalog_esc(self):
        txt = self.txt_add_esc.text().strip()
        if txt and self.db.add_catalog_item("esc_catalog", txt):
            self.txt_add_esc.clear()
            self.load_catalog_lists()

    def remove_catalog_battery(self):
        item = self.lst_batteries.currentItem()
        if item:
            self.db.remove_catalog_item("battery_catalog", item.text())
            self.load_catalog_lists()

    def remove_catalog_prop(self):
        item = self.lst_props.currentItem()
        if item:
            self.db.remove_catalog_item("propeller_catalog", item.text())
            self.load_catalog_lists()

    def remove_catalog_motor(self):
        item = self.lst_motors.currentItem()
        if item:
            self.db.remove_catalog_item("motor_catalog", item.text())
            self.load_catalog_lists()

    def remove_catalog_esc(self):
        item = self.lst_escs.currentItem()
        if item:
            self.db.remove_catalog_item("esc_catalog", item.text())
            self.load_catalog_lists()

    def delete_db_run(self):
        selected_ranges = self.tbl_history.selectedRanges()
        if not selected_ranges:
            QMessageBox.warning(self, "Selection Required", "Please select a test run from the history list.")
            return
            
        row = selected_ranges[0].topRow()
        run_id_item = self.tbl_history.item(row, 0)
        if not run_id_item:
            return
            
        run_id = int(run_id_item.text())
        
        reply = QMessageBox.question(
            self, "Confirm Delete", 
            f"Are you sure you want to permanently delete Test Run #{run_id} and all its telemetry data?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            self.db.delete_run(run_id)
            self.load_database_history()
            self.log_console(f"Permanently deleted Run #{run_id} from SQL database.")
    def export_datasheet_html(self):
        selected_run_id = None
        motor_model = ""
        motor_kv = ""
        motor_weight = ""
        esc_model = ""
        prop_model = ""
        battery_model = ""
        test_timestamp = ""
        
        # 1. Check if a specific test run is selected in the Historical Database table
        selected_ranges = self.tbl_history.selectedRanges()
        if selected_ranges:
            row = selected_ranges[0].topRow()
            id_item = self.tbl_history.item(row, 0)
            if id_item and id_item.text().strip():
                try:
                    selected_run_id = int(id_item.text().strip())
                except ValueError:
                    pass
            time_item = self.tbl_history.item(row, 1)
            if time_item: test_timestamp = time_item.text().strip()
            bat_item = self.tbl_history.item(row, 2)
            if bat_item: battery_model = bat_item.text().strip()
            prop_item = self.tbl_history.item(row, 3)
            if prop_item: prop_model = prop_item.text().strip()
            motor_item = self.tbl_history.item(row, 4)
            if motor_item: motor_model = motor_item.text().strip()
            esc_item = self.tbl_history.item(row, 5)
            if esc_item: esc_model = esc_item.text().strip()
            kv_item = self.tbl_history.item(row, 6)
            if kv_item: motor_kv = kv_item.text().strip()
            weight_item = self.tbl_history.item(row, 7)
            if weight_item: motor_weight = weight_item.text().strip()

        # 2. If no table row is selected, let the user pick a specific test run from the database
        if selected_run_id is None:
            all_runs = self.db.get_all_runs()
            if not all_runs:
                QMessageBox.warning(
                    self, "No Database Records", 
                    "No test runs with telemetry data were found in the database.\nPlease record at least one test run first!"
                )
                return
                
            run_options = [f"Run #{r[0]} | {r[4]} | Prop: {r[3]} | ESC: {r[5]} ({r[1]})" for r in all_runs]
            chosen_str, ok = QInputDialog.getItem(
                self, "Select Test Run", 
                "Choose the specific Test Run to export as a performance datasheet:", 
                run_options, 0, False
            )
            if not ok or not chosen_str:
                return
                
            chosen_idx = run_options.index(chosen_str)
            r = all_runs[chosen_idx]
            selected_run_id = r[0]
            test_timestamp = r[1]
            battery_model = r[2]
            prop_model = r[3]
            motor_model = r[4]
            esc_model = r[5]
            motor_kv = str(r[6]) if r[6] else ""
            motor_weight = str(r[7]) if r[7] else ""

        # 3. Extract telemetry points specifically for THIS selected test run
        points = self.db.get_run_datasheet_points(selected_run_id)
        if not points:
            QMessageBox.warning(
                self, "No Telemetry Data", 
                f"No steady-state telemetry data points found for Test Run #{selected_run_id}."
            )
            return

        table_rows_html = ""
        peak_thrust = 0.0
        peak_power = 0.0
        peak_current = 0.0
        max_eff = 0.0
        all_plot_points = []
        prop_label = prop_model if prop_model else "Direct Drive"
        row_span = len(points)

        for row_idx, (pct, v, c, p, t, eff) in enumerate(points):
            all_plot_points.append((pct, v, c, p, t, eff))
            if t > peak_thrust: peak_thrust = t
            if p > peak_power: peak_power = p
            if c > peak_current: peak_current = c
            if eff > max_eff and p > 10.0: max_eff = eff
            
            table_rows_html += "        <tr>\n"
            if row_idx == 0:
                table_rows_html += f'            <td rowspan="{row_span}" style="font-weight: bold; background-color: #F8F9FA;">{prop_label}</td>\n'
            table_rows_html += f"            <td>{pct}</td>\n"
            table_rows_html += f"            <td>{v:.1f}</td>\n"
            table_rows_html += f"            <td>{c:.2f}</td>\n"
            table_rows_html += f"            <td>{p:.1f}</td>\n"
            table_rows_html += f"            <td>{t:.0f}</td>\n"
            table_rows_html += f"            <td>{eff:.2f}</td>\n"
            table_rows_html += "        </tr>\n"

        tested_esc_str = esc_model if esc_model else "Standard ESC"
        tested_bat_str = battery_model if battery_model else "3S LiPo"

        # 4. Generate 4-Axis Multi-Spine Master Performance Graph
        chart_base64 = ""
        if all_plot_points:
            try:
                import matplotlib
                matplotlib.use('Agg')
                import matplotlib.pyplot as plt
                import io
                import base64
                
                throttles = []
                currents = []
                powers = []
                thrusts = []
                effs = []
                
                for pt in all_plot_points:
                    try:
                        pct_val = float(str(pt[0]).replace('%', ''))
                        throttles.append(pct_val)
                        currents.append(float(pt[2]))
                        powers.append(float(pt[3]))
                        thrusts.append(float(pt[4]))
                        effs.append(float(pt[5]))
                    except:
                        continue
                
                if throttles:
                    fig, ax_curr = plt.subplots(figsize=(8.5, 4.4), dpi=160)
                    fig.subplots_adjust(right=0.75, top=0.90, bottom=0.13)
                    
                    ax_pow = ax_curr.twinx()
                    ax_thrust = ax_curr.twinx()
                    ax_eff = ax_curr.twinx()
                    
                    # Offset extra right spines
                    ax_thrust.spines["right"].set_position(("axes", 1.12))
                    ax_eff.spines["right"].set_position(("axes", 1.25))
                    
                    c_curr = '#0000FF'    # Blue
                    c_pow = '#D60000'     # Red
                    c_thrust = '#800080'  # Purple
                    c_eff = '#008A00'     # Green
                    
                    l1, = ax_curr.plot(throttles, currents, color=c_curr, linewidth=2.2, label='Current (A)', marker='o', markersize=4)
                    l2, = ax_pow.plot(throttles, powers, color=c_pow, linewidth=2.2, label='Power (W)', marker='s', markersize=4)
                    l3, = ax_thrust.plot(throttles, thrusts, color=c_thrust, linewidth=2.2, label='Thrust (g)', marker='^', markersize=4)
                    l4, = ax_eff.plot(throttles, effs, color=c_eff, linewidth=2.2, label='Efficiency (g/W)', marker='d', markersize=4)
                    
                    ax_curr.set_xlabel('Throttle (%)', fontweight='bold', fontsize=10.5)
                    ax_curr.set_ylabel('Current (A)', color=c_curr, fontweight='bold', fontsize=10.5)
                    ax_curr.tick_params(axis='y', labelcolor=c_curr, labelsize=9)
                    ax_curr.tick_params(axis='x', labelsize=9)
                    ax_curr.spines["left"].set_color(c_curr)
                    ax_curr.set_xlim(0, 100)
                    ax_curr.grid(True, linestyle='--', alpha=0.45)
                    
                    ax_pow.set_ylabel('Power (W)', color=c_pow, fontweight='bold', fontsize=10.5)
                    ax_pow.tick_params(axis='y', labelcolor=c_pow, labelsize=9)
                    ax_pow.spines["right"].set_color(c_pow)
                    
                    ax_thrust.set_ylabel('Thrust (g)', color=c_thrust, fontweight='bold', fontsize=10.5)
                    ax_thrust.tick_params(axis='y', labelcolor=c_thrust, labelsize=9)
                    ax_thrust.spines["right"].set_color(c_thrust)
                    
                    ax_eff.set_ylabel('Efficiency (g/W)', color=c_eff, fontweight='bold', fontsize=10.5)
                    ax_eff.tick_params(axis='y', labelcolor=c_eff, labelsize=9)
                    ax_eff.spines["right"].set_color(c_eff)
                    
                    plt.title(f'Motor Performance vs Throttle (%) - {motor_model}', fontweight='bold', fontsize=12.5, pad=10)
                    lines = [l1, l2, l3, l4]
                    labels = [l.get_label() for l in lines]
                    ax_curr.legend(lines, labels, loc='upper left', framealpha=0.92, fontsize=9)
                    
                    buf = io.BytesIO()
                    plt.savefig(buf, format='png', bbox_inches='tight', dpi=160)
                    plt.close(fig)
                    buf.seek(0)
                    chart_base64 = base64.b64encode(buf.read()).decode('utf-8')
            except Exception as ex:
                self.log_console(f"Notice: Matplotlib chart render warning: {str(ex)}")

        chart_html = ""
        if chart_base64:
            chart_html = f"""
<div class="chart-box">
    <img src="data:image/png;base64,{chart_base64}" alt="Motor Performance vs Throttle Curves" />
</div>
            """

        # 5. Generate Clean Self-Contained Print-Ready HTML
        html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>Motor Performance Datasheet - {motor_model}</title>
<style>
    @page {{
        size: A4 portrait;
        margin: 12mm;
    }}
    body {{
        font-family: 'Segoe UI', Arial, Helvetica, sans-serif;
        color: #1A1A1A;
        background-color: #FFFFFF;
        margin: 0;
        padding: 10px;
        line-height: 1.35;
    }}
    .header-bar {{
        background-color: #1A2A3A;
        color: #FFFFFF;
        padding: 10px 14px;
        font-size: 15pt;
        font-weight: bold;
        border-bottom: 3px solid #0055AA;
        margin-bottom: 12px;
        display: flex;
        justify-content: space-between;
        align-items: center;
    }}
    .header-subtitle {{
        font-size: 10pt;
        font-weight: normal;
        color: #D0DCE5;
    }}
    table {{
        border-collapse: collapse;
        width: 100%;
        margin-bottom: 10px;
    }}
    th, td {{
        border: 1px solid #C0C8D0;
        padding: 5px 8px;
        text-align: center;
        font-size: 9.5pt;
    }}
    th {{
        background-color: #E6EAEF;
        font-weight: bold;
        color: #1A2A3A;
        text-transform: uppercase;
        font-size: 9pt;
        letter-spacing: 0.5px;
    }}
    .specs-table td {{
        background-color: #FAFAFA;
        padding: 5px 10px;
    }}
    .stat-card {{
        display: flex;
        gap: 10px;
        margin-top: 8px;
        margin-bottom: 10px;
    }}
    .stat-box {{
        flex: 1;
        background-color: #F4F6F9;
        border: 1px solid #C8D0D8;
        border-top: 3px solid #0055AA;
        padding: 6px 10px;
        text-align: center;
    }}
    .stat-label {{
        font-size: 8.5pt;
        color: #555555;
        text-transform: uppercase;
        margin-bottom: 2px;
    }}
    .stat-val {{
        font-size: 13pt;
        font-weight: bold;
        color: #003399;
    }}
    .chart-box {{
        text-align: center;
        margin-top: 10px;
        border: 1px solid #D0D8E0;
        padding: 8px;
        background-color: #FFFFFF;
    }}
    .chart-box img {{
        max-width: 100%;
        height: auto;
        display: block;
        margin: 0 auto;
    }}
    @media print {{
        body {{ padding: 0; }}
        .chart-box {{ border: none; padding: 0; page-break-inside: avoid; }}
        .stat-card {{ page-break-inside: avoid; }}
    }}
</style>
</head>
<body>

<div class="header-bar">
    <span>Motor: {motor_model}</span>
    <span class="header-subtitle">Test Run #{selected_run_id} | {test_timestamp}</span>
</div>

<table class="specs-table" style="margin-bottom: 10px;">
    <tr>
        <td style="text-align: left; font-weight: bold; width: 22%;">Motor Model:</td>
        <td style="text-align: left; width: 28%;">{motor_model}</td>
        <td style="text-align: left; font-weight: bold; width: 22%;">Velocity Constant:</td>
        <td style="text-align: left; width: 28%;">{motor_kv or 'N/A'} RPM/V</td>
    </tr>
    <tr>
        <td style="text-align: left; font-weight: bold;">Tested Propeller:</td>
        <td style="text-align: left;">{prop_label}</td>
        <td style="text-align: left; font-weight: bold;">Tested ESC:</td>
        <td style="text-align: left;">{tested_esc_str}</td>
    </tr>
    <tr>
        <td style="text-align: left; font-weight: bold;">Battery Source:</td>
        <td style="text-align: left;">{tested_bat_str}</td>
        <td style="text-align: left; font-weight: bold;">Motor Weight:</td>
        <td style="text-align: left;">{motor_weight or 'N/A'} g</td>
    </tr>
</table>

<table>
    <thead>
        <tr>
            <th>Propeller</th>
            <th>Throttle (%)</th>
            <th>Volts (V)</th>
            <th>Amps (A)</th>
            <th>Watts (W)</th>
            <th>Thrust (g)</th>
            <th>Efficiency (g/W)</th>
        </tr>
    </thead>
    <tbody>
{table_rows_html}
    </tbody>
</table>

<div class="stat-card">
    <div class="stat-box">
        <div class="stat-label">Peak Thrust</div>
        <div class="stat-val">{peak_thrust:.0f} g</div>
    </div>
    <div class="stat-box">
        <div class="stat-label">Peak Power</div>
        <div class="stat-val">{peak_power:.1f} W</div>
    </div>
    <div class="stat-box">
        <div class="stat-label">Peak Current</div>
        <div class="stat-val">{peak_current:.2f} A</div>
    </div>
    <div class="stat-box">
        <div class="stat-label">Best Efficiency</div>
        <div class="stat-val">{max_eff:.2f} g/W</div>
    </div>
</div>

{chart_html}

</body>
</html>
"""
        
        # 6. Clean Motor-Name Filename
        def clean_filename(name):
            if not name: return "Motor"
            import re
            cleaned = re.sub(r'[^a-zA-Z0-9\s\(\)\-\.]+', '-', str(name).strip())
            return re.sub(r'\s+', ' ', cleaned).strip()
            
        clean_motor = clean_filename(motor_model) or "Motor"
        default_base_name = f"{clean_motor} Performance Datasheet"
        
        file_path, _ = QFileDialog.getSaveFileName(
            self, f"Save Performance Datasheet for {motor_model}", 
            f"{default_base_name}.html", 
            "HTML Document (*.html)"
        )
        
        if file_path:
            try:
                if not file_path.lower().endswith(".html"):
                    file_path += ".html"
                with open(file_path, 'w', encoding='utf-8') as f:
                    f.write(html)
                    
                self.log_console(f"Exported HTML performance datasheet for Run #{selected_run_id}: {file_path}")
                
                # Prompt user to open in default browser
                reply = QMessageBox.question(
                    self, "Datasheet Exported", 
                    f"Performance Datasheet saved successfully to:\n{file_path}\n\nWould you like to open it in your web browser now (to view / print to PDF)?",
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes
                )
                if reply == QMessageBox.Yes:
                    from PySide6.QtGui import QDesktopServices
                    from PySide6.QtCore import QUrl
                    QDesktopServices.openUrl(QUrl.fromLocalFile(file_path))
            except Exception as e:
                QMessageBox.critical(self, "File Save Error", f"Failed to save datasheet:\n{str(e)}")
    # --- HELP DIALOG ---
    def show_about_dialog(self):
        QMessageBox.about(
            self, "About Team Aviators Performance Analyzer", 
            "<h3>Aviators BLDC Characterization Suite</h3>"
            "<p>Developed for high-fidelity thrust, power, and efficiency testing.</p>"
            "<p><b>Features:</b> Over-the-air calibrations, active watchdog fail-safes, real-time plotting, and dual serial/wireless connection fallback.</p>"
            "<p><i>Team Aviators 2024. All Rights Reserved.</i></p>"
        )

    # --- SHORTCUT KEYS ---
    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Space:
            self.trigger_kill()
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event):
        self.close_websocket_connection()
        event.accept()


# ==========================================
# 6. PROGRAM ENTRYPOINT
# ==========================================

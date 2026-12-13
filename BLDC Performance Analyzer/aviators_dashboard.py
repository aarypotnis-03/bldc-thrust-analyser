import sys
import time
import csv
import serial
import serial.tools.list_ports
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QPushButton, QComboBox, QLabel, QGroupBox, 
                             QGridLayout, QFileDialog, QMessageBox, QCheckBox)
from PyQt5.QtCore import QThread, pyqtSignal, Qt
import pyqtgraph as pg

# ==========================================
# 1. SERIAL WORKER THREAD (6-Variable Payload)
# ==========================================
class SerialWorker(QThread):
    data_received = pyqtSignal(float, float, float, float, float, float)
    error_signal = pyqtSignal(str)

    def __init__(self, port, baudrate=115200):
        super().__init__()
        self.port = port
        self.baudrate = baudrate
        self.serial_conn = None
        self.is_running = True

    def run(self):
        try:
            self.serial_conn = serial.Serial(self.port, self.baudrate, timeout=1)
            self.serial_conn.reset_input_buffer()
            
            while self.is_running:
                if self.serial_conn.in_waiting > 0:
                    line = self.serial_conn.readline().decode('utf-8', errors='ignore').strip()
                    
                    if not line or "T:" in line or "Ready" in line or "Throttle" in line:
                        continue
                    
                    data = line.split(',')
                    if len(data) == 6:
                        try:
                            self.data_received.emit(
                                float(data[0]), float(data[1]), float(data[2]), 
                                float(data[3]), float(data[4]), float(data[5])
                            )
                        except ValueError:
                            print(f"[Corrupted Packet] {line}")
        except Exception as e:
            self.error_signal.emit(str(e))

    def send_command(self, cmd_char):
        if self.serial_conn and self.serial_conn.is_open:
            self.serial_conn.write(cmd_char.encode('utf-8'))

    def stop(self):
        self.is_running = False
        if self.serial_conn and self.serial_conn.is_open:
            self.serial_conn.close()

# ==========================================
# 2. MAIN DASHBOARD UI
# ==========================================
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Team Aviators - Dynamic Telemetry Suite V3")
        self.resize(1600, 950)
        
        # --- DARK UI THEME ---
        self.setStyleSheet("""
            QMainWindow { background-color: #121212; }
            QWidget { color: #E0E0E0; font-family: 'Segoe UI', Arial; }
            QGroupBox { border: 2px solid #2A2A2A; border-radius: 6px; margin-top: 10px; font-weight: bold; font-size: 14px; background-color: #1A1A1A;}
            QGroupBox::title { subcontrol-origin: margin; left: 15px; padding: 0 5px 0 5px; color: #4FC3F7; }
            QPushButton { background-color: #333333; border: 1px solid #555555; border-radius: 4px; padding: 8px; font-weight: bold; }
            QPushButton:hover { background-color: #444444; }
            QPushButton:disabled { background-color: #222222; color: #666666; border: 1px solid #333333; }
            QComboBox { background-color: #2D2D2D; border: 1px solid #555555; padding: 5px; border-radius: 4px; }
            QLabel { font-size: 13px; }
            QCheckBox { font-size: 14px; font-weight: bold; padding: 5px; }
            QCheckBox::indicator { width: 18px; height: 18px; }
        """)
        pg.setConfigOption('background', '#121212')
        pg.setConfigOption('foreground', '#A0A0A0')

        self.worker = None
        
        # --- ROLLING ARRAYS ---
        self.max_points = 150 
        self.ptr = 0 
        
        self.time_x = []
        self.arr_thrust = []
        self.arr_current = []
        self.arr_voltage = []
        self.arr_power = []
        self.arr_efficiency = []

        self.is_recording = False
        self.recorded_data = [] 
        self.start_time = 0

        self.init_ui()

    def init_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)

        # =====================================
        # LEFT PANEL: CONTROLS & LIVE DATA
        # =====================================
        left_layout = QVBoxLayout()
        left_layout.setAlignment(Qt.AlignTop)
        left_layout.setSpacing(12)
        
        # --- 1. Hardware Interface ---
        group_conn = QGroupBox("1. Hardware Interface")
        conn_layout = QVBoxLayout()
        self.combo_ports = QComboBox()
        self.refresh_ports()
        
        btn_refresh = QPushButton("Refresh Ports")
        btn_refresh.clicked.connect(self.refresh_ports)
        
        self.btn_connect = QPushButton("CONNECT TO DAQ")
        self.btn_connect.setStyleSheet("background-color: #00796B; color: white;")
        self.btn_connect.clicked.connect(self.toggle_connection)

        self.lbl_status = QLabel("Status: Offline")
        self.lbl_status.setStyleSheet("color: #FF5252; font-weight: bold;")
        
        conn_layout.addWidget(QLabel("Select COM Port:"))
        conn_layout.addWidget(self.combo_ports)
        conn_layout.addWidget(btn_refresh)
        conn_layout.addWidget(self.btn_connect)
        conn_layout.addWidget(self.lbl_status)
        group_conn.setLayout(conn_layout)
        
        # --- 2. Flight Operations ---
        group_ctrl = QGroupBox("2. Flight Operations")
        ctrl_layout = QVBoxLayout()
        
        self.btn_start = QPushButton("INITIATE SWEEP")
        self.btn_start.setStyleSheet("background-color: #1976D2; color: white; padding: 12px; font-size: 14px;")
        self.btn_start.setEnabled(False)
        self.btn_start.clicked.connect(lambda: self.worker.send_command('S') if self.worker else None)

        self.btn_kill = QPushButton("EMERGENCY KILL")
        self.btn_kill.setStyleSheet("background-color: #D32F2F; color: white; font-weight: bold; padding: 20px; font-size: 16px; border: 2px solid #B71C1C;")
        self.btn_kill.setEnabled(False)
        self.btn_kill.clicked.connect(self.trigger_kill)

        ctrl_layout.addWidget(self.btn_start)
        ctrl_layout.addWidget(self.btn_kill)
        group_ctrl.setLayout(ctrl_layout)

        # --- 3. Data Acquisition ---
        group_record = QGroupBox("3. Data Acquisition")
        record_layout = QVBoxLayout()
        
        self.btn_record = QPushButton("START RECORDING")
        self.btn_record.setStyleSheet("background-color: #388E3C; color: white;")
        self.btn_record.setEnabled(False)
        self.btn_record.clicked.connect(self.toggle_recording)

        self.btn_export = QPushButton("EXPORT CSV")
        self.btn_export.setStyleSheet("background-color: #F57C00; color: white;")
        self.btn_export.setEnabled(False)
        self.btn_export.clicked.connect(self.export_csv)

        self.lbl_rec_status = QLabel("Saved Rows: 0")

        record_layout.addWidget(self.btn_record)
        record_layout.addWidget(self.btn_export)
        record_layout.addWidget(self.lbl_rec_status)
        group_record.setLayout(record_layout)

        # --- 4. Graph Visibility Toggles ---
        group_toggles = QGroupBox("4. Active Visualizations")
        toggles_layout = QVBoxLayout()
        
        self.chk_thrust = QCheckBox("Mechanical Thrust (g)")
        self.chk_current = QCheckBox("Electrical Load (A)")
        self.chk_voltage = QCheckBox("Battery Sag (V)")
        self.chk_power = QCheckBox("System Power (W)")
        self.chk_eff = QCheckBox("Aerodynamic Efficiency (g/W)")
        
        # Default all to ON, except Efficiency (just as an example)
        self.chk_thrust.setChecked(True)
        self.chk_current.setChecked(True)
        self.chk_voltage.setChecked(True)
        self.chk_power.setChecked(True)
        self.chk_eff.setChecked(True)

        self.chk_thrust.setStyleSheet("color: #FF5252;")
        self.chk_current.setStyleSheet("color: #00E676;")
        self.chk_voltage.setStyleSheet("color: #4FC3F7;")
        self.chk_power.setStyleSheet("color: #FFCA28;")
        self.chk_eff.setStyleSheet("color: #E040FB;")

        # Connect toggles to the logic function
        self.chk_thrust.stateChanged.connect(self.update_graph_visibility)
        self.chk_current.stateChanged.connect(self.update_graph_visibility)
        self.chk_voltage.stateChanged.connect(self.update_graph_visibility)
        self.chk_power.stateChanged.connect(self.update_graph_visibility)
        self.chk_eff.stateChanged.connect(self.update_graph_visibility)

        toggles_layout.addWidget(self.chk_thrust)
        toggles_layout.addWidget(self.chk_current)
        toggles_layout.addWidget(self.chk_voltage)
        toggles_layout.addWidget(self.chk_power)
        toggles_layout.addWidget(self.chk_eff)
        group_toggles.setLayout(toggles_layout)

        # --- 5. Instantaneous Telemetry ---
        group_telemetry = QGroupBox("5. Live Telemetry")
        telemetry_layout = QGridLayout()
        
        val_style = "font-size: 24px; font-weight: bold; font-family: 'Consolas', monospace;"
        lbl_style = "font-size: 12px; color: #888888; text-transform: uppercase;"

        self.val_throttle = QLabel("1000 µs"); self.val_throttle.setStyleSheet(val_style + "color: #FFFFFF;")
        self.val_thrust   = QLabel("0 g");     self.val_thrust.setStyleSheet(val_style + "color: #FF5252;")
        self.val_current  = QLabel("0.00 A");  self.val_current.setStyleSheet(val_style + "color: #00E676;")
        self.val_voltage  = QLabel("0.00 V");  self.val_voltage.setStyleSheet(val_style + "color: #4FC3F7;")
        self.val_power    = QLabel("0.0 W");   self.val_power.setStyleSheet(val_style + "color: #FFCA28;")
        self.val_eff      = QLabel("0.00 g/W");self.val_eff.setStyleSheet(val_style + "color: #E040FB;")

        telemetry_layout.addWidget(QLabel("Throttle:", styleSheet=lbl_style), 0, 0)
        telemetry_layout.addWidget(self.val_throttle, 1, 0)
        telemetry_layout.addWidget(QLabel("Thrust:", styleSheet=lbl_style), 0, 1)
        telemetry_layout.addWidget(self.val_thrust, 1, 1)
        
        telemetry_layout.addWidget(QLabel("Current:", styleSheet=lbl_style), 2, 0)
        telemetry_layout.addWidget(self.val_current, 3, 0)
        telemetry_layout.addWidget(QLabel("Voltage:", styleSheet=lbl_style), 2, 1)
        telemetry_layout.addWidget(self.val_voltage, 3, 1)
        
        telemetry_layout.addWidget(QLabel("Power:", styleSheet=lbl_style), 4, 0)
        telemetry_layout.addWidget(self.val_power, 5, 0)
        telemetry_layout.addWidget(QLabel("Efficiency:", styleSheet=lbl_style), 4, 1)
        telemetry_layout.addWidget(self.val_eff, 5, 1)

        group_telemetry.setLayout(telemetry_layout)

        # Assemble Left Column
        left_layout.addWidget(group_conn)
        left_layout.addWidget(group_ctrl)
        left_layout.addWidget(group_record)
        left_layout.addWidget(group_toggles)
        left_layout.addWidget(group_telemetry)
        left_layout.addStretch()
        main_layout.addLayout(left_layout, 1) 

        # =====================================
        # RIGHT PANEL: CONTINUOUS GRAPHS
        # =====================================
        self.graph_layout = QVBoxLayout()
        self.graph_layout.setSpacing(5)
        
        # Define the 5 plots
        self.plot_thrust = self.create_plot("Live Thrust (g)", 'Thrust', 'g', '#FF5252')
        self.curve_thrust = self.plot_thrust.plot(pen=pg.mkPen('#FF5252', width=2))
        
        self.plot_current = self.create_plot("Live Current Draw (A)", 'Current', 'A', '#00E676')
        self.curve_current = self.plot_current.plot(pen=pg.mkPen('#00E676', width=2))

        self.plot_voltage = self.create_plot("Battery Voltage Sag (V)", 'Voltage', 'V', '#4FC3F7')
        self.curve_voltage = self.plot_voltage.plot(pen=pg.mkPen('#4FC3F7', width=2))

        self.plot_power = self.create_plot("System Power (W)", 'Power', 'W', '#FFCA28')
        self.curve_power = self.plot_power.plot(pen=pg.mkPen('#FFCA28', width=2))

        self.plot_eff = self.create_plot("Aerodynamic Efficiency (g/W)", 'Efficiency', 'g/W', '#E040FB')
        self.curve_eff = self.plot_eff.plot(pen=pg.mkPen('#E040FB', width=2))

        # Add to layout
        self.graph_layout.addWidget(self.plot_thrust)
        self.graph_layout.addWidget(self.plot_current)
        self.graph_layout.addWidget(self.plot_voltage)
        self.graph_layout.addWidget(self.plot_power)
        self.graph_layout.addWidget(self.plot_eff)
        
        main_layout.addLayout(self.graph_layout, 4) # Give graphs more horizontal weight

    def create_plot(self, title, label_y, units, color):
        plot = pg.PlotWidget(title=title)
        plot.showGrid(x=True, y=True, alpha=0.3)
        plot.setLabel('left', label_y, units=units)
        plot.enableAutoRange(axis='y')
        plot.getAxis('left').setTextPen(color)
        plot.setTitle(title, color=color, size="10pt")
        return plot

    def update_graph_visibility(self):
        # Dynamically show/hide graphs based on checkboxes
        self.plot_thrust.setVisible(self.chk_thrust.isChecked())
        self.plot_current.setVisible(self.chk_current.isChecked())
        self.plot_voltage.setVisible(self.chk_voltage.isChecked())
        self.plot_power.setVisible(self.chk_power.isChecked())
        self.plot_eff.setVisible(self.chk_eff.isChecked())

    # --- FUNCTIONAL LOGIC ---
    
    def refresh_ports(self):
        self.combo_ports.clear()
        for port in serial.tools.list_ports.comports():
            self.combo_ports.addItem(port.device)

    def toggle_connection(self):
        if self.worker is None or not self.worker.is_running:
            port = self.combo_ports.currentText()
            if not port: return
            
            # Reset arrays
            self.time_x = []
            self.arr_thrust = []
            self.arr_current = []
            self.arr_voltage = []
            self.arr_power = []
            self.arr_efficiency = []
            self.ptr = 0

            self.worker = SerialWorker(port)
            self.worker.data_received.connect(self.update_data)
            self.worker.error_signal.connect(self.handle_error)
            self.worker.start()
            
            self.btn_connect.setText("DISCONNECT FROM DAQ")
            self.btn_connect.setStyleSheet("background-color: #555555; color: white;")
            self.btn_start.setEnabled(True)
            self.btn_kill.setEnabled(True)
            self.btn_record.setEnabled(True)
            self.lbl_status.setText(f"Status: Linked to {port}")
            self.lbl_status.setStyleSheet("color: #00E676; font-weight: bold;")
        else:
            self.worker.stop()
            self.worker.wait()
            self.worker = None
            
            self.btn_connect.setText("CONNECT TO DAQ")
            self.btn_connect.setStyleSheet("background-color: #00796B; color: white;")
            self.btn_start.setEnabled(False)
            self.btn_kill.setEnabled(False)
            if self.is_recording:
                self.toggle_recording()
            self.btn_record.setEnabled(False)
            self.lbl_status.setText("Status: Offline")
            self.lbl_status.setStyleSheet("color: #FF5252; font-weight: bold;")

    def trigger_kill(self):
        if self.worker:
            self.worker.send_command('X')
            self.val_throttle.setText("KILLED")
            self.val_throttle.setStyleSheet("color: #FF0000; font-size: 24px; font-weight: bold; font-family: 'Consolas';")

    def toggle_recording(self):
        if not self.is_recording:
            self.is_recording = True
            self.recorded_data.clear()
            self.start_time = time.time()
            self.btn_record.setText("STOP RECORDING")
            self.btn_record.setStyleSheet("background-color: #D32F2F; color: white; border: 2px solid white;")
            self.btn_export.setEnabled(False)
        else:
            self.is_recording = False
            self.btn_record.setText("START RECORDING")
            self.btn_record.setStyleSheet("background-color: #388E3C; color: white;")
            self.btn_export.setEnabled(True)

    def update_data(self, thr, v, i, p, t, e):
        # 1. Update text fields
        self.val_throttle.setText(f"{int(thr)} µs")
        self.val_voltage.setText(f"{v:.2f} V")
        self.val_current.setText(f"{i:.2f} A")
        self.val_power.setText(f"{p:.1f} W")
        self.val_thrust.setText(f"{int(t)} g")
        self.val_eff.setText(f"{e:.2f} g/W")

        # 2. Append to Python Lists
        self.time_x.append(self.ptr)
        self.arr_thrust.append(t)
        self.arr_voltage.append(v)
        self.arr_current.append(i)
        self.arr_power.append(p)
        self.arr_efficiency.append(e)
        self.ptr += 1

        # 3. Restrict length (Scrolling effect)
        if len(self.time_x) > self.max_points:
            self.time_x.pop(0)
            self.arr_thrust.pop(0)
            self.arr_voltage.pop(0)
            self.arr_current.pop(0)
            self.arr_power.pop(0)
            self.arr_efficiency.pop(0)

        # 4. Update Graphs SYNCHRONOUSLY
        # Data is updated even if hidden, so it's ready when toggled on
        self.curve_thrust.setData(self.time_x, self.arr_thrust)
        self.curve_current.setData(self.time_x, self.arr_current)
        self.curve_voltage.setData(self.time_x, self.arr_voltage)
        self.curve_power.setData(self.time_x, self.arr_power)
        self.curve_eff.setData(self.time_x, self.arr_efficiency)

        # 5. Handle Recording
        if self.is_recording:
            elapsed = round(time.time() - self.start_time, 3)
            self.recorded_data.append([elapsed, thr, v, i, p, t, e])
            self.lbl_rec_status.setText(f"Saved Rows: {len(self.recorded_data)}")

    def export_csv(self):
        if not self.recorded_data:
            return
            
        options = QFileDialog.Options()
        file_path, _ = QFileDialog.getSaveFileName(self, "Export Telemetry Data", "Aviators_Full_Telemetry.csv", "CSV Files (*.csv)", options=options)
        
        if file_path:
            try:
                with open(file_path, mode='w', newline='') as file:
                    writer = csv.writer(file)
                    writer.writerow(["Time(s)", "Throttle(us)", "Voltage(V)", "Current(A)", "Power(W)", "Thrust(g)", "Efficiency(g/W)"])
                    writer.writerows(self.recorded_data)
                QMessageBox.information(self, "Success", f"Data successfully exported to:\n{file_path}")
            except Exception as e:
                QMessageBox.critical(self, "Export Error", f"Failed to save file:\n{str(e)}")

    def handle_error(self, err_msg):
        self.lbl_status.setText("ERROR: Port Lost")
        self.toggle_connection()

    def closeEvent(self, event):
        if self.worker:
            self.worker.stop()
            self.worker.wait()
        event.accept()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion") 
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())
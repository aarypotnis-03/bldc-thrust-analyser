import sys
import os
import subprocess

# ==========================================
# 1. AUTO-DEPENDENCY CHECK & INSTALLER
# ==========================================
try:
    import PySide6
    import pyqtgraph as pg
    import websocket
    import serial
    import serial.tools.list_ports
    import numpy as np
    import sympy
    import matplotlib
except ImportError:
    print("Dependencies missing! Running auto-installer...")    
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "PySide6", "pyqtgraph", "websocket-client", "pyserial", "numpy", "sympy", "matplotlib"])
        print("Dependencies installed successfully! Launching app...")
        os.execv(sys.executable, [sys.executable] + sys.argv)
    except Exception as e:
        print(f"Error during auto-installation: {e}")
        sys.exit(1)

# ==========================================
# 2. RUN APP
# ==========================================
from PySide6.QtWidgets import QApplication
from main_window import MainWindow

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = MainWindow()
    window.show()
    sys.exit(app.exec())

import json
import websocket
import serial
import serial.tools.list_ports
from PySide6.QtCore import QThread, Signal

class WebSocketWorker(QThread):
    data_received = Signal(dict)
    status_received = Signal(dict)
    error_received = Signal(str)
    op_error_received = Signal(str)

    def __init__(self, ip="192.168.4.1", port=81):
        super().__init__()
        self.ip = ip
        self.port = port
        self.ws = None
        self.is_running = True

    def run(self):
        try:
            websocket.setdefaulttimeout(3.0)
            ws_url = f"ws://{self.ip}:{self.port}"
            self.ws = websocket.WebSocketApp(
                ws_url,
                on_message=self.on_message,
                on_error=self.on_error,
                on_close=self.on_close
            )
            self.ws.run_forever()
        except Exception as e:
            self.error_received.emit(str(e))
        finally:
            self.stop()

    def on_message(self, ws, message):
        try:
            data = json.loads(message)
            if "type" in data:
                if data["type"] == "data":
                    self.data_received.emit(data)
                elif data["type"] == "status":
                    self.status_received.emit(data)
                elif data["type"] == "error":
                    self.op_error_received.emit(data["msg"])
        except Exception as e:
            pass

    def on_error(self, ws, error):
        self.error_received.emit(str(error))

    def on_close(self, ws, close_status_code, close_msg):
        self.error_received.emit("WebSocket link disconnected")

    def send_command(self, cmd):
        if self.ws and self.ws.sock and self.ws.sock.connected:
            try:
                self.ws.send(cmd)
            except Exception as e:
                self.error_received.emit(f"Send failed: {str(e)}")

    def stop(self):
        self.is_running = False
        if self.ws:
            try:
                self.ws.close()
            except:
                pass


class SerialWorker(QThread):
    data_received = Signal(dict)
    status_received = Signal(dict)
    error_received = Signal(str)
    op_error_received = Signal(str)

    def __init__(self, port, baud=115200):
        super().__init__()
        self.port = port
        self.baud = baud
        self.ser = None
        self.is_running = True

    def run(self):
        try:
            self.ser = serial.Serial()
            self.ser.port = self.port
            self.ser.baudrate = self.baud
            self.ser.timeout = 1.0
            self.ser.dsrdtr = False
            self.ser.rtscts = False
            self.ser.dtr = False
            self.ser.rts = False
            self.ser.open()
            
            # Explicitly release DTR/RTS lines to prevent holding ESP32 in reset mode
            self.ser.dtr = False
            self.ser.rts = False
            self.ser.reset_input_buffer()
            self.ser.reset_output_buffer()
            
            while self.is_running:
                if self.ser.in_waiting:
                    line = self.ser.readline().decode('utf-8', errors='ignore').strip()
                    if not line:
                        continue
                    try:
                        data = json.loads(line)
                        if "type" in data:
                            if data["type"] == "data":
                                self.data_received.emit(data)
                            elif data["type"] == "status":
                                self.status_received.emit(data)
                            elif data["type"] == "error":
                                self.op_error_received.emit(data["msg"])
                    except json.JSONDecodeError:
                        pass
                else:
                    self.msleep(10)
        except Exception as e:
            self.error_received.emit(str(e))
        finally:
            self.stop()

    def send_command(self, cmd):
        if self.ser and self.ser.is_open:
            try:
                self.ser.write((cmd + "\n").encode('utf-8'))
            except Exception as e:
                self.error_received.emit(f"Send failed: {str(e)}")

    def stop(self):
        self.is_running = False
        if self.ser and self.ser.is_open:
            try:
                self.ser.close()
            except:
                pass

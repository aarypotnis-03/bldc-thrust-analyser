#include <Arduino.h>
#include <WiFi.h>
#include <WebSocketsServer.h>
#include <ArduinoOTA.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <HX711.h>
#include <INA226.h>
#include <ESP32Servo.h>
#include <ArduinoJson.h>
#include <EEPROM.h>
#include "soc/soc.h"
#include "soc/rtc_cntl_reg.h"

// ==========================================
// 1. PIN DEFINITIONS & HARDWARE ADDRESSES
// ==========================================
#define ESC_PIN 18             // P18 (GPIO 18) - PWM Out for ESC
#define LOADCELL_DOUT_PIN 25   // P25 (GPIO 25) - DOUT Pin for HX711 Load Cell
#define LOADCELL_SCK_PIN 26    // P26 (GPIO 26) - SCK Pin for HX711 Load Cell
#define I2C_SDA 21             // P21 (GPIO 21) - Hardware SDA Pin
#define I2C_SCL 22             // P22 (GPIO 22) - Hardware SCL Pin

#define I2C_LCD_ADDR 0x27  // Standard 16x2 LCD I2C Address
#define I2C_INA_ADDR 0x40  // Standard INA226 I2C Address

// ==========================================
// 2. DEVICE & SERVER INSTANTIATIONS
// ==========================================
Servo esc;
HX711 scale;
bool hasLCD = false;
LiquidCrystal_I2C lcd(I2C_LCD_ADDR, 16, 2);
INA226 INA(I2C_INA_ADDR);

// Web and OTA Servers
WebSocketsServer webSocket = WebSocketsServer(81);

// ==========================================
// 3. STATE & SAFETY VARIABLES
// ==========================================
int currentThrottle = 1000;   // ESC Throttle in microseconds (1000 = idle, 2000 = max)
int targetThrottle = 1000;    // Target throttle for software slew rate ramping

// Sweep state variables
bool isSweepRunning = false;
int sweepStart = 1000;
int sweepEnd = 2000;
int sweepStep = 50;
unsigned long sweepStepDuration = 1000;
unsigned long lastSweepStepTime = 0;

// Non-blocking timer markers
unsigned long lastTelemetryTime = 0;
unsigned long lastLCDTime = 0;

unsigned long TELEMETRY_INTERVAL = 100; // 10Hz transmission (100ms)
const unsigned long LCD_INTERVAL = 250;       // 4Hz refresh (250ms)

// Heartbeat Watchdog (Safety failsafe if Wi-Fi disconnects while motor running)
unsigned long lastHeartbeatTime = 0;
unsigned long HEARTBEAT_TIMEOUT = 4000;  // Shut down motor if no packet received in 4.0 seconds

float lastThrustValue = 0.0; // Current filtered thrust value in grams

// ==========================================
// 4. PERSISTENT STORAGE (EEPROM ON FLASH)
// ==========================================
const byte EEPROM_MAGIC_BYTE = 0xBD; // Marks valid calibration data in EEPROM
const int EEPROM_MAGIC_ADDR = 0;
const int EEPROM_CAL_ADDR = 1;

void saveCalibration(float factor) {
  EEPROM.write(EEPROM_MAGIC_ADDR, EEPROM_MAGIC_BYTE);
  EEPROM.put(EEPROM_CAL_ADDR, factor);
  EEPROM.commit(); // Write changes to physical flash
}

void loadCalibration() {
  byte magic = EEPROM.read(EEPROM_MAGIC_ADDR);
  if (magic == EEPROM_MAGIC_BYTE) {
    float factor;
    EEPROM.get(EEPROM_CAL_ADDR, factor);
    if (abs(factor) > 0.001) {
      scale.set_scale(factor);
    } else {
      scale.set_scale(-7050.0);
    }
  } else {
    // Default fallback calibration factor if not yet calibrated
    scale.set_scale(-7050.0);
  }
}

// ==========================================
// 5. HELPER COMMUNICATIONS
// ==========================================
void sendStatus(const char* status, const char* msg) {
  JsonDocument doc;
  doc["type"] = "status";
  doc["status"] = status;
  doc["msg"] = msg;
  
  String jsonString;
  serializeJson(doc, jsonString);
  webSocket.broadcastTXT(jsonString); // Wireless WebSocket transmission
  
  serializeJson(doc, Serial);         // Wired backup logging
  Serial.println();
}

void sendError(const char* errMsg) {
  JsonDocument doc;
  doc["type"] = "error";
  doc["msg"] = errMsg;
  
  String jsonString;
  serializeJson(doc, jsonString);
  webSocket.broadcastTXT(jsonString);
  
  serializeJson(doc, Serial);
  Serial.println();
}

// ==========================================
// 6. CONTROL OPERATIONS
// ==========================================
void emergencyKill() {
  isSweepRunning = false;
  targetThrottle = 1000;
  currentThrottle = 1000;
  esc.writeMicroseconds(currentThrottle);
  
  // Force immediate LCD updates & send status packet
  lcd.clear();
  lcd.print("!!! KILLED !!!");
  lcd.setCursor(0, 1);
  lcd.print("ESC SHUT DOWN");
  
  sendStatus("KILLED", "Emergency Kill activated");
}

void startSweep(int start, int end, int step, int duration) {
  sweepStart = start;
  sweepEnd = end;
  sweepStep = step;
  sweepStepDuration = duration;
  
  isSweepRunning = true;
  targetThrottle = start;
  lastSweepStepTime = millis();
  
  sendStatus("SWEEPING", "Automated sweep sequence started");
  
  lcd.clear();
  lcd.print("TEST RUNNING...");
}

void updateSweep() {
  if (!isSweepRunning) return;
  
  unsigned long now = millis();
  if (now - lastSweepStepTime >= sweepStepDuration) {
    lastSweepStepTime = now;
    
    // Determine sweep direction (ramp up vs ramp down)
    if (sweepStart <= sweepEnd) {
      targetThrottle += sweepStep;
      if (targetThrottle > sweepEnd) {
        // Ramped up fully, wrap up sweep safely
        isSweepRunning = false;
        targetThrottle = 1000;
        currentThrottle = 1000;
        esc.writeMicroseconds(1000);
        lastHeartbeatTime = millis();
        sendStatus("IDLE", "Sweep completed successfully");
        if (hasLCD) {
          lcd.clear();
          lcd.print("Sweep Completed");
          lcd.setCursor(0, 1);
          lcd.print("Motor Safed");
        }
      }
    } else {
      targetThrottle -= sweepStep;
      if (targetThrottle < sweepEnd) {
        // Ramped down fully, wrap up sweep safely
        isSweepRunning = false;
        targetThrottle = 1000;
        currentThrottle = 1000;
        esc.writeMicroseconds(1000);
        lastHeartbeatTime = millis();
        sendStatus("IDLE", "Sweep completed successfully");
        if (hasLCD) {
          lcd.clear();
          lcd.print("Sweep Completed");
          lcd.setCursor(0, 1);
          lcd.print("Motor Safed");
        }
      }
    }
  }
}

void processCommand(char* cmd) {
  // Commands parsed:
  // TARE -> Tares the load cell scale
  // CAL,<weight> (e.g. CAL,500) -> Calibrates with known weight in grams
  // T<val> (e.g. T1250) -> Sets manual throttle (1000 to 2000)
  // S,<start>,<end>,<step>,<duration> (e.g. S,1000,1800,50,1000) -> Starts sweep
  // W,<val> -> Watchdog timeout limit in ms
  // F,<val> -> Telemetry rate interval in ms
  
  // Immediate Kill Command Check
  if (cmd[0] == 'X' || cmd[0] == 'x' || strcmp(cmd, "KILL") == 0) {
    emergencyKill();
    return;
  }

  // 1. Check exact TARE command
  if (strcmp(cmd, "TARE") == 0 || strcmp(cmd, "tare") == 0) {
    scale.tare();
    lastThrustValue = 0.0;
    sendStatus("TARED", "Load cell zero offset set");
    return;
  }
  
  // 2. Check exact CAL command
  if (strncmp(cmd, "CAL,", 4) == 0 || strncmp(cmd, "cal,", 4) == 0) {
    float knownWeight = atof(cmd + 4);
    if (knownWeight > 0.1) {
      double rawVal = scale.get_value(10);
      float calFactor = rawVal / knownWeight;
      
      if (abs(calFactor) > 0.001) {
        scale.set_scale(calFactor);
        saveCalibration(calFactor);
        lastThrustValue = knownWeight;
        char calMsg[80];
        snprintf(calMsg, sizeof(calMsg), "Calibration factor: %.2f saved to EEPROM", calFactor);
        sendStatus("CALIBRATED", calMsg);
      } else {
        sendError("Error: Calibration failed (raw reading is zero)");
      }
    } else {
      sendError("Error: Invalid weight for calibration");
    }
    return;
  }

  // 2b. Check direct SET_SCALE command (e.g. SET_SCALE,-7050.0)
  if (strncmp(cmd, "SET_SCALE,", 10) == 0 || strncmp(cmd, "set_scale,", 10) == 0) {
    float directFactor = atof(cmd + 10);
    if (abs(directFactor) > 0.0001) {
      scale.set_scale(directFactor);
      saveCalibration(directFactor);
      char scaleMsg[80];
      snprintf(scaleMsg, sizeof(scaleMsg), "Scale factor: %.2f saved to EEPROM", directFactor);
      sendStatus("SCALE_SET", scaleMsg);
    } else {
      sendError("Error: Invalid scale factor value");
    }
    return;
  }

  // 2c. Check GET_CAL query command
  if (strcmp(cmd, "GET_CAL") == 0 || strcmp(cmd, "get_cal") == 0) {
    float curScale = scale.get_scale();
    long curOffset = scale.get_offset();
    char calInfo[80];
    snprintf(calInfo, sizeof(calInfo), "Active Scale: %.2f | Tare Offset: %ld", curScale, curOffset);
    sendStatus("CAL_INFO", calInfo);
    return;
  }

  // 2d. Check GET_RAW query command
  if (strcmp(cmd, "GET_RAW") == 0 || strcmp(cmd, "get_raw") == 0) {
    long rawAdc = scale.read_average(3);
    long diffFromTare = scale.get_value(3);
    char rawInfo[80];
    snprintf(rawInfo, sizeof(rawInfo), "Raw ADC: %ld | Diff from Tare: %ld", rawAdc, diffFromTare);
    sendStatus("RAW_INFO", rawInfo);
    return;
  }

  // 3. Check watchdog config
  if (strncmp(cmd, "W,", 2) == 0 || strncmp(cmd, "w,", 2) == 0) {
    unsigned long val = strtoul(cmd + 2, NULL, 10);
    if (val >= 500 && val <= 10000) {
      HEARTBEAT_TIMEOUT = val;
      sendStatus("SET_WD", "Heartbeat watchdog timeout updated");
    } else {
      sendError("Error: Invalid watchdog timeout (500-10000 ms)");
    }
    return;
  }
  
  // 4. Check frequency config
  if (strncmp(cmd, "F,", 2) == 0 || strncmp(cmd, "f,", 2) == 0) {
    unsigned long val = strtoul(cmd + 2, NULL, 10);
    if (val >= 20 && val <= 1000) {
      TELEMETRY_INTERVAL = val;
      sendStatus("SET_FREQ", "Telemetry frequency interval updated");
    } else {
      sendError("Error: Invalid telemetry interval (20-1000 ms)");
    }
    return;
  }

  // 5. Check manual throttle setting (T)
  if (cmd[0] == 'T' || cmd[0] == 't') {
    if (isSweepRunning) {
      sendError("Command rejected: Sweep is currently running");
      return;
    }
    int val = atoi(cmd + 1);
    if (val >= 1000 && val <= 2000) {
      targetThrottle = val;
      lastHeartbeatTime = millis();
      sendStatus("IDLE", "Manual throttle target updated");
    } else {
      sendError("Error: Throttle must be between 1000 and 2000 us");
    }
    return;
  }

  // 6. Check sweep command (S)
  if (cmd[0] == 'S' || cmd[0] == 's') {
    int start = 1000;
    int end = 2000;
    int step = 50;
    int duration = 1000;
    
    char* token = strtok(cmd, ","); // Skip the 'S'
    token = strtok(NULL, ",");
    if (token) start = atoi(token);
    token = strtok(NULL, ",");
    if (token) end = atoi(token);
    token = strtok(NULL, ",");
    if (token) step = atoi(token);
    token = strtok(NULL, ",");
    if (token) duration = atoi(token);
    
    if (start < 1000 || start > 2000 || end < 1000 || end > 2000 || step <= 0 || duration < 100) {
      sendError("Error: Invalid sweep parameters");
      return;
    }
    
    startSweep(start, end, step, duration);
    return;
  }

  sendError("Error: Unknown command");
}

// ==========================================
// 7. WEBSOCKET EVENT PARSER & HANDLER
// ==========================================
void webSocketEvent(uint8_t num, WStype_t type, uint8_t * payload, size_t length) {
  switch(type) {
    case WStype_DISCONNECTED:
      // If the link drops while running manual fader override, kill the motor immediately.
      // If an automated sweep is running, let it complete its pre-programmed sequence safely on-board.
      if (currentThrottle > 1000 && !isSweepRunning) {
        emergencyKill();
      }
      break;
      
    case WStype_CONNECTED:
      lastHeartbeatTime = millis(); // Reset heartbeat window on connection
      sendStatus("IDLE", "Rig ready. Signal link established.");
      break;
      
    case WStype_TEXT: {
      lastHeartbeatTime = millis(); // Reset heartbeat window
      
      // Parse heartbeat packet ("H")
      if (length == 1 && payload[0] == 'H') {
        break; 
      }
      
      // Safely copy and null-terminate into local stack buffer
      char safeCmd[64];
      size_t copyLen = length;
      if (copyLen >= sizeof(safeCmd)) copyLen = sizeof(safeCmd) - 1;
      memcpy(safeCmd, payload, copyLen);
      safeCmd[copyLen] = '\0';
      
      // Trim leading whitespace
      char* trimmed = safeCmd;
      while (*trimmed == ' ' || *trimmed == '\t' || *trimmed == '\r' || *trimmed == '\n') trimmed++;
      
      if (strlen(trimmed) > 0) {
        processCommand(trimmed);
      }
      break;
    }
      
    default:
      break;
  }
}

// ==========================================
// 8. DATA ACQUISITION & TELEMETRY STREAM
// ==========================================
unsigned long lastHX711ReadyTime = 0;

float readSafeThrust() {
  if (scale.is_ready()) {
    lastHX711ReadyTime = millis();
    // Protect the 24-bit bit-banged read from ESP32 Wi-Fi / FreeRTOS interrupt jitter
    portMUX_TYPE mux = portMUX_INITIALIZER_UNLOCKED;
    portENTER_CRITICAL(&mux);
    float raw = scale.get_units(1);
    portEXIT_CRITICAL(&mux);
    
    // Discard corrupted overflow / underflow spike frames
    if (!isnan(raw) && raw > -15000.0 && raw < 15000.0) {
      // Light digital exponential moving average (EMA) to prevent single-sample jitter
      if (lastThrustValue == 0.0 && abs(raw) < 5.0) {
        lastThrustValue = raw;
      } else {
        lastThrustValue = (0.6f * lastThrustValue) + (0.4f * raw);
      }
    }
  } else {
    // Watchdog: If HX711 chip has not been ready for > 400ms (more than 4 missed cycles at 10Hz),
    // pulse the clock pin low and wake up the chip in case it was stuck in power-down mode
    if (millis() - lastHX711ReadyTime > 400) {
      digitalWrite(LOADCELL_SCK_PIN, LOW);
      scale.power_up();
      lastHX711ReadyTime = millis();
    }
  }
  
  return lastThrustValue;
}

void sendTelemetry() {
  float busVoltage = INA.getBusVoltage();
  float current_A = INA.getCurrent();
  float power_W = busVoltage * current_A; // Calculate in software for absolute accuracy
  float thrust_g = readSafeThrust(); 
  
  if (current_A < 0) current_A = 0;
  if (power_W < 0) power_W = 0;
  
  float efficiency = 0.0;
  if (power_W > 0.1 && thrust_g > 0.0) {
    efficiency = thrust_g / power_W; // grams per Watt (g/W)
  }
  
  JsonDocument doc;
  doc["type"] = "data";
  doc["throttle"] = currentThrottle;
  doc["voltage"] = busVoltage;
  doc["current"] = current_A;
  doc["power"] = power_W;
  doc["thrust"] = thrust_g;
  doc["efficiency"] = efficiency;
  
  String jsonString;
  serializeJson(doc, jsonString);
  webSocket.broadcastTXT(jsonString); // Broadcast to all connected clients
  
  // Parallel output to Serial as secondary debug output
  serializeJson(doc, Serial);
  Serial.println();
}

void updateLCD() {
  if (!hasLCD) return;
  
  float busVoltage = INA.getBusVoltage();
  float current_A = INA.getCurrent();
  float thrust_g = readSafeThrust();
  
  if (thrust_g < 0) thrust_g = 0;
  if (current_A < 0) current_A = 0;
  
  int throttle_pct = map(currentThrottle, 1000, 2000, 0, 100);
  
  // Line 1: Throttle & Voltage
  lcd.setCursor(0, 0);
  lcd.print("T:");
  if (throttle_pct < 100) lcd.print(" ");
  if (throttle_pct < 100) lcd.print(" ");
  lcd.print(throttle_pct);
  lcd.print("% ");
  
  lcd.print("V:");
  lcd.print(busVoltage, 1);
  lcd.print("V   ");
  
  // Line 2: Thrust (Weight) & Current
  lcd.setCursor(0, 1);
  lcd.print("W:");
  lcd.print((int)thrust_g);
  lcd.print("g  ");
  
  lcd.setCursor(9, 1);
  lcd.print("I:");
  lcd.print(current_A, 1);
  lcd.print("A  ");
}

// --- SERIAL COMMAND READER ---
void handleSerialCommands() {
  static String inputBuffer = "";
  while (Serial.available() > 0) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') {
      inputBuffer.trim();
      if (inputBuffer.length() > 0) {
        lastHeartbeatTime = millis(); // Reset heartbeat window
        if (inputBuffer == "H") {
          inputBuffer = "";
          continue;
        }
        processCommand((char*)inputBuffer.c_str());
      }
      inputBuffer = "";
    } else {
      if (inputBuffer.length() < 64) {
        inputBuffer += c;
      } else {
        inputBuffer = ""; // Reset if buffer overflow
      }
    }
  }
}

// ==========================================
// 9. SYSTEM INITIALIZATION & LOOP
// ==========================================
void setup() {
  WRITE_PERI_REG(RTC_CNTL_BROWN_OUT_REG, 0); // Disable ESP32 brownout detector to prevent voltage sag resets
  Serial.begin(115200);
  
  // Initialize I2C explicitly with specific pins from your NodeMCU ESP-32S
  Wire.begin(I2C_SDA, I2C_SCL);
  
  // Initialize flash-emulated EEPROM (allocating a 32-byte block)
  EEPROM.begin(32);
  
  // 1. Check if I2C LCD is physically present
  Wire.beginTransmission(I2C_LCD_ADDR);
  if (Wire.endTransmission() == 0) {
    hasLCD = true;
    lcd.init();
    lcd.backlight();
    lcd.setCursor(0, 0);
    lcd.print("Team Aviators");
    lcd.setCursor(0, 1);
    lcd.print("Initializing...");
  } else {
    hasLCD = false;
    Serial.println("[INFO] I2C LCD not detected. Skipping LCD routines to prevent bus timeouts.");
  }
  
  // 2. Initialize Wi-Fi Access Point Mode
  WiFi.softAP("AviatorsThrustStand", "AVIATORS-2024");
  
  // 3. Initialize WebSocket Server
  webSocket.begin();
  webSocket.onEvent(webSocketEvent);
  
  // 4. Initialize OTA updates
  ArduinoOTA.setHostname("AviatorsThrustStand");
  ArduinoOTA.begin();
  
  // 5. Initialize INA226 Power Monitor
  if (!INA.begin()) {
    sendError("Hardware error: INA226 not found");
  } else {
    // 0.0015 Ohm Shunt (e.g. 50A/75mV Shunt), 50.0 Amps maximum scale
    INA.setMaxCurrentShunt(50.0, 0.0015);
  }
  
  // 6. Initialize HX711 Load Cell
  scale.begin(LOADCELL_DOUT_PIN, LOADCELL_SCK_PIN);
  loadCalibration();
  scale.tare();
  
  // 7. Secure & Arm ESC
  ESP32PWM::allocateTimer(0);
  ESP32PWM::allocateTimer(1);
  ESP32PWM::allocateTimer(2);
  ESP32PWM::allocateTimer(3);
  esc.setPeriodHertz(50);      // Standard 50Hz servo update frequency
  esc.attach(ESC_PIN, 1000, 2000);
  esc.writeMicroseconds(1000); // 0% throttle pulse
  delay(3000);                 // Wait 3 seconds for safety arming sequence to complete
  
  if (hasLCD) {
    lcd.clear();
    lcd.print("Armed & Ready");
  }
  
  // Serial reporting for setup debug
  Serial.println("Wi-Fi Hotspot: AviatorsThrustStand");
  Serial.println("ESP32 IP: 192.168.4.1");
}

void loop() {
  // Handle incoming commands from USB Serial
  handleSerialCommands();
  
  unsigned long now = millis();
  
  // --- 0. THROTTLE SLEW RATE LIMITER (RAMPING) ---
  static unsigned long lastRampTime = 0;
  if (now - lastRampTime >= 1) { // 1ms timer ticks
    lastRampTime = now;
    if (currentThrottle != targetThrottle) {
      if (currentThrottle < targetThrottle) {
        currentThrottle += 2; // Ramping up: +2us per ms (2000us/sec slew rate)
        if (currentThrottle > targetThrottle) currentThrottle = targetThrottle;
      } else {
        currentThrottle -= 10; // Ramping down: -10us per ms (faster deceleration for safety)
        if (currentThrottle < targetThrottle) currentThrottle = targetThrottle;
      }
      esc.writeMicroseconds(currentThrottle);
    }
  }
  
  // --- 1. HANDLE OTA PROTOCOL & WEBSOCKET TIMERS ---
  ArduinoOTA.handle();
  webSocket.loop();
  
  // --- 2. SYSTEM HEARTBEAT FAILSAPE WATCHDOG ---
  if (currentThrottle > 1000 && !isSweepRunning) { // Check watchdog only when motor is active and not sweeping
    if (now - lastHeartbeatTime >= HEARTBEAT_TIMEOUT) {
      emergencyKill();
    }
  } else {
    // Reset watchdog timer when motor is off or during sweeps to prevent lockout
    lastHeartbeatTime = now;
  }
  
  // --- 3. RUN AUTO SWEEP PROGRESSION ---
  updateSweep();
  
  // --- 4. STREAM TELEMETRY DATA PACKETS (10Hz) ---
  if (now - lastTelemetryTime >= TELEMETRY_INTERVAL) {
    lastTelemetryTime = now;
    sendTelemetry();
  }
  
  // --- 5. REFRESH ON-BOARD LCD DISPLAY (4Hz) ---
  if (!isSweepRunning) { // Avoid splitting I2C time slice during high-stress tests
    if (now - lastLCDTime >= LCD_INTERVAL) {
      lastLCDTime = now;
      updateLCD();
    }
  }
}
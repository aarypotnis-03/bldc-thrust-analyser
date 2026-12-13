#include <Arduino.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <HX711.h>
#include <INA226.h>
#include <Servo.h>
#include <ArduinoJson.h>
#include <EEPROM.h>

// ==========================================
// 1. PIN DEFINITIONS & HARDWARE ADDRESSES
// ==========================================
#define ESC_PIN 9
#define LOADCELL_DOUT_PIN 4
#define LOADCELL_SCK_PIN 5
#define I2C_LCD_ADDR 0x27  // Standard 16x2 LCD I2C Address
#define I2C_INA_ADDR 0x40  // Standard INA226 I2C Address

// ==========================================
// 2. DEVICE INSTANTIATIONS
// ==========================================
Servo esc;
HX711 scale;
LiquidCrystal_I2C lcd(I2C_LCD_ADDR, 16, 2);
INA226 INA(I2C_INA_ADDR);

// ==========================================
// 3. STATE VARIABLES
// ==========================================
int currentThrottle = 1000;   // ESC Throttle in microseconds (1000 = idle, 2000 = max)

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

const unsigned long TELEMETRY_INTERVAL = 100; // 10Hz transmission (100ms)
const unsigned long LCD_INTERVAL = 250;       // 4Hz refresh (250ms)

// Serial buffer
const int SERIAL_BUF_SIZE = 64;
char serialBuf[SERIAL_BUF_SIZE];
int serialIdx = 0;

// ==========================================
// 4. PERSISTENT STORAGE (EEPROM) FUNCTION UTILITIES
// ==========================================
const byte EEPROM_MAGIC_BYTE = 0xBD; // Marks valid calibration data in EEPROM
const int EEPROM_MAGIC_ADDR = 0;
const int EEPROM_CAL_ADDR = 1;

void saveCalibration(float factor) {
  EEPROM.write(EEPROM_MAGIC_ADDR, EEPROM_MAGIC_BYTE);
  EEPROM.put(EEPROM_CAL_ADDR, factor);
}

void loadCalibration() {
  byte magic = EEPROM.read(EEPROM_MAGIC_ADDR);
  if (magic == EEPROM_MAGIC_BYTE) {
    float factor;
    EEPROM.get(EEPROM_CAL_ADDR, factor);
    scale.set_scale(factor);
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
  serializeJson(doc, Serial);
  Serial.println();
}

void sendError(const char* errMsg) {
  JsonDocument doc;
  doc["type"] = "error";
  doc["msg"] = errMsg;
  serializeJson(doc, Serial);
  Serial.println();
}

// ==========================================
// 6. CONTROL OPERATIONS
// ==========================================
void emergencyKill() {
  isSweepRunning = false;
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
  currentThrottle = start;
  esc.writeMicroseconds(currentThrottle);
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
      currentThrottle += sweepStep;
      if (currentThrottle > sweepEnd) {
        // Ramped up fully, wrap up sweep
        isSweepRunning = false;
        currentThrottle = 1000;
        esc.writeMicroseconds(currentThrottle);
        sendStatus("IDLE", "Sweep completed successfully");
        lcd.clear();
        lcd.print("Sweep Completed");
        lcd.setCursor(0, 1);
        lcd.print("Motor Safed");
      }
    } else {
      currentThrottle -= sweepStep;
      if (currentThrottle < sweepEnd) {
        // Ramped down fully, wrap up sweep
        isSweepRunning = false;
        currentThrottle = 1000;
        esc.writeMicroseconds(currentThrottle);
        sendStatus("IDLE", "Sweep completed successfully");
        lcd.clear();
        lcd.print("Sweep Completed");
        lcd.setCursor(0, 1);
        lcd.print("Motor Safed");
      }
    }
    
    if (isSweepRunning) {
      esc.writeMicroseconds(currentThrottle);
    }
  }
}

void processCommand(char* cmd) {
  // Commands parsed:
  // T<val> (e.g. T1250) -> Sets manual throttle (1000 to 2000)
  // S,<start>,<end>,<step>,<duration> (e.g. S,1000,1800,50,1000) -> Starts sweep
  // TARE -> Tares the load cell scale
  // CAL,<weight> (e.g. CAL,500) -> Calibrates with known weight in grams
  
  if (cmd[0] == 'T' || cmd[0] == 't') {
    if (isSweepRunning) {
      sendError("Command rejected: Sweep is currently running");
      return;
    }
    int val = atoi(cmd + 1);
    if (val >= 1000 && val <= 2000) {
      currentThrottle = val;
      esc.writeMicroseconds(currentThrottle);
      sendStatus("IDLE", "Manual throttle updated");
    } else {
      sendError("Error: Throttle must be between 1000 and 2000 us");
    }
  }
  else if (cmd[0] == 'S' || cmd[0] == 's') {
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
  }
  else if (strcmp(cmd, "TARE") == 0 || strcmp(cmd, "tare") == 0) {
    scale.tare();
    sendStatus("TARED", "Load cell zero offset set");
  }
  else if (strncmp(cmd, "CAL,", 4) == 0 || strncmp(cmd, "cal,", 4) == 0) {
    float knownWeight = atof(cmd + 4);
    if (knownWeight > 0.1) {
      double rawVal = scale.get_value(10); // Average of 10 raw scale offset-corrected values
      float calFactor = rawVal / knownWeight;
      
      if (abs(calFactor) > 0.001) {
        scale.set_scale(calFactor);
        saveCalibration(calFactor);
        sendStatus("CALIBRATED", "Calibration factor successfully saved to EEPROM");
      } else {
        sendError("Error: Calibration failed (raw reading is zero)");
      }
    } else {
      sendError("Error: Invalid weight for calibration");
    }
  } else {
    sendError("Error: Unknown command");
  }
}

// ==========================================
// 7. DATA ACQUISITION & TELEMETRY STREAM
// ==========================================
void sendTelemetry() {
  float busVoltage = INA.getBusVoltage();
  float current_A = INA.getCurrent();
  float power_W = INA.getPower();
  float thrust_g = scale.get_units(2); // Short average (2 readings) for speed
  
  if (thrust_g < 0) thrust_g = 0;
  if (current_A < 0) current_A = 0;
  if (power_W < 0) power_W = 0;
  
  float efficiency = 0.0;
  if (power_W > 0.1) {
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
  
  serializeJson(doc, Serial);
  Serial.println();
}

void updateLCD() {
  float busVoltage = INA.getBusVoltage();
  float current_A = INA.getCurrent();
  float thrust_g = scale.get_units(1); // Single reading for maximum speed
  
  if (thrust_g < 0) thrust_g = 0;
  if (current_A < 0) current_A = 0;
  
  int throttle_pct = map(currentThrottle, 1000, 2000, 0, 100);
  
  // Line 1: Throttle & Voltage
  lcd.setCursor(0, 0);
  lcd.print("T:");
  if (throttle_pct < 100) lcd.print(" ");
  if (throttle_pct < 10) lcd.print(" ");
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

// ==========================================
// 8. SYSTEM INITIALIZATION & LOOP
// ==========================================
void setup() {
  Serial.begin(115200);
  Wire.begin();
  
  // 1. Initialize LCD
  lcd.init();
  lcd.backlight();
  lcd.setCursor(0, 0);
  lcd.print("Team Aviators");
  lcd.setCursor(0, 1);
  lcd.print("Initializing...");
  
  // 2. Initialize INA226 Power Monitor
  if (!INA.begin()) {
    sendError("Hardware error: INA226 not found");
  } else {
    // 0.0015 Ohm Shunt (e.g. 50A/75mV Shunt), 50.0 Amps maximum scale
    INA.setMaxCurrentShunt(50.0, 0.0015);
  }
  
  // 3. Initialize HX711 Load Cell
  scale.begin(LOADCELL_DOUT_PIN, LOADCELL_SCK_PIN);
  loadCalibration();
  scale.tare();
  
  // 4. Secure & Arm ESC
  esc.attach(ESC_PIN, 1000, 2000);
  esc.writeMicroseconds(1000); // 0% throttle pulse
  delay(3000);                 // Wait 3 seconds for safety arming sequence to complete
  
  lcd.clear();
  lcd.print("Armed & Ready");
  sendStatus("IDLE", "System armed. Ready for connection.");
}

void loop() {
  unsigned long now = millis();
  
  // --- 1. IMMEDIATELY PARSE SERIAL INTERFACE ---
  while (Serial.available() > 0) {
    char c = Serial.read();
    
    // IMMEDIATE KILLS (Triggers under 1 millisecond without waiting for newline)
    if (c == 'X' || c == 'x' || c == ' ') {
      emergencyKill();
      serialIdx = 0;
      break;
    }
    
    if (c == '\n' || c == '\r') {
      if (serialIdx > 0) {
        serialBuf[serialIdx] = '\0';
        processCommand(serialBuf);
        serialIdx = 0;
      }
    } else {
      if (serialIdx < SERIAL_BUF_SIZE - 1) {
        serialBuf[serialIdx++] = c;
      }
    }
  }
  
  // --- 2. RUN AUTO SWEEP PROGRESSION ---
  updateSweep();
  
  // --- 3. STREAM TELEMETRY DATA PACKETS (10Hz) ---
  if (now - lastTelemetryTime >= TELEMETRY_INTERVAL) {
    lastTelemetryTime = now;
    sendTelemetry();
  }
  
  // --- 4. REFRESH ON-BOARD LCD DISPLAY (4Hz) ---
  if (!isSweepRunning) { // Avoid splitting I2C time slice during high-stress tests
    if (now - lastLCDTime >= LCD_INTERVAL) {
      lastLCDTime = now;
      updateLCD();
    }
  }
}
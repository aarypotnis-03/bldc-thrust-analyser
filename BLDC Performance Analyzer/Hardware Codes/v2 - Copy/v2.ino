#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <HX711.h>
#include <INA226_WE.h>
#include <Servo.h>

// --- Pin Definitions ---
#define ESC_PIN 9
#define LOADCELL_DOUT_PIN 4
#define LOADCELL_SCK_PIN 5

// --- Object Instantiation ---
Servo esc;
HX711 scale;
LiquidCrystal_I2C lcd(0x27, 16, 2); 
INA226_WE ina226(0x40);

// --- Configuration Variables ---
const float CALIBRATION_FACTOR = -7050.0; // REPLACE WITH YOURS
const int MIN_THROTTLE = 1000;
const int MAX_THROTTLE = 2000;
const int THROTTLE_STEP = 50;   

// --- State Machine Variables ---
unsigned long lastReadTime = 0;
unsigned long lastStepTime = 0;
const int READ_INTERVAL = 100;    // 10Hz Telemetry Stream
const int STEP_INTERVAL = 1000;   // 1 sec per step

bool isSweeping = false;
int currentThrottle = MIN_THROTTLE;

void setup() {
  Serial.begin(115200);
  Wire.begin();
  
  lcd.init();
  lcd.backlight();
  lcd.print("System Boot...");

  if(!ina226.init()){
    Serial.println("Error: INA226 missing!");
    while(1);
  }
  // Using the updated syntax you provided earlier
  ina226.setResistorRange(0.0015, 50.0);
  ina226.setAverage(INA226_AVERAGE_16); 

  scale.begin(LOADCELL_DOUT_PIN, LOADCELL_SCK_PIN);
  scale.set_scale(CALIBRATION_FACTOR);
  scale.tare();

  esc.attach(ESC_PIN, 1000, 2000);
  esc.writeMicroseconds(1000);
  delay(3000); 
  
  lcd.clear();
  lcd.print("V3 Telemetry Rdy");
}

void loop() {
  unsigned long currentMillis = millis();

  // 1. Command Listener
  if (Serial.available() > 0) {
    char cmd = Serial.read();
    if (cmd == 'S' || cmd == 's') {
      isSweeping = true;
      currentThrottle = MIN_THROTTLE;
      lastStepTime = currentMillis;
    } 
    else if (cmd == 'X' || cmd == 'x') { 
      isSweeping = false;
      currentThrottle = MIN_THROTTLE;
      esc.writeMicroseconds(currentThrottle);
    }
  }

  // 2. Sweep Logic
  if (isSweeping) {
    if (currentMillis - lastStepTime >= STEP_INTERVAL) {
      lastStepTime = currentMillis;
      currentThrottle += THROTTLE_STEP;
      if (currentThrottle > MAX_THROTTLE) {
        isSweeping = false;
        currentThrottle = MIN_THROTTLE;
      }
      esc.writeMicroseconds(currentThrottle);
    }
  }

  // 3. 10Hz Telemetry Broadcast
  if (currentMillis - lastReadTime >= READ_INTERVAL) {
    lastReadTime = currentMillis;
    broadcastTelemetry();
  }
}

void broadcastTelemetry() {
  float busVoltage = ina226.getBusVoltage_V();
  float current_A  = ina226.getCurrent_A();
  float thrust_g   = scale.get_units(2); 
  
  // Floor negative noise to zero
  if (thrust_g < 0) thrust_g = 0; 
  if (current_A < 0) current_A = 0;

  float power_W = busVoltage * current_A;
  
  // Prevent Divide-by-Zero errors crossing the serial port
  float efficiency = 0.0;
  if (power_W > 1.0) { 
    efficiency = thrust_g / power_W;
  }

  // STRICT 6-VARIABLE CSV OUTPUT
  Serial.print(currentThrottle); Serial.print(",");
  Serial.print(busVoltage);      Serial.print(",");
  Serial.print(current_A);       Serial.print(",");
  Serial.print(power_W);         Serial.print(",");
  Serial.print(thrust_g);        Serial.print(",");
  Serial.println(efficiency);

  // LCD Update
  int throttle_pct = map(currentThrottle, 1000, 2000, 0, 100);
  lcd.setCursor(0, 0);
  lcd.print("T:"); 
  if(throttle_pct < 10) lcd.print(" "); 
  if(throttle_pct < 100) lcd.print(" "); 
  lcd.print(throttle_pct); lcd.print("% ");
  lcd.print("V:"); lcd.print(busVoltage, 1); lcd.print("V ");

  lcd.setCursor(0, 1);
  lcd.print((int)thrust_g); lcd.print("g  ");
  lcd.print((int)current_A); lcd.print("A    "); 
}
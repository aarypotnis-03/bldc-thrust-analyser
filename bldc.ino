#include <Servo.h>

Servo esc;

int escPin = 9;

// Adjust this if motor doesn’t spin
int lowThrottle = 1100;  

void setup() {
  esc.attach(escPin);

  // -------- ESC ARMING --------
  esc.writeMicroseconds(1000);   // minimum throttle
  delay(4000);                  // wait for ESC beeps (important)

  // -------- MOTOR START (LOW SPEED) --------
  esc.writeMicroseconds(lowThrottle);
  delay(10000);                 // run for 10 seconds

  // -------- STOP MOTOR --------
  esc.writeMicroseconds(1000);
}

void loop() {
  // Runs only once per reset
}
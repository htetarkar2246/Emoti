#include <SoftwareSerial.h>

int RX = 2;
int TX = 4;
SoftwareSerial bluetooth(TX, RX); 

// Motor Pins (DO NOT CHANGE)
int Back_Right_Forward = 8;
int Back_Right_Backward = 9;
int Back_Left_Forward = 11;
int Back_Left_Backward = 10;
int Front_Left_Forward = 6;
int Front_Left_Backward = 7;
int Front_Right_Forward = 3;
int Front_Right_Backward = 5;

int speed_value = 150;

// Lights
int headlightL = 12;
int headlightR = 13;

// Brake lights 
int brakeLightL = A0;
int brakeLightR = A1;

int reverseLightL = A3;
int reverseLightR = A4;

// Optional horn pin
int hornPin = A2;

bool headlightsAreOn = false; 

void setup() {
  Serial.begin(9600);      
  bluetooth.begin(9600);

  // Motor Pins
  pinMode(Back_Right_Forward, OUTPUT);
  pinMode(Back_Right_Backward, OUTPUT);
  pinMode(Back_Left_Forward, OUTPUT);
  pinMode(Back_Left_Backward, OUTPUT);
  pinMode(Front_Right_Forward, OUTPUT);
  pinMode(Front_Right_Backward, OUTPUT);
  pinMode(Front_Left_Forward, OUTPUT);
  pinMode(Front_Left_Backward, OUTPUT);

  // Lights
  pinMode(headlightL, OUTPUT);
  pinMode(headlightR, OUTPUT);
  pinMode(brakeLightL, OUTPUT);
  pinMode(brakeLightR, OUTPUT);
  pinMode(reverseLightL, OUTPUT);
  pinMode(reverseLightR, OUTPUT);
  // Horn
  pinMode(hornPin, OUTPUT);
}

void stopMotors() {
  digitalWrite(Back_Right_Forward, LOW);
  digitalWrite(Back_Right_Backward, LOW);
  digitalWrite(Back_Left_Forward, LOW);
  digitalWrite(Back_Left_Backward, LOW);
  digitalWrite(Front_Right_Forward, LOW);
  digitalWrite(Front_Right_Backward, LOW);
  digitalWrite(Front_Left_Forward, LOW);
  digitalWrite(Front_Left_Backward, LOW);

  brakeLightEffect();  
}

void brakeLightEffect() {
  for (int i = 50; i <= 255; i += 20) {
    analogWrite(brakeLightL, i);
    analogWrite(brakeLightR, i);
    delay(20);
  }
  delay(200);
  clearBrakeLights();  
}

void turnLeft() {
  stopMotors();
  analogWrite(Back_Left_Backward, speed_value);
  analogWrite(Front_Left_Backward, speed_value);
  analogWrite(Back_Right_Forward, speed_value);
  analogWrite(Front_Right_Forward, speed_value);  
  reverseLightsOff();
}

void turnRight() {
  stopMotors();
  analogWrite(Back_Right_Backward, speed_value);
  analogWrite(Front_Right_Backward, speed_value);
  analogWrite(Back_Left_Forward, speed_value);
  analogWrite(Front_Left_Forward, speed_value);
  reverseLightsOff();
}

void moveForward() {
  stopMotors();
  analogWrite(Back_Right_Forward, speed_value);
  analogWrite(Back_Left_Forward, speed_value);
  analogWrite(Front_Right_Forward, speed_value);
  analogWrite(Front_Left_Forward, speed_value);
  clearBrakeLights();  
  reverseLightsOff();
}

void moveBackward() {
  stopMotors();
  analogWrite(Back_Right_Backward, speed_value);
  analogWrite(Back_Left_Backward, speed_value);
  analogWrite(Front_Right_Backward, speed_value);
  analogWrite(Front_Left_Backward, speed_value);
  clearBrakeLights();
  reverseLightsOn();
}

void headLightsOn() {
  digitalWrite(headlightL, HIGH);
  digitalWrite(headlightR, HIGH);
  headlightsAreOn = true;  
  analogWrite(brakeLightL, 50);  
  analogWrite(brakeLightR, 50);
}

void moveForwardLeft() {
  stopMotors();
  analogWrite(Back_Right_Forward, speed_value);
  analogWrite(Front_Right_Forward, speed_value);
  analogWrite(Back_Left_Forward, speed_value / 2);
  analogWrite(Front_Left_Forward, speed_value / 2);
  clearBrakeLights();
  reverseLightsOff();
}

void moveForwardRight() {
  stopMotors();
  analogWrite(Back_Left_Forward, speed_value);
  analogWrite(Front_Left_Forward, speed_value);
  analogWrite(Back_Right_Forward, speed_value / 2);
  analogWrite(Front_Right_Forward, speed_value / 2);
  clearBrakeLights();
  reverseLightsOff();
}

void moveBackwardLeft() {
  stopMotors();
  analogWrite(Back_Right_Backward, speed_value);
  analogWrite(Front_Right_Backward, speed_value);
  analogWrite(Back_Left_Backward, speed_value / 2);
  analogWrite(Front_Left_Backward, speed_value / 2);
  clearBrakeLights();
  reverseLightsOn();
}

void moveBackwardRight() {
  stopMotors();
  analogWrite(Back_Left_Backward, speed_value);
  analogWrite(Front_Left_Backward, speed_value);
  analogWrite(Back_Right_Backward, speed_value / 2);
  analogWrite(Front_Right_Backward, speed_value / 2);
  clearBrakeLights();
  reverseLightsOn();
}

void headLightsOff() {
  digitalWrite(headlightL, LOW);
  digitalWrite(headlightR, LOW);
  headlightsAreOn = false; 
  analogWrite(brakeLightL, 0);    
  analogWrite(brakeLightR, 0);
}

// void honkHorn() {
//   for (int i = 0; i < 2; i++) {
//     tone(hornPin, 700);  
//     delay(200);          
//     noTone(hornPin);     
//     delay(100);          
//   }
// }

void honkHorn() {
  for (int i = 0; i < 2; i++) {
    for (int freq = 600; freq <= 1000; freq += 50) {
      tone(hornPin, freq);
      delay(20);
    }
    for (int freq = 1000; freq >= 600; freq -= 50) {
      tone(hornPin, freq);
      delay(20);
    }
    noTone(hornPin);
    delay(100);
  }
}

void clearBrakeLights() {
  if (headlightsAreOn) {
    analogWrite(brakeLightL, 50); 
    analogWrite(brakeLightR, 50);
  } else {
    analogWrite(brakeLightL, 0);
    analogWrite(brakeLightR, 0);
  }
}

void reverseLightsOn() {
  digitalWrite(reverseLightL, HIGH);
  digitalWrite(reverseLightR, HIGH);
}

void reverseLightsOff() {
  digitalWrite(reverseLightL, LOW);
  digitalWrite(reverseLightR, LOW);
}

void SetSpeed(int s) {
  speed_value = s;
}

void loop() {
  if (bluetooth.available()) {
    char data = bluetooth.read();
    Serial.println(data);  

    switch (data) {
      case 'R': turnRight(); break;
      case 'L': turnLeft(); break;
      case 'F': moveForward(); break;
      case 'B': moveBackward(); break;
      case 'G': moveForwardLeft(); break;
      case 'H': moveForwardRight(); break;
      case 'I': moveBackwardLeft(); break;
      case 'J': moveBackwardRight(); break;
      case 'S': stopMotors(); break;  
      case 'X': headLightsOn(); break;
      case 'x': headLightsOff(); break;
      case 'Y': honkHorn(); break;
      case '1': SetSpeed(100); break; 
      case '2': SetSpeed(125); break; 
      case '3': SetSpeed(150); break; 
      case '4': SetSpeed(175); break; 
      case '5': SetSpeed(200); break; 
      case '6': SetSpeed(220); break; 
      case '7': SetSpeed(230); break; 
      case '8': SetSpeed(240); break; 
      case '9': SetSpeed(255); break;
    }
  }

  if (Serial.available()) {
    char data = Serial.read();
    bluetooth.print(data); 
  }
}

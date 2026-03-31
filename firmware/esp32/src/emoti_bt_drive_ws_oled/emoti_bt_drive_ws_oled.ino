// #include <Arduino.h>
// #include <Wire.h>
// #include <Adafruit_GFX.h>
// #include <Adafruit_SSD1306.h>
// #include <math.h>

// // --- Configuration ---
// #define SCREEN_WIDTH 128
// #define SCREEN_HEIGHT 64
// #define OLED_RESET -1
// #define SDA_L 21
// #define SCL_L 18
// #define SDA_R 23
// #define SCL_R 22

// // --- Global Objects ---
// Adafruit_SSD1306 leftEye(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, OLED_RESET);
// Adafruit_SSD1306 rightEye(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire1, OLED_RESET);

// // --- Animation State ---
// struct EyeCoords { float w, h, y, brow, gazeX, gazeY; };
// const EyeCoords DNA_NEUTRAL = {44, 42, 12, 0, 0, 0};
// enum Emotion { EMO_NEUTRAL, EMO_HAPPY, EMO_SAD, EMO_ANGRY, EMO_SURPRISED };

// Emotion currentEmotion = EMO_NEUTRAL;
// EyeCoords current, target;
// unsigned long lastUpdate, nextSaccade, nextBlink, emotionTimer;
// int blinkStep = 0; 
// bool isReacting = false;

// // --- EMO Style Curved Eye ---
// void drawArcEye(Adafruit_SSD1306 &d, int xCenter, int yCenter, int radius, int thickness) {
//     for (int t = 0; t < thickness; t++) {
//         int r = radius - t;
//         for (float i = 210; i <= 330; i += 2) { 
//             float rad = i * DEG_TO_RAD;
//             float nextRad = (i + 2) * DEG_TO_RAD;
//             int x1 = xCenter + cos(rad) * r;
//             int y1 = yCenter - sin(rad) * r + 15; 
//             int x2 = xCenter + cos(nextRad) * r;
//             int y2 = yCenter - sin(nextRad) * r + 15;
//             d.drawLine(x1, y1, x2, y2, SSD1306_WHITE);
//         }
//     }
// }

// void processCommand(String msg) {
//     msg.trim();
//     msg.toLowerCase();
    
//     // Reset reaction timer for any valid command
//     isReacting = true;
//     emotionTimer = millis();

//     if (msg == "happy") { 
//         currentEmotion = EMO_HAPPY; 
//         target = {50, 20, 25, 0, 0, 0}; 
//     } 
//     else if (msg == "sad") { 
//         currentEmotion = EMO_SAD; 
//         target = {46, 18, 32, 0, 0, 5}; 
//     } 
//     else if (msg == "angry") { 
//         currentEmotion = EMO_ANGRY; 
//         target = {48, 28, 16, 12, 0, 8}; 
//     } 
//     else if (msg == "surprised") { 
//         currentEmotion = EMO_SURPRISED; 
//         target = {34, 58, 4, 0, 0, 0}; 
//     } 
//     else if (msg == "lookleft") { 
//         target.gazeX = -25; target.gazeY = 0; 
//     }
//     else if (msg == "lookright") { 
//         target.gazeX = 25; target.gazeY = 0; 
//     }
//     else if (msg == "center" || msg == "neutral") { 
//         currentEmotion = EMO_NEUTRAL; 
//         target = DNA_NEUTRAL; 
//         isReacting = false; 
//     }
    
//     Serial.print("Executing: "); Serial.println(msg);
// }

// void updateAnimations() {
//     float lerpS = 0.22;
    
//     // Decay: Return to neutral after 5 seconds
//     if (isReacting && (millis() - emotionTimer > 5000)) {
//         currentEmotion = EMO_NEUTRAL;
//         target = DNA_NEUTRAL;
//         isReacting = false;
//     }

//     // Morphing
//     current.w += (target.w - current.w) * lerpS;
//     current.h += (target.h - current.h) * lerpS;
//     current.y += (target.y - current.y) * lerpS;
//     current.brow += (target.brow - current.brow) * lerpS;

//     // Idle Saccades
//     if (!isReacting && millis() > nextSaccade) {
//         target.gazeX = random(-12, 13);
//         target.gazeY = random(-5, 6);
//         nextSaccade = millis() + random(800, 2500);
//     }
//     current.gazeX += (target.gazeX - current.gazeX) * 0.3;
//     current.gazeY += (target.gazeY - current.gazeY) * 0.3;

//     // Blink Logic (Disabled for Happy/Sad to preserve the look)
//     if (currentEmotion != EMO_HAPPY && currentEmotion != EMO_SAD && millis() > nextBlink && blinkStep == 0) {
//         blinkStep = 1;
//     }
//     if (blinkStep > 0) {
//         blinkStep += 25;
//         if (blinkStep >= 200) { 
//             blinkStep = 0; 
//             nextBlink = millis() + random(3000, 9000); 
//         }
//     }
// }

// void render() {
//     leftEye.clearDisplay(); 
//     rightEye.clearDisplay();
    
//     int xCenter = (SCREEN_WIDTH / 2) + current.gazeX;
    
//     for(int i=0; i<2; i++) {
//         Adafruit_SSD1306 &d = (i==0) ? leftEye : rightEye;
        
//         if (currentEmotion == EMO_HAPPY) {
//             drawArcEye(d, xCenter, current.y + current.gazeY, 24, 7); 
//         } else {
//             float bFactor = (blinkStep <= 100) ? blinkStep : 200 - blinkStep;
//             float h = map(bFactor, 0, 100, current.h, 2);
//             float y = current.y + current.gazeY + (current.h - h) / 2;
//             float x = xCenter - (current.w / 2);
            
//             d.fillRoundRect(x, y, current.w, h, 8, SSD1306_WHITE);
            
//             if (currentEmotion == EMO_ANGRY && h > 10) {
//                 if (i==0) d.fillTriangle(x-5, y-2, x+current.w+5, y-2, x+current.w+5, y+current.brow, SSD1306_BLACK);
//                 else d.fillTriangle(x-5, y-2, x+current.w+5, y-2, x-5, y+current.brow, SSD1306_BLACK);
//             }
//             if (currentEmotion == EMO_SAD) {
//                 d.fillRect(x, y, current.w, 5, SSD1306_BLACK);
//                 d.drawLine(x, y+5, x+current.w, y+5, SSD1306_WHITE);
//             }
//         }
//     }
//     leftEye.display(); 
//     rightEye.display();
// }

// void setup() {
//     Serial.begin(115200);
    
//     // Initialize Dual I2C
//     Wire.begin(SDA_L, SCL_L); 
//     Wire1.begin(SDA_R, SCL_R);
//     Wire.setClock(400000); 
//     Wire1.setClock(400000);
    
//     leftEye.begin(SSD1306_SWITCHCAPVCC, 0x3C);
//     rightEye.begin(SSD1306_SWITCHCAPVCC, 0x3C);

//     current = target = DNA_NEUTRAL;
    
//     Serial.println("\n--- EMO Robot Eyes Ready ---");
//     Serial.println("Type one of these commands:");
//     Serial.println("> happy, sad, angry, surprised, neutral");
//     Serial.println("> lookleft, lookright, center");
// }

// void loop() {
//     if (Serial.available()) {
//         String msg = Serial.readStringUntil('\n');
//         processCommand(msg);
//     }

//     if (millis() - lastUpdate >= 20) {
//         lastUpdate = millis();
//         updateAnimations();
//         render();
//     }
// }



#include <Arduino.h>
#include <Wire.h>
#include <BluetoothSerial.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <WiFiClient.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <math.h>

// =========================
// WiFi + API CONFIG
// =========================
const char WIFI_SSID[] = "Freddy";
const char WIFI_PASS[] = "wifipsw@#$&";

const char API_BASE_URL[] = "http://192.168.1.4:8000";
const char ROBOT_ID[] = "robot-1";
const char ROBOT_TOKEN[] = "my-robot-token-123";
const char BLUETOOTH_DEVICE_NAME[] = "EmotiDrive";

unsigned long lastApiPoll = 0;
const unsigned long API_POLL_INTERVAL = 1500;

String lastSeenCommandId = "";
String lastReceivedCommand = "none";
bool wifiScanPrinted = false;
char commandUrl[256];
char responseBody[512];

// =========================
// OLED CONFIG
// =========================
#define SCREEN_WIDTH 128
#define SCREEN_HEIGHT 64
#define OLED_RESET -1

#define SDA_L 21
#define SCL_L 18
#define SDA_R 23
#define SCL_R 22

// =========================
// DRIVING CONFIG
// Update these to match your motor driver wiring.
// Avoid GPIO 6-11 on ESP32; those are tied to onboard flash.
// =========================
#define BACK_RIGHT_FORWARD_PIN 25
#define BACK_RIGHT_BACKWARD_PIN 26
#define BACK_LEFT_FORWARD_PIN 27
#define BACK_LEFT_BACKWARD_PIN 14
#define FRONT_LEFT_FORWARD_PIN 32
#define FRONT_LEFT_BACKWARD_PIN 33
#define FRONT_RIGHT_FORWARD_PIN 16
#define FRONT_RIGHT_BACKWARD_PIN 17

#define HEADLIGHT_LEFT_PIN 4
#define HEADLIGHT_RIGHT_PIN 5
#define BRAKE_LIGHT_LEFT_PIN 12
#define BRAKE_LIGHT_RIGHT_PIN 13
#define REVERSE_LIGHT_LEFT_PIN 15
#define REVERSE_LIGHT_RIGHT_PIN 19
#define HORN_PIN 2

// =========================
// GLOBAL OBJECTS
// =========================
Adafruit_SSD1306 leftEye(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, OLED_RESET);
Adafruit_SSD1306 rightEye(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire1, OLED_RESET);
BluetoothSerial bluetooth;

// =========================
// ANIMATION STATE
// =========================
struct EyeCoords {
  float w, h, y, brow, gazeX, gazeY;
};

const EyeCoords DNA_NEUTRAL = {44, 42, 12, 0, 0, 0};

enum Emotion {
  EMO_NEUTRAL,
  EMO_HAPPY,
  EMO_SAD,
  EMO_ANGRY,
  EMO_SURPRISED
};

Emotion currentEmotion = EMO_NEUTRAL;
EyeCoords current, target;

unsigned long lastUpdate = 0;
unsigned long nextSaccade = 0;
unsigned long nextBlink = 0;
unsigned long emotionTimer = 0;

int blinkStep = 0;
bool isReacting = false;
bool headlightsAreOn = false;
int speedValue = 150;

// =========================
// HELPERS
// =========================
String normalizeCommand(String msg) {
  msg.trim();
  msg.toLowerCase();
  return msg;
}

const char* wifiStatusToString(wl_status_t status) {
  switch (status) {
    case WL_IDLE_STATUS: return "IDLE";
    case WL_NO_SSID_AVAIL: return "NO_SSID";
    case WL_SCAN_COMPLETED: return "SCAN_DONE";
    case WL_CONNECTED: return "CONNECTED";
    case WL_CONNECT_FAILED: return "CONNECT_FAILED";
    case WL_CONNECTION_LOST: return "CONNECTION_LOST";
    case WL_DISCONNECTED: return "DISCONNECTED";
    default: return "UNKNOWN";
  }
}

bool isValidCommand(const String& cmd) {
  return (
    cmd == "happy" ||
    cmd == "sad" ||
    cmd == "angry" ||
    cmd == "surprised" ||
    cmd == "neutral" ||
    cmd == "center" ||
    cmd == "lookleft" ||
    cmd == "lookright" ||
    cmd == "none"
  );
}

void initDrivingPins() {
  pinMode(BACK_RIGHT_FORWARD_PIN, OUTPUT);
  pinMode(BACK_RIGHT_BACKWARD_PIN, OUTPUT);
  pinMode(BACK_LEFT_FORWARD_PIN, OUTPUT);
  pinMode(BACK_LEFT_BACKWARD_PIN, OUTPUT);
  pinMode(FRONT_LEFT_FORWARD_PIN, OUTPUT);
  pinMode(FRONT_LEFT_BACKWARD_PIN, OUTPUT);
  pinMode(FRONT_RIGHT_FORWARD_PIN, OUTPUT);
  pinMode(FRONT_RIGHT_BACKWARD_PIN, OUTPUT);

  pinMode(HEADLIGHT_LEFT_PIN, OUTPUT);
  pinMode(HEADLIGHT_RIGHT_PIN, OUTPUT);
  pinMode(BRAKE_LIGHT_LEFT_PIN, OUTPUT);
  pinMode(BRAKE_LIGHT_RIGHT_PIN, OUTPUT);
  pinMode(REVERSE_LIGHT_LEFT_PIN, OUTPUT);
  pinMode(REVERSE_LIGHT_RIGHT_PIN, OUTPUT);
  pinMode(HORN_PIN, OUTPUT);
}

void setMotorOutputs(
  int brForward,
  int brBackward,
  int blForward,
  int blBackward,
  int flForward,
  int flBackward,
  int frForward,
  int frBackward
) {
  analogWrite(BACK_RIGHT_FORWARD_PIN, brForward);
  analogWrite(BACK_RIGHT_BACKWARD_PIN, brBackward);
  analogWrite(BACK_LEFT_FORWARD_PIN, blForward);
  analogWrite(BACK_LEFT_BACKWARD_PIN, blBackward);
  analogWrite(FRONT_LEFT_FORWARD_PIN, flForward);
  analogWrite(FRONT_LEFT_BACKWARD_PIN, flBackward);
  analogWrite(FRONT_RIGHT_FORWARD_PIN, frForward);
  analogWrite(FRONT_RIGHT_BACKWARD_PIN, frBackward);
}

void applyBrakeLightIdle() {
  analogWrite(BRAKE_LIGHT_LEFT_PIN, headlightsAreOn ? 50 : 0);
  analogWrite(BRAKE_LIGHT_RIGHT_PIN, headlightsAreOn ? 50 : 0);
}

void reverseLightsOn() {
  digitalWrite(REVERSE_LIGHT_LEFT_PIN, HIGH);
  digitalWrite(REVERSE_LIGHT_RIGHT_PIN, HIGH);
}

void reverseLightsOff() {
  digitalWrite(REVERSE_LIGHT_LEFT_PIN, LOW);
  digitalWrite(REVERSE_LIGHT_RIGHT_PIN, LOW);
}

void brakeLightEffect() {
  analogWrite(BRAKE_LIGHT_LEFT_PIN, 255);
  analogWrite(BRAKE_LIGHT_RIGHT_PIN, 255);
  delay(40);
  applyBrakeLightIdle();
}

void stopMotors(bool animateBrake = true) {
  setMotorOutputs(0, 0, 0, 0, 0, 0, 0, 0);
  reverseLightsOff();
  if (animateBrake) {
    brakeLightEffect();
  } else {
    applyBrakeLightIdle();
  }
}

void moveForward() {
  stopMotors(false);
  setMotorOutputs(speedValue, 0, speedValue, 0, speedValue, 0, speedValue, 0);
  reverseLightsOff();
}

void moveBackward() {
  stopMotors(false);
  setMotorOutputs(0, speedValue, 0, speedValue, 0, speedValue, 0, speedValue);
  reverseLightsOn();
}

void turnLeft() {
  stopMotors(false);
  setMotorOutputs(speedValue, 0, 0, speedValue, 0, speedValue, speedValue, 0);
  reverseLightsOff();
}

void turnRight() {
  stopMotors(false);
  setMotorOutputs(0, speedValue, speedValue, 0, speedValue, 0, 0, speedValue);
  reverseLightsOff();
}

void moveForwardLeft() {
  stopMotors(false);
  setMotorOutputs(speedValue, 0, speedValue / 2, 0, speedValue / 2, 0, speedValue, 0);
  reverseLightsOff();
}

void moveForwardRight() {
  stopMotors(false);
  setMotorOutputs(speedValue / 2, 0, speedValue, 0, speedValue, 0, speedValue / 2, 0);
  reverseLightsOff();
}

void moveBackwardLeft() {
  stopMotors(false);
  setMotorOutputs(0, speedValue, 0, speedValue / 2, 0, speedValue / 2, 0, speedValue);
  reverseLightsOn();
}

void moveBackwardRight() {
  stopMotors(false);
  setMotorOutputs(0, speedValue / 2, 0, speedValue, 0, speedValue, 0, speedValue / 2);
  reverseLightsOn();
}

void headLightsOn() {
  digitalWrite(HEADLIGHT_LEFT_PIN, HIGH);
  digitalWrite(HEADLIGHT_RIGHT_PIN, HIGH);
  headlightsAreOn = true;
  applyBrakeLightIdle();
}

void headLightsOff() {
  digitalWrite(HEADLIGHT_LEFT_PIN, LOW);
  digitalWrite(HEADLIGHT_RIGHT_PIN, LOW);
  headlightsAreOn = false;
  applyBrakeLightIdle();
}

void honkHorn() {
  digitalWrite(HORN_PIN, HIGH);
  delay(80);
  digitalWrite(HORN_PIN, LOW);
}

void setSpeedValue(int value) {
  speedValue = value;
  Serial.print("Drive speed set to ");
  Serial.println(speedValue);
}

void handleDriveCommand(char data) {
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
    case '1': setSpeedValue(100); break;
    case '2': setSpeedValue(125); break;
    case '3': setSpeedValue(150); break;
    case '4': setSpeedValue(175); break;
    case '5': setSpeedValue(200); break;
    case '6': setSpeedValue(220); break;
    case '7': setSpeedValue(230); break;
    case '8': setSpeedValue(240); break;
    case '9': setSpeedValue(255); break;
    default: break;
  }
}

void buildCommandUrl(char* out, size_t outSize) {
  if (lastSeenCommandId.length() > 0) {
    snprintf(
      out,
      outSize,
      "%s/api/robot/command?robot_id=%s&token=%s&last_seen_id=%s",
      API_BASE_URL,
      ROBOT_ID,
      ROBOT_TOKEN,
      lastSeenCommandId.c_str()
    );
  } else {
    snprintf(
      out,
      outSize,
      "%s/api/robot/command?robot_id=%s&token=%s",
      API_BASE_URL,
      ROBOT_ID,
      ROBOT_TOKEN
    );
  }
}

void connectWiFi() {
  if (!wifiScanPrinted) {
    Serial.println("Scanning WiFi networks...");
    int networkCount = WiFi.scanNetworks();
    bool foundTarget = false;

    if (networkCount <= 0) {
      Serial.println("No networks found");
    } else {
      for (int i = 0; i < networkCount; i++) {
        String ssid = WiFi.SSID(i);
        Serial.print("  ");
        Serial.print(i + 1);
        Serial.print(". ");
        Serial.print(ssid);
        Serial.print(" RSSI=");
        Serial.println(WiFi.RSSI(i));
        if (ssid == WIFI_SSID) {
          foundTarget = true;
        }
      }
    }
    WiFi.scanDelete();

    Serial.print("Target SSID ");
    Serial.print(WIFI_SSID);
    Serial.print(foundTarget ? " found" : " not found");
    Serial.println(" in scan");
    wifiScanPrinted = true;
  }

  Serial.print("Connecting to WiFi ");
  Serial.println(WIFI_SSID);
  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
  WiFi.disconnect(true, true);
  delay(200);
  WiFi.begin(WIFI_SSID, WIFI_PASS);

  const int maxAttempts = 40;
  for (int attempt = 1; attempt <= maxAttempts; attempt++) {
    wl_status_t status = WiFi.status();
    if (status == WL_CONNECTED) {
      break;
    }
    delay(500);
    Serial.print("Attempt ");
    Serial.print(attempt);
    Serial.print("/");
    Serial.print(maxAttempts);
    Serial.print(" status=");
    Serial.print(wifiStatusToString(status));
    Serial.print(" (");
    Serial.print((int)status);
    Serial.println(")");
  }

  Serial.println();

  if (WiFi.status() == WL_CONNECTED) {
    Serial.println("WiFi connected");
    Serial.print("ESP32 IP: ");
    Serial.println(WiFi.localIP());
  } else {
    Serial.println("WiFi connection failed");
    Serial.print("Final WiFi status: ");
    Serial.print(wifiStatusToString(WiFi.status()));
    Serial.print(" (");
    Serial.print((int)WiFi.status());
    Serial.println(")");
  }
}

void ensureWiFi() {
  if (WiFi.status() == WL_CONNECTED) return;

  Serial.println("WiFi lost. Reconnecting...");
  connectWiFi();
}

bool extractJsonString(const char* json, const char* key, char* out, size_t outSize) {
  out[0] = '\0';
  char pattern[48];
  snprintf(pattern, sizeof(pattern), "\"%s\":\"", key);
  const char* start = strstr(json, pattern);
  if (!start) return false;
  start += strlen(pattern);
  const char* end = strchr(start, '"');
  if (!end) return false;

  size_t copyLen = (size_t)(end - start);
  if (copyLen >= outSize) {
    copyLen = outSize - 1;
  }
  memcpy(out, start, copyLen);
  out[copyLen] = '\0';
  return copyLen > 0;
}

bool extractPending(const char* json) {
  return strstr(json, "\"pending\":true") != nullptr;
}

// =========================
// DRAWING
// =========================
void drawArcEye(Adafruit_SSD1306 &d, int xCenter, int yCenter, int radius, int thickness) {
  for (int t = 0; t < thickness; t++) {
    int r = radius - t;
    for (float i = 210; i <= 330; i += 2) {
      float rad = i * DEG_TO_RAD;
      float nextRad = (i + 2) * DEG_TO_RAD;

      int x1 = xCenter + cos(rad) * r;
      int y1 = yCenter - sin(rad) * r + 15;
      int x2 = xCenter + cos(nextRad) * r;
      int y2 = yCenter - sin(nextRad) * r + 15;

      d.drawLine(x1, y1, x2, y2, SSD1306_WHITE);
    }
  }
}

void drawHappyEye(Adafruit_SSD1306 &d, int xCenter, int yCenter) {
  const int width = 34;
  const int thickness = 6;
  const int arcHeight = 9;
  const int startX = xCenter - (width / 2);

  for (int t = 0; t < thickness; t++) {
    int previousX = startX;
    int previousY = yCenter + arcHeight - t;

    for (int dx = 0; dx <= width; dx++) {
      float normalized = ((float)dx / (float)width) * 2.0f - 1.0f;
      int y = yCenter + (int)(normalized * normalized * arcHeight) - t;
      int x = startX + dx;
      d.drawLine(previousX, previousY, x, y, SSD1306_WHITE);
      previousX = x;
      previousY = y;
    }
  }

  d.fillCircle(xCenter - 12, yCenter + 5, 2, SSD1306_WHITE);
  d.fillCircle(xCenter + 12, yCenter + 5, 2, SSD1306_WHITE);
}

// =========================
// COMMAND HANDLING
// =========================
void processCommand(String msg) {
  msg = normalizeCommand(msg);

  if (!isValidCommand(msg)) {
    Serial.print("Invalid command ignored: ");
    Serial.println(msg);
    return;
  }

  if (msg == "none") return;

  isReacting = true;
  emotionTimer = millis();

  if (msg == "happy") {
    currentEmotion = EMO_HAPPY;
    target = {34, 16, 18, 0, 0, -1};
  } else if (msg == "sad") {
    currentEmotion = EMO_SAD;
    target = {46, 18, 32, 0, 0, 5};
  } else if (msg == "angry") {
    currentEmotion = EMO_ANGRY;
    target = {48, 28, 16, 12, 0, 8};
  } else if (msg == "surprised") {
    currentEmotion = EMO_SURPRISED;
    target = {34, 58, 4, 0, 0, 0};
  } else if (msg == "lookleft") {
    target.gazeX = -25;
    target.gazeY = 0;
  } else if (msg == "lookright") {
    target.gazeX = 25;
    target.gazeY = 0;
  } else if (msg == "center" || msg == "neutral") {
    currentEmotion = EMO_NEUTRAL;
    target = DNA_NEUTRAL;
    isReacting = false;
  }

  Serial.print("Executing command: ");
  Serial.println(msg);
}

// =========================
// API POLLING
// =========================
void pollCommandAPI() {
  if (millis() - lastApiPoll < API_POLL_INTERVAL) return;
  lastApiPoll = millis();

  ensureWiFi();
  if (WiFi.status() != WL_CONNECTED) return;

  HTTPClient http;
  WiFiClient client;
  buildCommandUrl(commandUrl, sizeof(commandUrl));

  Serial.print("Polling URL: ");
  Serial.println(commandUrl);

  if (!http.begin(client, commandUrl)) {
    Serial.println("HTTP begin failed");
    return;
  }

  http.useHTTP10(true);
  http.setTimeout(5000);
  http.addHeader("Accept", "application/json");

  int httpCode = http.GET();

  if (httpCode <= 0) {
    Serial.print("Request failed: ");
    Serial.println(http.errorToString(httpCode));
    http.end();
    return;
  }

  if (httpCode != HTTP_CODE_OK) {
    Serial.print("HTTP error code: ");
    Serial.println(httpCode);
    http.getStream().readBytes(responseBody, sizeof(responseBody) - 1);
    responseBody[sizeof(responseBody) - 1] = '\0';
    http.end();
    return;
  }

  size_t bodyLength = http.getStream().readBytes(responseBody, sizeof(responseBody) - 1);
  responseBody[bodyLength] = '\0';
  http.end();

  if (!extractPending(responseBody)) {
    return;
  }

  char commandIdBuffer[48];
  char commandBuffer[24];
  if (!extractJsonString(responseBody, "command_id", commandIdBuffer, sizeof(commandIdBuffer))) {
    Serial.println("Missing command_id in payload");
    return;
  }
  if (!extractJsonString(responseBody, "command", commandBuffer, sizeof(commandBuffer))) {
    Serial.println("Missing command in payload");
    return;
  }

  String commandId = String(commandIdBuffer);
  String command = normalizeCommand(String(commandBuffer));

  if (!isValidCommand(command)) {
    Serial.println("Invalid command payload from backend");
    return;
  }

  if (commandId == lastSeenCommandId) {
    return;
  }

  lastSeenCommandId = commandId;
  lastReceivedCommand = command;
  processCommand(command);
}

// =========================
// ANIMATION
// =========================
void updateAnimations() {
  const float lerpS = 0.22f;

  if (isReacting && (millis() - emotionTimer > 5000)) {
    currentEmotion = EMO_NEUTRAL;
    target = DNA_NEUTRAL;
    isReacting = false;
  }

  current.w += (target.w - current.w) * lerpS;
  current.h += (target.h - current.h) * lerpS;
  current.y += (target.y - current.y) * lerpS;
  current.brow += (target.brow - current.brow) * lerpS;

  if (!isReacting && millis() > nextSaccade) {
    target.gazeX = random(-12, 13);
    target.gazeY = random(-5, 6);
    nextSaccade = millis() + random(800, 2500);
  }

  current.gazeX += (target.gazeX - current.gazeX) * 0.3f;
  current.gazeY += (target.gazeY - current.gazeY) * 0.3f;

  if (currentEmotion != EMO_HAPPY &&
      currentEmotion != EMO_SAD &&
      millis() > nextBlink &&
      blinkStep == 0) {
    blinkStep = 1;
  }

  if (blinkStep > 0) {
    blinkStep += 25;
    if (blinkStep >= 200) {
      blinkStep = 0;
      nextBlink = millis() + random(3000, 9000);
    }
  }
}

void render() {
  leftEye.clearDisplay();
  rightEye.clearDisplay();

  int xCenter = (SCREEN_WIDTH / 2) + (int)current.gazeX;

  for (int i = 0; i < 2; i++) {
    Adafruit_SSD1306 &d = (i == 0) ? leftEye : rightEye;

    if (currentEmotion == EMO_HAPPY) {
      drawHappyEye(d, xCenter, (int)(current.y + current.gazeY));
    } else {
      float bFactor = (blinkStep <= 100) ? blinkStep : 200 - blinkStep;
      float h = map((int)bFactor, 0, 100, (int)current.h, 2);
      float y = current.y + current.gazeY + (current.h - h) / 2.0f;
      float x = xCenter - (current.w / 2.0f);

      d.fillRoundRect((int)x, (int)y, (int)current.w, (int)h, 8, SSD1306_WHITE);

      if (currentEmotion == EMO_ANGRY && h > 10) {
        if (i == 0) {
          d.fillTriangle((int)x - 5, (int)y - 2,
                         (int)(x + current.w + 5), (int)y - 2,
                         (int)(x + current.w + 5), (int)(y + current.brow),
                         SSD1306_BLACK);
        } else {
          d.fillTriangle((int)x - 5, (int)y - 2,
                         (int)(x + current.w + 5), (int)y - 2,
                         (int)x - 5, (int)(y + current.brow),
                         SSD1306_BLACK);
        }
      }

      if (currentEmotion == EMO_SAD) {
        d.fillRect((int)x, (int)y, (int)current.w, 5, SSD1306_BLACK);
        d.drawLine((int)x, (int)y + 5, (int)(x + current.w), (int)y + 5, SSD1306_WHITE);
      }
    }
  }

  leftEye.display();
  rightEye.display();
}

// =========================
// OLED INIT
// =========================
bool initDisplays() {
  Wire.begin(SDA_L, SCL_L);
  Wire1.begin(SDA_R, SCL_R);

  Wire.setClock(400000);
  Wire1.setClock(400000);

  bool okLeft = leftEye.begin(SSD1306_SWITCHCAPVCC, 0x3C);
  bool okRight = rightEye.begin(SSD1306_SWITCHCAPVCC, 0x3C);

  if (!okLeft || !okRight) {
    Serial.println("SSD1306 allocation/init failed");
    return false;
  }

  leftEye.clearDisplay();
  rightEye.clearDisplay();
  leftEye.display();
  rightEye.display();
  return true;
}

// =========================
// SETUP / LOOP
// =========================
void setup() {
  Serial.begin(115200);
  delay(500);

  randomSeed((uint32_t)esp_random());

  Serial.println();
  Serial.println("--- EMO Robot Eyes + Manual JSON Polling ---");

  if (!initDisplays()) {
    while (true) {
      delay(1000);
    }
  }

  current = DNA_NEUTRAL;
  target = DNA_NEUTRAL;
  currentEmotion = EMO_NEUTRAL;

  initDrivingPins();
  stopMotors(false);
  bluetooth.begin(BLUETOOTH_DEVICE_NAME);

  nextBlink = millis() + random(2000, 5000);
  nextSaccade = millis() + random(800, 2000);

  connectWiFi();

  Serial.println("Valid commands:");
  Serial.println("happy, sad, angry, surprised, neutral");
  Serial.println("lookleft, lookright, center");
  Serial.println("Drive BT commands: F B L R G H I J S X x Y 1..9");
  Serial.print("API base: ");
  Serial.println(API_BASE_URL);
  Serial.print("Bluetooth name: ");
  Serial.println(BLUETOOTH_DEVICE_NAME);
}

void loop() {
  if (bluetooth.available()) {
    char driveCmd = (char)bluetooth.read();
    Serial.print("BT drive cmd: ");
    Serial.println(driveCmd);
    handleDriveCommand(driveCmd);
  }

  if (Serial.available()) {
    String msg = Serial.readStringUntil('\n');
    msg.trim();
    if (msg.length() == 1) {
      handleDriveCommand(msg.charAt(0));
    } else {
      processCommand(msg);
    }
  }

  pollCommandAPI();

  if (millis() - lastUpdate >= 20) {
    lastUpdate = millis();
    updateAnimations();
    render();
  }
}

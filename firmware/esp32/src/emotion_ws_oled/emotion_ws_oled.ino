#include <WiFi.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <ArduinoWebsockets.h>
#include <math.h>

#define SCREEN_WIDTH 128
#define SCREEN_HEIGHT 64
#define OLED_RESET -1

// --- Hardware Mapping (Dual I2C Bus) ---
#define SDA_L 21
#define SCL_L 18
#define SDA_R 23
#define SCL_R 22
#define SCREEN_ADDR 0x3C 

Adafruit_SSD1306 leftEye(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, OLED_RESET);
Adafruit_SSD1306 rightEye(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire1, OLED_RESET);

using namespace websockets;

// --- Network / Dashboard WebSocket ---
const char* WIFI_SSID = "YOUR_WIFI_SSID";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";
const char* WS_HOST = "192.168.1.100";
const uint16_t WS_PORT = 8000;
const char* ROBOT_ID = "robot-1";
const char* ROBOT_WS_TOKEN = "change-me-robot-token";

WebsocketsClient wsClient;
bool wsConnected = false;
unsigned long nextReconnectAttempt = 0;
unsigned long lastPingAt = 0;

// --- Animation & HRI Data ---
struct EyeCoords {
  float w, h, y, brow, gazeX, gazeY;
};

const EyeCoords DNA_NEUTRAL = {44, 42, 12, 0, 0, 0};

enum Emotion { EMO_NEUTRAL, EMO_HAPPY, EMO_SAD, EMO_ANGRY, EMO_SURPRISED };
Emotion currentEmotion = EMO_NEUTRAL;

EyeCoords current, target;
unsigned long lastUpdate, nextSaccade, nextBlink, emotionTimer;
int blinkStep = 0; 
bool isReacting = false;

String extractJsonString(const String &source, const char* key) {
  String pattern = "\"" + String(key) + "\"";
  int keyPos = source.indexOf(pattern);
  if (keyPos < 0) return "";

  int colonPos = source.indexOf(':', keyPos + pattern.length());
  if (colonPos < 0) return "";

  int start = source.indexOf('"', colonPos + 1);
  if (start < 0) return "";

  int end = source.indexOf('"', start + 1);
  if (end < 0) return "";
  return source.substring(start + 1, end);
}

void ensureWiFiConnected() {
  if (WiFi.status() == WL_CONNECTED) return;

  static unsigned long lastWifiAttempt = 0;
  if (millis() - lastWifiAttempt < 5000) return;

  lastWifiAttempt = millis();
  Serial.println("Connecting to WiFi...");
  WiFi.disconnect(true, true);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
}

void handleSocketMessage(WebsocketsMessage message) {
  String data = message.data();
  String type = extractJsonString(data, "type");

  if (type == "emotion") {
    String emotion = extractJsonString(data, "emotion");
    if (emotion.length() > 0) {
      Serial.print("Emotion from dashboard: ");
      Serial.println(emotion);
      processEmotion(emotion);
    }
  }
}

void handleSocketEvent(WebsocketsEvent event, String data) {
  if (event == WebsocketsEvent::ConnectionOpened) {
    wsConnected = true;
    lastPingAt = millis();
    Serial.println("Robot websocket connected.");
    return;
  }

  if (event == WebsocketsEvent::ConnectionClosed) {
    wsConnected = false;
    nextReconnectAttempt = millis() + 3000;
    Serial.println("Robot websocket closed.");
    return;
  }

  if (event == WebsocketsEvent::GotPing) {
    Serial.println("Robot websocket ping.");
    return;
  }

  if (event == WebsocketsEvent::GotPong) {
    Serial.println("Robot websocket pong.");
    return;
  }
}

void connectRobotSocket() {
  if (WiFi.status() != WL_CONNECTED) return;
  if (wsConnected) return;
  if ((long)(millis() - nextReconnectAttempt) < 0) return;

  String url = "ws://" + String(WS_HOST) + ":" + String(WS_PORT)
    + "/robot/live?robot_id=" + String(ROBOT_ID)
    + "&token=" + String(ROBOT_WS_TOKEN);

  Serial.print("Connecting robot websocket: ");
  Serial.println(url);
  wsClient.close();
  bool connected = wsClient.connect(url);
  if (!connected) {
    nextReconnectAttempt = millis() + 3000;
    Serial.println("Robot websocket connect failed.");
  }
}

// --- Helper: Draw Arched Happy Eye (EMO Style) ---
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

void processEmotion(String msg) {
  isReacting = true;
  emotionTimer = millis();
  
  if (msg == "happy") {
    currentEmotion = EMO_HAPPY;
    target = {50, 20, 25, 0, 0, 0}; 
  } else if (msg == "sad") {
    currentEmotion = EMO_SAD;
    // SAD: Lower on screen, wider but much shorter (squashed)
    target = {46, 18, 32, 0, 0, 5}; 
  } else if (msg == "angry") {
    currentEmotion = EMO_ANGRY;
    target = {48, 28, 16, 12, 0, 8};
  } else if (msg == "surprised") {
    currentEmotion = EMO_SURPRISED;
    target = {34, 58, 4, 0, 0, 0};
  } else {
    currentEmotion = EMO_NEUTRAL;
    target = DNA_NEUTRAL;
    isReacting = false;
  }
}

void updateAnimations() {
  float lerpS = 0.22;
  
  if (isReacting && (millis() - emotionTimer > 5000)) {
    processEmotion("neutral");
  }

  current.w += (target.w - current.w) * lerpS;
  current.h += (target.h - current.h) * lerpS;
  current.y += (target.y - current.y) * lerpS;
  current.brow += (target.brow - current.brow) * lerpS;

  if (!isReacting && millis() > nextSaccade) {
    target.gazeX = random(-12, 13);
    target.gazeY = random(-5, 6);
    nextSaccade = millis() + random(800, 2000);
  } else if (isReacting) {
    target.gazeX = 0; target.gazeY = 0;
  }
  current.gazeX += (target.gazeX - current.gazeX) * 0.3;
  current.gazeY += (target.gazeY - current.gazeY) * 0.3;

  // No blinking for Happy or Sad (to keep the look consistent)
  bool canBlink = (currentEmotion != EMO_HAPPY && currentEmotion != EMO_SAD);
  if (canBlink && millis() > nextBlink && blinkStep == 0) blinkStep = 1;
  
  if (blinkStep > 0) {
    blinkStep += 25;
    if (blinkStep >= 200) {
      blinkStep = 0;
      nextBlink = millis() + random(3000, 9000);
    }
  }
}

void drawEye(Adafruit_SSD1306 &d, bool isLeft) {
  int xCenter = (SCREEN_WIDTH / 2) + current.gazeX;
  
  if (currentEmotion == EMO_HAPPY) {
    drawArcEye(d, xCenter, current.y + current.gazeY, 24, 7); 
  } 
  else {
    float bFactor = (blinkStep <= 100) ? blinkStep : 200 - blinkStep;
    float h = map(bFactor, 0, 100, current.h, 2);
    float y = current.y + current.gazeY + (current.h - h) / 2;
    float x = xCenter - (current.w / 2);

    // Rounded eye shape
    d.fillRoundRect(x, y, current.w, h, 8, SSD1306_WHITE);

    // Brows for Angry
    if (currentEmotion == EMO_ANGRY && h > 10) {
      if (isLeft) d.fillTriangle(x-5, y-2, x+current.w+5, y-2, x+current.w+5, y+current.brow, SSD1306_BLACK);
      else d.fillTriangle(x-5, y-2, x+current.w+5, y-2, x-5, y+current.brow, SSD1306_BLACK);
    }
    
    // Sad Overlay: Optional extra flattening of the top if needed
    if (currentEmotion == EMO_SAD) {
       // This ensures the top is flatter than a standard round rect
       d.fillRect(x, y, current.w, 4, SSD1306_BLACK);
       d.drawLine(x, y+4, x+current.w, y+4, SSD1306_WHITE);
    }
  }
}

void setup() {
  Serial.begin(115200);
  Wire.begin(SDA_L, SCL_L);
  Wire1.begin(SDA_R, SCL_R);
  Wire.setClock(400000); Wire1.setClock(400000);

  leftEye.begin(SSD1306_SWITCHCAPVCC, SCREEN_ADDR);
  rightEye.begin(SSD1306_SWITCHCAPVCC, SCREEN_ADDR);

  current = DNA_NEUTRAL;
  target = DNA_NEUTRAL;
  randomSeed(micros());
  nextBlink = millis() + random(3000, 9000);
  nextSaccade = millis() + random(800, 2000);

  WiFi.mode(WIFI_STA);
  wsClient.onMessage(handleSocketMessage);
  wsClient.onEvent(handleSocketEvent);
  ensureWiFiConnected();
}

void loop() {
  ensureWiFiConnected();
  connectRobotSocket();

  if (wsConnected) {
    wsClient.poll();
    if (millis() - lastPingAt > 25000) {
      wsClient.send("{\"type\":\"ping\"}");
      lastPingAt = millis();
    }
  }

  if (Serial.available()) {
    String msg = Serial.readStringUntil('\n');
    msg.trim(); msg.toLowerCase();
    processEmotion(msg);
  }

  if (millis() - lastUpdate >= 20) {
    lastUpdate = millis();
    updateAnimations();
    
    leftEye.clearDisplay();
    rightEye.clearDisplay();
    drawEye(leftEye, true);
    drawEye(rightEye, false);
    leftEye.display();
    rightEye.display();
  }
}

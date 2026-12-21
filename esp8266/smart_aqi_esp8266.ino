/*
 * AeroSense Smart AQI Monitoring & Relay Purifier Control Firmware
 * Target MCU : ESP8266 (NodeMCU v3 / Wemos D1 Mini)
 * Sensors    : PMS5003 (or GP2Y1010AU0F) PM2.5/PM10, MQ-135 Gas, DHT22 Temp/Humidity
 * Actuators  : 16x2 I2C LCD, RGB/Status LEDs, Active Buzzer, Opto-Isolated Relay (Air Purifier)
 *
 * Communicates with the Django REST Framework backend over HTTP JSON APIs:
 *   1. POST /api/sensors/upload/
 *   2. GET  /api/purifier/command/?device_id=ESP8266-NODE-01
 *   3. POST /api/sensors/device-status/
 *   4. GET  /api/sensors/latest/?device_id=ESP8266-NODE-01
 */

#include <ESP8266WiFi.h>
#include <ESP8266HTTPClient.h>
#include <WiFiClient.h>
#include <ArduinoJson.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <DHT.h>

// -------------------- Wi-Fi & Backend Configuration --------------------
const char* WIFI_SSID     = "YOUR_WIFI_SSID";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";

// Replace with your Django server LAN IP and port (run: python manage.py runserver 0.0.0.0:8000)
const char* SERVER_BASE   = "http://192.168.1.100:8000";
const char* DEVICE_ID     = "ESP8266-NODE-01";
const char* DEVICE_APIKEY = "aqik_demo_esp8266_node01_2026";
const char* FW_VERSION    = "v2.4.1";

// -------------------- Pin Definitions (NodeMCU ESP8266) ----------------
#define DHTPIN          D4      // GPIO2: DHT22 Temperature & Humidity
#define DHTTYPE         DHT22
#define MQ135_PIN       A0      // Analog Input: MQ-135 Air Quality Gas Sensor
#define RELAY_PIN       D1      // GPIO5: Opto-isolated Relay Module for Air Purifier
#define BUZZER_PIN      D2      // GPIO4: Active Piezo Buzzer
#define LED_GREEN_PIN   D5      // GPIO14: Good / Satisfactory indicator
#define LED_YELLOW_PIN  D6      // GPIO12: Moderate indicator
#define LED_RED_PIN     D7      // GPIO13: Poor / Severe indicator

// I2C LCD pins on ESP8266: SDA = D2 (if buzzer moved) -> Using standard I2C D2/D1 if remapped,
// or move Buzzer to D8 (GPIO15) and Relay to D0 (GPIO16) when using I2C on D1(SCL)/D2(SDA).
// Recommended clean non-conflicting wiring (see HARDWARE_WIRING.md):
//   I2C LCD: SDA = D2 (GPIO4), SCL = D1 (GPIO5)
//   Relay:   D0 (GPIO16)  | Buzzer: D8 (GPIO15)
#define LCD_SDA_PIN     D2
#define LCD_SCL_PIN     D1
#define PURIFIER_RELAY  D0      // GPIO16
#define ALERT_BUZZER    D8      // GPIO15

DHT dht(DHTPIN, DHTTYPE);
LiquidCrystal_I2C lcd(0x27, 16, 2);

unsigned long lastTelemetryMs = 0;
unsigned long lastHeartbeatMs = 0;
const unsigned long TELEMETRY_INTERVAL_MS = 10000;  // 10 seconds
const unsigned long HEARTBEAT_INTERVAL_MS = 30000;  // 30 seconds

int latestAqi = 0;
bool purifierState = false;

// -------------------- Helper: Status LEDs & Buzzer ---------------------
void updateIndicators(int aqi) {
  digitalWrite(LED_GREEN_PIN,  (aqi <= 100) ? HIGH : LOW);
  digitalWrite(LED_YELLOW_PIN, (aqi > 100 && aqi <= 200) ? HIGH : LOW);
  digitalWrite(LED_RED_PIN,    (aqi > 200) ? HIGH : LOW);

  // Trigger audible warning beep pattern when AQI enters Poor/Very Poor/Severe (> 200)
  if (aqi > 200) {
    tone(ALERT_BUZZER, 2200, 250);
  } else {
    noTone(ALERT_BUZZER);
  }
}

void updateLcdDisplay(int aqi, float pm25, float temp, float hum, bool purifierOn) {
  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print("AQI:");
  lcd.print(aqi);
  lcd.print(" PM:");
  lcd.print((int)pm25);

  lcd.setCursor(0, 1);
  lcd.print((int)temp);
  lcd.print("C ");
  lcd.print((int)hum);
  lcd.print("% PUR:");
  lcd.print(purifierOn ? "ON" : "OFF");
}

// -------------------- Sensor Sampling (Replace PM with PMS5003 UART) ---
void readSensors(float& pm25, float& pm10, float& temp, float& hum, float& mq135ppm) {
  temp = dht.readTemperature();
  hum  = dht.readHumidity();
  if (isnan(temp) || isnan(hum)) {
    temp = 30.0;
    hum  = 55.0;
  }

  int rawAnalog = analogRead(MQ135_PIN); // 0..1023
  mq135ppm = 380.0 + (rawAnalog / 1023.0) * 1100.0;

  // Placeholder dust estimation when PMS5003 serial parser is attached via SoftwareSerial
  // Swap with PMS5003 packet parser in production hardware builds.
  pm25 = max(12.0f, (mq135ppm - 350.0f) * 0.19f);
  pm10 = pm25 * 1.68f;
}

// -------------------- HTTP POST: Upload Telemetry ----------------------
void sendTelemetry() {
  if (WiFi.status() != WL_CONNECTED) return;

  float pm25, pm10, temp, hum, mq135ppm;
  readSensors(pm25, pm10, temp, hum, mq135ppm);

  WiFiClient client;
  HTTPClient http;
  String url = String(SERVER_BASE) + "/api/sensors/upload/";

  http.begin(client, url);
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-API-Key", DEVICE_APIKEY);

  StaticJsonDocument<384> doc;
  doc["device_id"]    = DEVICE_ID;
  doc["pm25"]         = pm25;
  doc["pm10"]         = pm10;
  doc["temperature"]  = temp;
  doc["humidity"]     = hum;
  doc["mq135_ppm"]    = mq135ppm;
  doc["co_ppm"]       = 2.3;
  doc["no2_ppb"]      = 46.0;
  doc["ip_address"]   = WiFi.localIP().toString();
  doc["wifi_rssi"]    = WiFi.RSSI();
  doc["is_validated"] = true;

  String payload;
  serializeJson(doc, payload);
  int httpCode = http.POST(payload);

  if (httpCode == 201 || httpCode == 200) {
    String resp = http.getString();
    StaticJsonDocument<512> respDoc;
    DeserializationError err = deserializeJson(respDoc, resp);
    if (!err) {
      latestAqi = respDoc["reading"]["aqi"] | 0;
      bool cmdOn = respDoc["purifier_command"]["is_on"] | false;
      purifierState = cmdOn;
      digitalWrite(PURIFIER_RELAY, purifierState ? HIGH : LOW);
      updateIndicators(latestAqi);
      updateLcdDisplay(latestAqi, pm25, temp, hum, purifierState);
    }
  }
  http.end();
}

// -------------------- HTTP GET: Poll Purifier Command ------------------
void fetchPurifierCommand() {
  if (WiFi.status() != WL_CONNECTED) return;

  WiFiClient client;
  HTTPClient http;
  String url = String(SERVER_BASE) + "/api/purifier/command/?device_id=" + DEVICE_ID;

  http.begin(client, url);
  int httpCode = http.GET();
  if (httpCode == 200) {
    String resp = http.getString();
    StaticJsonDocument<256> doc;
    if (!deserializeJson(doc, resp)) {
      bool relayOn = doc["relay_high"] | false;
      purifierState = relayOn;
      digitalWrite(PURIFIER_RELAY, purifierState ? HIGH : LOW);
    }
  }
  http.end();
}

// -------------------- HTTP POST: Device Heartbeat ----------------------
void sendDeviceHeartbeat() {
  if (WiFi.status() != WL_CONNECTED) return;

  WiFiClient client;
  HTTPClient http;
  String url = String(SERVER_BASE) + "/api/sensors/device-status/";

  http.begin(client, url);
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-API-Key", DEVICE_APIKEY);

  StaticJsonDocument<256> doc;
  doc["device_id"]         = DEVICE_ID;
  doc["connection_status"] = "ONLINE";
  doc["firmware_version"]  = FW_VERSION;
  doc["ip_address"]        = WiFi.localIP().toString();
  doc["wifi_rssi"]         = WiFi.RSSI();
  doc["uptime_seconds"]    = millis() / 1000;

  String payload;
  serializeJson(doc, payload);
  http.POST(payload);
  http.end();
}

void setup() {
  Serial.begin(115200);
  pinMode(PURIFIER_RELAY, OUTPUT);
  pinMode(ALERT_BUZZER, OUTPUT);
  pinMode(LED_GREEN_PIN, OUTPUT);
  pinMode(LED_YELLOW_PIN, OUTPUT);
  pinMode(LED_RED_PIN, OUTPUT);
  digitalWrite(PURIFIER_RELAY, LOW);

  Wire.begin(LCD_SDA_PIN, LCD_SCL_PIN);
  lcd.init();
  lcd.backlight();
  lcd.setCursor(0, 0);
  lcd.print("AeroSense AQI");
  lcd.setCursor(0, 1);
  lcd.print("Connecting WiFi");

  dht.begin();
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  while (WiFi.status() != WL_CONNECTED) {
    delay(400);
    Serial.print(".");
  }

  Serial.println("\nWiFi Connected! IP: " + WiFi.localIP().toString());
  sendDeviceHeartbeat();
  sendTelemetry();
}

void loop() {
  unsigned long now = millis();
  if (now - lastTelemetryMs >= TELEMETRY_INTERVAL_MS) {
    lastTelemetryMs = now;
    sendTelemetry();
    fetchPurifierCommand();
  }
  if (now - lastHeartbeatMs >= HEARTBEAT_INTERVAL_MS) {
    lastHeartbeatMs = now;
    sendDeviceHeartbeat();
  }
}

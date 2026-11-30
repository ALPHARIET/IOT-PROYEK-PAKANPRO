#include <Arduino.h>
#include <ArduinoJson.h>
#include <DHT.h>
#include <HTTPClient.h>
#include <WebSocketsClient.h>
#include <WiFi.h>

// ============================================================
// Konfigurasi Jaringan & Backend FastAPI (Lab-3 Minggu 5)
// ============================================================
// Untuk Wokwi Private Gateway (VS Code): gunakan "host.wokwi.internal"
// Untuk Wokwi Web via Cloudflare Tunnel: ganti ke hostname tunnel tanpa https://
// Untuk hardware fisik ESP32 di LAN: ganti ke IP lokal laptop/PC server
const char* WIFI_SSID = "Wokwi-GUEST";
const char* WIFI_PASS = "";
const char* SERVER_HOST = "host.wokwi.internal";
const uint16_t SERVER_PORT = 8000;
const char* NODE_ID = "esp32-bengkulu-01";

// ============================================================
// Alokasi Pin ESP32 DevKit v1 (Aman terhadap Wi-Fi ADC2)
// ============================================================
constexpr uint8_t PIN_DHT = 4;
constexpr uint8_t DHT_TYPE = DHT22;
constexpr uint8_t PIN_WATER_POT = 34;   // ADC1_CH6 (input-only, aman saat Wi-Fi aktif)
constexpr uint8_t PIN_PUMP_LED = 26;    // LED Merah + Modul Relai Pompa
constexpr uint8_t PIN_BTN_MANUAL = 15;  // Pushbutton biru Manual Pump (INPUT_PULLUP)

constexpr unsigned long TELEMETRY_INTERVAL_MS = 3000;
constexpr unsigned long DEBOUNCE_MS = 50;
constexpr unsigned long WIFI_RETRY_INTERVAL_MS = 5000;

DHT dht(PIN_DHT, DHT_TYPE);
WebSocketsClient webSocket;

bool pumpStateOn = false;
bool wsConnected = false;
bool lastRawButton = HIGH;
bool stableButton = HIGH;

unsigned long seqCounter = 0;
unsigned long lastTelemetryMs = 0;
unsigned long lastDebounceMs = 0;
unsigned long lastWifiCheckMs = 0;

float lastTempC = 28.0f;
float lastHumPct = 70.0f;

void applyPumpState(bool on, const char* source = "SYSTEM") {
  pumpStateOn = on;
  digitalWrite(PIN_PUMP_LED, pumpStateOn ? HIGH : LOW);
  Serial.printf("[AKTUATOR] Pompa %s (sumber=%s)\n", pumpStateOn ? "ON" : "OFF", source);
}

void sendAckOverWs(const char* cmdId, const char* source) {
  if (!wsConnected) return;
  JsonDocument ackDoc;
  ackDoc["type"] = "ACK";
  if (cmdId != nullptr && strlen(cmdId) > 0) {
    ackDoc["cmd_id"] = cmdId;
  }
  ackDoc["node_id"] = NODE_ID;
  ackDoc["pump_state"] = pumpStateOn ? "ON" : "OFF";
  ackDoc["source"] = source;

  String out;
  serializeJson(ackDoc, out);
  webSocket.sendTXT(out);
  Serial.printf("[WS-ACK] %s\n", out.c_str());
}

void onWebSocketEvent(WStype_t type, uint8_t* payload, size_t length) {
  switch (type) {
    case WStype_CONNECTED:
      wsConnected = true;
      Serial.printf("[WS] Terhubung ke %s:%u/ws/device/%s\n", SERVER_HOST, SERVER_PORT, NODE_ID);
      break;

    case WStype_DISCONNECTED:
      wsConnected = false;
      Serial.println("[WS] Terputus dari server.");
      break;

    case WStype_TEXT: {
      JsonDocument doc;
      DeserializationError err = deserializeJson(doc, payload, length);
      if (!err && strcmp(doc["type"] | "", "ACTUATOR_CMD") == 0) {
        const char* targetState = doc["pump_state"] | "OFF";
        const char* source = doc["source"] | "WS_SERVER";
        const char* cmdId = doc["cmd_id"] | "";
        applyPumpState(strcmp(targetState, "ON") == 0, source);
        sendAckOverWs(cmdId, source);
      }
      break;
    }

    default:
      break;
  }
}

float readWaterLevelCm() {
  int raw = analogRead(PIN_WATER_POT);  // 0 .. 4095
  return (raw / 4095.0f) * 250.0f;      // Peta linier 0.0 .. 250.0 cm
}

void buildTelemetryJson(String& out, float temp, float hum, float waterCm) {
  JsonDocument doc;
  doc["node_id"] = NODE_ID;
  doc["seq"] = seqCounter;
  doc["temp_c"] = roundf(temp * 100.0f) / 100.0f;
  doc["hum_pct"] = roundf(hum * 100.0f) / 100.0f;
  doc["water_level_cm"] = roundf(waterCm * 100.0f) / 100.0f;
  doc["pump_state"] = pumpStateOn ? "ON" : "OFF";
  serializeJson(doc, out);
}

void sendTelemetryHttp(float temp, float hum, float waterCm) {
  if (WiFi.status() != WL_CONNECTED) {
    Serial.printf("[HTTP POST #%lu] Dilewati (Wi-Fi belum terhubung)\n", seqCounter);
    return;
  }

  HTTPClient http;
  String url = String("http://") + SERVER_HOST + ":" + SERVER_PORT + "/api/v1/telemetry";
  http.begin(url);
  http.addHeader("Content-Type", "application/json");
  http.setTimeout(3000);  // Kaidah wajib: cegah soket TCP bocor/blocking lama

  String body;
  buildTelemetryJson(body, temp, hum, waterCm);
  int code = http.POST(body);
  Serial.printf("[HTTP POST #%lu] Kode=%d Payload=%u B\n", seqCounter, code, body.length());

  if (code == 201) {
    String resp = http.getString();
    JsonDocument respDoc;
    if (!deserializeJson(respDoc, resp)) {
      const char* desired = respDoc["desired_pump_state"] | "";
      if (!wsConnected && strlen(desired) > 0) {
        bool shouldBeOn = strcmp(desired, "ON") == 0;
        if (shouldBeOn != pumpStateOn) {
          applyPumpState(shouldBeOn, "HTTP_POLL_SYNC");
        }
      }
    }
  }
  http.end();
}

void sendTelemetryWs(float temp, float hum, float waterCm) {
  if (!wsConnected) {
    Serial.printf("[WS SEND   #%lu] WS belum aktif, fallback ke HTTP POST.\n", seqCounter);
    sendTelemetryHttp(temp, hum, waterCm);
    return;
  }

  String body;
  buildTelemetryJson(body, temp, hum, waterCm);
  webSocket.sendTXT(body);
  Serial.printf("[WS SEND   #%lu] Frame=TEXT Payload=%u B\n", seqCounter, body.length());
}

void handleManualButton() {
  bool raw = digitalRead(PIN_BTN_MANUAL);
  unsigned long now = millis();

  if (raw != lastRawButton) {
    lastDebounceMs = now;
    lastRawButton = raw;
  }

  if ((now - lastDebounceMs) >= DEBOUNCE_MS && raw != stableButton) {
    stableButton = raw;
    if (stableButton == LOW) {
      applyPumpState(!pumpStateOn, "MANUAL_BUTTON_GPIO15");
      sendAckOverWs("", "MANUAL_BUTTON_GPIO15");
    }
  }
}

void maintainWifiNonBlocking() {
  unsigned long now = millis();
  if (WiFi.status() != WL_CONNECTED && (now - lastWifiCheckMs) >= WIFI_RETRY_INTERVAL_MS) {
    lastWifiCheckMs = now;
    Serial.println("[WIFI] Mencoba menghubungkan kembali ke Wi-Fi...");
    WiFi.disconnect(false);
    WiFi.begin(WIFI_SSID, WIFI_PASS);
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_PUMP_LED, OUTPUT);
  pinMode(PIN_BTN_MANUAL, INPUT_PULLUP);
  applyPumpState(false, "BOOT");

  dht.begin();
  analogReadResolution(12);

  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  Serial.printf("[WIFI] Menghubungkan ke %s ...\n", WIFI_SSID);

  unsigned long startAttempt = millis();
  while (WiFi.status() != WL_CONNECTED && (millis() - startAttempt) < 8000) {
    handleManualButton();  // Tombol manual tetap responsif sejak awal
    delay(20);
  }

  if (WiFi.status() == WL_CONNECTED) {
    Serial.printf("[WIFI] Terhubung! IP=%s\n", WiFi.localIP().toString().c_str());
  } else {
    Serial.println("[WIFI] Belum tersambung (mode offline/simulasi tombol tetap berjalan).");
  }

  String wsPath = String("/ws/device/") + NODE_ID;
  webSocket.begin(SERVER_HOST, SERVER_PORT, wsPath);
  webSocket.onEvent(onWebSocketEvent);
  webSocket.setReconnectInterval(5000);
  webSocket.enableHeartbeat(15000, 3000, 2);  // Kaidah wajib: jaga koneksi dari timeout NAT
}

void loop() {
  // 1. Layani event loop WebSocket secara non-blocking setiap iterasi
  webSocket.loop();

  // 2. Pembacaan tombol manual biru (GPIO 15) instan & non-blocking
  handleManualButton();

  // 3. Jaga koneksi Wi-Fi tanpa blocking panjang
  maintainWifiNonBlocking();

  // 4. Kirim telemetri bergantian: seq ganjil via HTTP POST, seq genap via WebSocket
  unsigned long now = millis();
  if ((now - lastTelemetryMs) >= TELEMETRY_INTERVAL_MS) {
    lastTelemetryMs = now;
    seqCounter++;

    float temp = dht.readTemperature();
    float hum = dht.readHumidity();
    if (!isnan(temp)) lastTempC = temp;
    if (!isnan(hum)) lastHumPct = hum;
    float waterCm = readWaterLevelCm();

    if (seqCounter % 2 == 1) {
      sendTelemetryHttp(lastTempC, lastHumPct, waterCm);
    } else {
      sendTelemetryWs(lastTempC, lastHumPct, waterCm);
    }
  }
}

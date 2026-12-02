#include <Arduino.h>
#include <DHT.h>
#include <PubSubClient.h>
#include <WiFi.h>

#ifndef GROUP_ID
#define GROUP_ID "kel01-unib26"
#endif

#ifndef NODE_ID
#define NODE_ID "esp32-kebun-01"
#endif

#ifndef MQTT_HOST
#define MQTT_HOST "broker.hivemq.com"
#endif

namespace {
constexpr uint8_t DHT_PIN = 4;
constexpr uint8_t SOIL_PIN = 34;
constexpr uint8_t PUMP_PIN = 26;
constexpr float SOIL_DRY_THRESHOLD = 30.0f;
constexpr float SOIL_RECOVERY_THRESHOLD = 35.0f;
constexpr unsigned long SENSOR_INTERVAL_MS = 5000;
constexpr unsigned long MQTT_RETRY_INTERVAL_MS = 5000;

const char *WIFI_SSID = "Wokwi-GUEST";
const char *WIFI_PASSWORD = "";
const uint16_t MQTT_PORT = 1883;

DHT dht(DHT_PIN, DHT22);
WiFiClient networkClient;
PubSubClient mqtt(networkClient);

String topicTelemetry;
String topicStatus;
String topicCommand;
String topicAlert;
String clientId;

bool manualPumpOn = false;
bool automaticDryMode = false;
bool alertPending = false;
unsigned long lastSensorRead = 0;
unsigned long lastWifiAttempt = 0;
unsigned long lastMqttAttempt = 0;

void updatePump() {
  digitalWrite(PUMP_PIN, (manualPumpOn || automaticDryMode) ? HIGH : LOW);
}

void onMqttMessage(char *topic, byte *payload, unsigned int length) {
  if (topicCommand != topic) {
    return;
  }

  String command;
  command.reserve(length);
  for (unsigned int i = 0; i < length; ++i) {
    command += static_cast<char>(payload[i]);
  }
  command.trim();
  command.toUpperCase();

  if (command == "ON") {
    manualPumpOn = true;
  } else if (command == "OFF") {
    manualPumpOn = false;
  } else {
    Serial.printf("Perintah pompa diabaikan: %s\n", command.c_str());
    return;
  }

  updatePump();
  Serial.printf("Perintah %s; pompa %s\n", command.c_str(),
                digitalRead(PUMP_PIN) ? "ON" : "OFF");
}

bool reconnectMqtt() {
  if (WiFi.status() != WL_CONNECTED) {
    return false;
  }

  String willPayload = String("{\"node_id\":\"") + NODE_ID +
                       "\",\"status\":\"offline\",\"reason\":\"lwt\"}";
  if (!mqtt.connect(clientId.c_str(), topicStatus.c_str(), 1, true,
                    willPayload.c_str())) {
    Serial.printf("MQTT belum terhubung, state=%d\n", mqtt.state());
    return false;
  }

  String onlinePayload = String("{\"node_id\":\"") + NODE_ID +
                         "\",\"status\":\"online\"}";
  mqtt.publish(topicStatus.c_str(), onlinePayload.c_str(), true);
  if (!mqtt.subscribe(topicCommand.c_str(), 1)) {
    Serial.println("Gagal subscribe ke topik perintah pompa");
  }
  Serial.printf("MQTT terhubung ke %s:%u\n", MQTT_HOST, MQTT_PORT);
  return true;
}

void sendPendingAlert(float soilMoisturePct) {
  if (!alertPending || !mqtt.connected()) {
    return;
  }

  char payload[192];
  snprintf(payload, sizeof(payload),
           "{\"node_id\":\"%s\",\"event\":\"soil_dry\","
           "\"soil_moisture_pct\":%.1f,\"threshold_pct\":%.1f,"
           "\"pump\":\"ON\"}",
           NODE_ID, soilMoisturePct, SOIL_DRY_THRESHOLD);
  if (mqtt.publish(topicAlert.c_str(), payload, false)) {
    alertPending = false;
    Serial.printf("Peringatan kering terkirim (retain=false): %s\n", payload);
  } else {
    Serial.println("Peringatan belum terkirim; akan dicoba kembali");
  }
}

void readAndPublishSensors() {
  const float temperatureC = dht.readTemperature();
  const float humidityPct = dht.readHumidity();
  const int soilRaw = analogRead(SOIL_PIN);
  const float soilMoisturePct = (static_cast<float>(soilRaw) / 4095.0f) * 100.0f;

  if (!automaticDryMode && soilMoisturePct < SOIL_DRY_THRESHOLD) {
    automaticDryMode = true;
    alertPending = true;
  } else if (automaticDryMode &&
             soilMoisturePct >= SOIL_RECOVERY_THRESHOLD) {
    automaticDryMode = false;
  }
  updatePump();

  Serial.printf("Suhu=%.1f C, kelembapan_udara=%.1f%%, "
                "kelembapan_tanah=%.1f%%, pompa=%s\n",
                temperatureC, humidityPct, soilMoisturePct,
                digitalRead(PUMP_PIN) ? "ON" : "OFF");

  if (mqtt.connected()) {
    if (isfinite(temperatureC) && isfinite(humidityPct)) {
      char payload[192];
      snprintf(payload, sizeof(payload),
               "{\"node_id\":\"%s\",\"temperature_c\":%.1f,"
               "\"air_humidity_pct\":%.1f,\"soil_moisture_pct\":%.1f}",
               NODE_ID, temperatureC, humidityPct, soilMoisturePct);
      if (!mqtt.publish(topicTelemetry.c_str(), payload)) {
        Serial.println("Gagal menerbitkan telemetry");
      }
    } else {
      Serial.println("Pembacaan DHT22 tidak valid; telemetry dilewati");
    }
    sendPendingAlert(soilMoisturePct);
  }
}
}  // namespace

void setup() {
  Serial.begin(115200);
  pinMode(PUMP_PIN, OUTPUT);
  updatePump();
  analogReadResolution(12);
  dht.begin();

  const String topicRoot = String("unib/") + GROUP_ID + "/" + NODE_ID;
  topicTelemetry = topicRoot + "/telemetry";
  topicStatus = topicRoot + "/status";
  topicCommand = topicRoot + "/cmd/pump";
  topicAlert = topicRoot + "/alert";
  clientId = String("unib-") + GROUP_ID + "-" + NODE_ID;

  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setCallback(onMqttMessage);
  mqtt.setBufferSize(512);
  mqtt.setKeepAlive(10);
  mqtt.setSocketTimeout(2);

  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.printf("Menghubungkan Wi-Fi %s; broker MQTT %s:%u\n",
                WIFI_SSID, MQTT_HOST, MQTT_PORT);
}

void loop() {
  const unsigned long now = millis();

  if (WiFi.status() != WL_CONNECTED) {
    if (now - lastWifiAttempt >= MQTT_RETRY_INTERVAL_MS) {
      lastWifiAttempt = now;
      WiFi.reconnect();
    }
  } else {
    if (mqtt.connected()) {
      mqtt.loop();
    } else if (now - lastMqttAttempt >= MQTT_RETRY_INTERVAL_MS) {
      lastMqttAttempt = now;
      reconnectMqtt();
    }
  }

  if (now - lastSensorRead >= SENSOR_INTERVAL_MS) {
    lastSensorRead = now;
    readAndPublishSensors();
  }
}

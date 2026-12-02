// Tambahan Minggu 7: pos pantau air. Kirim JSON lewat serial tiap 3 detik.
// Perintah ON atau OFF dari serial menyalakan atau mematikan sirene (LED).
#include <Arduino.h>

const int PIN_TRIG = 23;
const int PIN_ECHO = 22;
const int PIN_SIRENE = 4;
const int PIN_BATERAI = 34;          // ADC1, potensiometer sebagai baterai
const float TINGGI_SENSOR_CM = 300;  // jarak sensor ke dasar sungai
const float SIAGA_CM = 150;          // air setinggi ini menyalakan sirene

uint32_t seq = 0;
uint32_t kirimTerakhir = 0;
bool sirenServer = false;
String perintah;

float bacaJarakCm() {
  digitalWrite(PIN_TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(PIN_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);
  unsigned long us = pulseIn(PIN_ECHO, HIGH, 30000);
  return us / 58.0f;  // 0 berarti tidak ada pantulan
}

void bacaPerintah() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n') {
      perintah.trim();
      if (perintah == "ON") sirenServer = true;
      if (perintah == "OFF") sirenServer = false;
      perintah = "";
    } else if (perintah.length() < 16) {
      perintah += c;
    }
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);
  pinMode(PIN_SIRENE, OUTPUT);
  analogReadResolution(12);
}

void loop() {
  bacaPerintah();
  if (millis() - kirimTerakhir < 3000) return;
  kirimTerakhir = millis();

  float jarak = bacaJarakCm();
  if (jarak <= 0) {
    Serial.println("{\"error\":\"sensor jarak tidak menjawab\"}");
    return;
  }
  float air = max(0.0f, TINGGI_SENSOR_CM - jarak);
  float baterai = 3.0f + analogRead(PIN_BATERAI) / 4095.0f * 1.2f;  // 3,0 sampai 4,2 V
  bool sirene = sirenServer || air >= SIAGA_CM;
  digitalWrite(PIN_SIRENE, sirene ? HIGH : LOW);

  Serial.printf("{\"node_id\":\"ESP32_UNIB_07\",\"seq\":%lu,\"water_cm\":%.1f,"
                "\"battery_v\":%.2f,\"siren\":\"%s\"}\n",
                (unsigned long)++seq, air, baterai, sirene ? "ON" : "OFF");
}

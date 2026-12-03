#include <HX711.h>
#include "telegram_alert.h"

// ESP32 DevKit V1: samakan dengan label GPIO di board.
constexpr uint8_t HX_DT = 18;       // HX711 DT / DOUT
constexpr uint8_t HX_SCK = 19;      // HX711 SCK / CLK
constexpr uint8_t BUZZER_PIN = 2;   // Kendali buzzer; pin D2 (GPIO2)

constexpr float BATAS_BUZZER_GRAM = 200.0f;
#ifdef SIMULASI_WOKWI
constexpr float FAKTOR_KALIBRASI = 420.0f; // HX711 virtual: 2100 hitungan per 5 kg.
#else
// Nilai awal saja. Kalibrasikan dengan beban yang massanya diketahui.
// Dihitung dari RAW rata-rata sekitar 82742 dengan beban uji 500 g.
constexpr float FAKTOR_KALIBRASI = 165484.0f;
#endif

HX711 scale;
bool buzzerMenyala = false;

void aturBuzzer(bool nyala) {
  if (nyala == buzzerMenyala) return;
#ifdef SIMULASI_WOKWI
  if (nyala) tone(BUZZER_PIN, 2200);
  else noTone(BUZZER_PIN);
#else
  digitalWrite(BUZZER_PIN, nyala ? HIGH : LOW); // PAS-0023 memiliki osilator internal.
#endif
  buzzerMenyala = nyala;
}

void tareScale() {
  aturBuzzer(false);
  TelegramAlert::catatBerat(0, BATAS_BUZZER_GRAM, false);
  Serial.println("Tara: kosongkan isi nampan, nampan tetap terpasang.");
  scale.tare(20);
  Serial.println("Tara selesai; berat sekarang menjadi 0.");
}

void setup() {
  Serial.begin(115200);
  pinMode(BUZZER_PIN, OUTPUT);
  digitalWrite(BUZZER_PIN, LOW);

  scale.begin(HX_DT, HX_SCK);
  Serial.println("Timbangan pakan - ESP32 DevKit V1");
  Serial.println("Kosongkan platform; tara otomatis dalam 2 detik.");
  delay(2000);

  if (!scale.wait_ready_timeout(3000)) {
    Serial.println("HX711 tidak siap. Periksa VCC, GND, DT (GPIO18), dan SCK (GPIO19).");
    while (true) delay(1000);
  }

  scale.set_scale(FAKTOR_KALIBRASI);
  tareScale(); // Tara otomatis; nampan kosong boleh tetap terpasang.
  TelegramAlert::mulai();
  Serial.println("Tara selesai. Letakkan beban untuk menguji.");
}

void loop() {
  // Kirim T dari Serial Monitor untuk menara ulang tanpa tombol fisik.
  while (Serial.available() > 0) {
    const char command = Serial.read();
    if (command == 't' || command == 'T') tareScale();
  }

  if (!scale.wait_ready_timeout(1000)) {
    Serial.println("HX711 tidak siap. Periksa kabel DT/SCK dan catu daya.");
    aturBuzzer(false);
    TelegramAlert::catatBerat(0, BATAS_BUZZER_GRAM, false);
    delay(500);
    return;
  }

  // RAW adalah perubahan hitungan sejak tara; berat dihitung dari faktor kalibrasi.
  const long raw = scale.get_value(5);
  const float gramBertanda = (static_cast<float>(raw) / FAKTOR_KALIBRASI) * 1000.0f;
  const float gram = (gramBertanda < 0) ? -gramBertanda : gramBertanda;
  const bool beratDiBawahBatas = gram < BATAS_BUZZER_GRAM;

  Serial.print("RAW HX711: ");
  Serial.print(raw);
  Serial.print(" | Berat: ");
  Serial.print(gram, 1);
  Serial.print(" g | Status: ");
  Serial.print(beratDiBawahBatas ? "DI BAWAH BATAS" : "BATAS TERCAPAI");
  aturBuzzer(beratDiBawahBatas);
  TelegramAlert::catatBerat(gram, BATAS_BUZZER_GRAM);
  Serial.print(" | Buzzer: ");
  Serial.println(beratDiBawahBatas ? "ON" : "OFF");

  delay(500);
}

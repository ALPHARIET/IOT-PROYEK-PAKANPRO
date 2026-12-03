#pragma once

#ifndef SIMULASI_WOKWI
#include <WiFi.h>
#include <esp_crt_bundle.h>
#include <esp_http_client.h>
#include <time.h>

#if __has_include("telegram_secrets.h")
#include "telegram_secrets.h"
#else
#include "telegram_secrets.example.h"
#endif

namespace TelegramAlert {
constexpr uint32_t DURASI_PAKAN_RENDAH_MS = 15000;
constexpr uint32_t DURASI_ISI_ULANG_MS = 5000;
constexpr uint32_t JEDA_COBA_ULANG_MS = 60000;

struct Pembacaan {
  float gram;
  float batasGram;
  bool valid;
  uint32_t waktu;
};

static QueueHandle_t antreanBerat = nullptr;

inline bool kirimPesan(const Pembacaan &berat) {
  const String url = String("https://api.telegram.org/bot") + TELEGRAM_BOT_TOKEN + "/sendMessage";
  const String body = String("chat_id=") + TELEGRAM_CHAT_ID +
                      "&text=Pakan+hampir+habis.+Sisa+" + String(berat.gram, 1) +
                      "+g.+Batas+" + String(berat.batasGram, 0) + "+g.+Silakan+isi+ulang.";

  esp_http_client_config_t config = {};
  config.url = url.c_str();
  config.method = HTTP_METHOD_POST;
  config.timeout_ms = 5000;
  config.disable_auto_redirect = true;
  config.crt_bundle_attach = esp_crt_bundle_attach;
  esp_http_client_handle_t client = esp_http_client_init(&config);
  if (!client) {
    Serial.println("Telegram: gagal menyiapkan HTTPS.");
    return false;
  }

  esp_http_client_set_header(client, "Content-Type", "application/x-www-form-urlencoded");
  esp_http_client_set_post_field(client, body.c_str(), body.length());
  const esp_err_t hasil = esp_http_client_perform(client);
  const int status = esp_http_client_get_status_code(client);
  esp_http_client_cleanup(client);

  if (hasil == ESP_OK && status == 200) {
    Serial.println("Telegram: notifikasi terkirim.");
    return true;
  }
  Serial.printf("Telegram: kirim gagal (HTTP %d, %s). Coba lagi dalam 60 detik.\n",
                status, esp_err_to_name(hasil));
  return false;
}

inline void prosesNotifikasi(void *) {
  Pembacaan berat;
  bool pernahMembaca = false;
  bool sebelumnyaRendah = false;
  bool sudahTerkirim = false;
  bool pernahMencoba = false;
  uint32_t mulaiStatus = 0;
  uint32_t percobaanTerakhir = 0;

  while (xQueueReceive(antreanBerat, &berat, portMAX_DELAY) == pdTRUE) {
    if (!berat.valid) {
      pernahMembaca = false;
      continue;
    }

    const bool rendah = berat.gram < berat.batasGram;
    if (!pernahMembaca || rendah != sebelumnyaRendah) {
      mulaiStatus = berat.waktu;
      sebelumnyaRendah = rendah;
      pernahMembaca = true;
    }
    const uint32_t durasi = berat.waktu - mulaiStatus;
    if (!rendah) {
      if (durasi >= DURASI_ISI_ULANG_MS) sudahTerkirim = false;
      continue;
    }

    if (sudahTerkirim || durasi < DURASI_PAKAN_RENDAH_MS) continue;
    const uint32_t sekarang = millis();
    if (pernahMencoba && sekarang - percobaanTerakhir < JEDA_COBA_ULANG_MS) continue;
    if (WiFi.status() != WL_CONNECTED || time(nullptr) < 1704067200) continue;

    pernahMencoba = true;
    percobaanTerakhir = sekarang;
    sudahTerkirim = kirimPesan(berat);
    if (sudahTerkirim) pernahMencoba = false;
  }
  vTaskDelete(nullptr);
}

inline void mulai() {
  if (!WIFI_SSID[0] || !TELEGRAM_BOT_TOKEN[0] || !TELEGRAM_CHAT_ID[0]) {
    Serial.println("Telegram: isi telegram_secrets.h untuk mengaktifkan notifikasi.");
    return;
  }

  antreanBerat = xQueueCreate(1, sizeof(Pembacaan));
  if (!antreanBerat ||
      xTaskCreate(prosesNotifikasi, "Telegram", 8192, nullptr, 1, nullptr) != pdPASS) {
    if (antreanBerat) vQueueDelete(antreanBerat);
    antreanBerat = nullptr;
    Serial.println("Telegram: gagal memulai pengirim.");
    return;
  }

  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  configTime(0, 0, "pool.ntp.org", "time.google.com");
  Serial.println("Telegram: menghubungkan Wi-Fi dan menyinkronkan jam.");
}

inline void catatBerat(float gram, float batasGram, bool valid = true) {
  if (!antreanBerat) return;
  const Pembacaan berat = {gram, batasGram, valid, millis()};
  xQueueOverwrite(antreanBerat, &berat);
}
}
#else
namespace TelegramAlert {
inline void mulai() {}
inline void catatBerat(float, float, bool = true) {}
}
#endif

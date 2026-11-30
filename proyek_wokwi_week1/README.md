# Praktikum Minggu Ke-1: Simpul IoT Non-Blocking ESP32 & Telemetri JSON (Wokwi)

Folder ini berisi proyek praktikum IoT minggu ke-1 berbasis **ESP32 DevKit V1**, sensor digital suhu dan kelembapan **DHT22**, indikator **LED peringatan**, **tombol darurat (override mode siaga cepat)**, serta format keluaran **telemetri JSON** melalui Serial Monitor menggunakan **PlatformIO** dan simulator **Wokwi**.

---

## 1. Struktur Folder Proyek

```text
proyek_wokwi_week1/
├── firmware/
│   ├── src/
│   │   └── main.cpp                  # Firmware utama non-blocking (millis + debounce tombol + mode siaga-cepat)
│   ├── main_original.cpp             # Kode pembanding awal (eksperimen blocking vs non-blocking)
│   ├── platformio.ini                # Konfigurasi board ESP32, monitor 115200 baud, dan library
│   ├── diagram.json                  # Skematik rangkaian Wokwi (ESP32 + DHT22 + LED + Resistor + Tombol)
│   └── wokwi.toml                    # Konfigurasi path firmware.bin & firmware.elf untuk Wokwi
├── laporan-praktikum/
│   ├── Laporan_Praktikum_Minggu_1.docx
│   └── Laporan_Praktikum_Minggu_1.pdf
├── backend-api/                      # Kerangka folder untuk layanan backend API (tahap lanjutan)
├── edge-gateway/                     # Kerangka folder untuk layanan edge gateway (tahap lanjutan)
├── docker/                           # Kerangka folder untuk konfigurasi Docker (tahap lanjutan)
├── .vscode/                          # Konfigurasi task build, debug PlatformIO, dan ekstensi VS Code
├── diagram.json                      # Konfigurasi diagram di root proyek untuk simulasi Wokwi langsung
└── wokwi.toml                        # Konfigurasi Wokwi root yang mengarah ke hasil build firmware/
```

---

## 2. Pemetaan Pin & Rangkaian (`firmware/diagram.json`)

| Komponen | Pin Komponen | Pin ESP32 DevKit V1 | Keterangan |
|---|---|---|---|
| **Sensor DHT22** (`dht1`) | `VCC` | `3V3` | Catu daya 3.3V (kabel merah) |
| | `GND` | `GND.1` | Ground (kabel hitam) |
| | `SDA` | `GPIO 4` (`D4`) | Data sensor suhu & kelembapan (kabel biru) |
| **LED Peringatan** (`led1`, merah) | Anoda (`A`) | Resistor `220 Ω` (`r1`) → `GPIO 2` (`D2`) | Menyala jika suhu ≥ `32.0 °C` (kabel oranye) |
| | Katoda (`C`) | `GND.2` | Ground (kabel hitam) |
| **Tombol Darurat** (`btn1`, hijau) | `1.l` | `GPIO 15` (`D15`) | Mode `INPUT_PULLUP`, aktif `LOW` (kabel hijau) |
| | `2.l` | `GND.2` | Ground (kabel hitam) |
| **Serial Monitor** | `TX0` / `RX0` | `$serialMonitor` | Komunikasi serial `115200 baud` |

---

## 3. Fitur & Logika Firmware (`firmware/src/main.cpp`)

1. **Arsitektur Non-Blocking (`millis()`)**
   - Tidak menggunakan `delay()` agar pembacaan tombol tetap responsif setiap saat.
2. **Pembacaan Sensor DHT22 Berkala**
   - Sensor dibaca setiap **2000 ms** (`INTERVAL_BACA_SENSOR_MS`), sesuai batas laju baca minimum DHT22.
   - Jika pembacaan gagal (`isnan`), sistem mengirim event JSON `sensor_error`.
3. **Indikator Peringatan Suhu (`PIN_LED_ALERT` / GPIO 2)**
   - LED merah menyala (`HIGH`) saat `temp_c >= 32.0 °C` (`AMBANG_SUHU_C`) dan mati (`LOW`) ketika suhu turun di bawah ambang.
4. **Tombol Darurat & Mode Siaga Cepat (`PIN_TOMBOL_DARURAT` / GPIO 15)**
   - Dilengkapi *software debouncing* **50 ms** (`DEBOUNCE_MS`).
   - Menekan tombol akan mengubah mode operasi (*toggle*):
     - **`normal`**: interval pengiriman telemetri **2000 ms**.
     - **`siaga-cepat`**: interval pengiriman telemetri **500 ms** (memakai hasil pembacaan DHT22 valid terakhir sementara sensor tetap diperbarui tiap 2000 ms).
   - Setiap penekanan tombol langsung mengirim event JSON `emergency_button`.

---

## 4. Contoh Keluaran Serial JSON (`115200 baud`)

- **Saat boot:**
  ```json
  {"event":"boot","msg":"Simpul IoT UNIB Aktif"}
  ```
- **Saat tombol darurat ditekan:**
  ```json
  {"event":"emergency_button","operation_mode":"siaga-cepat","interval_ms":500}
  ```
- **Paket telemetri berkala:**
  ```json
  {"device_id":"esp32-unib-node01","seq":1,"uptime_ms":2005,"mode":"non-blocking","operation_mode":"normal","telemetry_interval_ms":2000,"temp_c":35.0,"hum_pct":40.0,"alert":true}
  ```

---

## 5. Dependensi Library (`firmware/platformio.ini`)

- Board: `esp32doit-devkit-v1` (Platform `espressif32`, Framework `arduino`)
- Library:
  - `adafruit/DHT sensor library`
  - `adafruit/Adafruit Unified Sensor`
  - `bblanchon/ArduinoJson@^7.0.0`

---

## 6. Cara Build & Menjalankan Simulasi Wokwi

1. **Buka folder proyek di VS Code**
   Buka langsung folder `proyek_wokwi_week1` (atau `proyek_wokwi_week1/firmware`) di VS Code, dan pastikan ekstensi **PlatformIO IDE** serta **Wokwi Simulator** sudah terpasang.
2. **Build firmware ESP32**
   Jalankan build task PlatformIO (`Ctrl + Shift + B`) atau jalankan perintah terminal dari folder `proyek_wokwi_week1`:
   ```bash
   pio run -d firmware
   ```
3. **Mulai simulasi Wokwi**
   - Buka berkas `diagram.json` (atau `firmware/diagram.json`).
   - Tekan `F1` lalu pilih **Wokwi: Start Simulator** (atau klik tombol Play Wokwi).
4. **Uji interaksi di simulator**
   - Amati JSON telemetri pada Serial Monitor (`115200 baud`).
   - Klik komponen `dht1` untuk mengubah suhu di atas/bawah `32.0 °C` dan lihat perubahan status LED merah (`led1`) serta atribut `"alert"`.
   - Tekan tombol hijau (`btn1`) untuk beralih antara mode `normal` (`2000 ms`) dan `siaga-cepat` (`500 ms`).

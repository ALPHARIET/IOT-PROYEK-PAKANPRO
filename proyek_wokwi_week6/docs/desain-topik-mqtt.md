# Dokumen Desain Topik MQTT — Proyek Irigasi Kebun

## Identitas

- Mata kuliah: Teknologi Internet of Things, Praktikum Minggu 6
- Kelompok: `kel01-unib26` (Kelompok 1 Informatika UNIB)
- Node ESP32: `esp32-kebun-01`
- Node simulator uji: `python-sim-01`
- Broker pengujian: `broker.hivemq.com:1883` (untuk simulasi cloud Wokwi & uji publik terisolasi) serta dukungan Mosquitto 2.0 lokal (`127.0.0.1:1883`)

## Konvensi

Semua topik berakar pada `unib/<GROUP_ID>/<NODE_ID>/`. `GROUP_ID` membatasi ruang nama kelompok; `NODE_ID` membedakan perangkat. Payload aplikasi berupa JSON UTF-8 kecuali perintah pompa yang berupa teks biasa.

| Topik | Publisher → subscriber | Format dan contoh | QoS / retain |
|---|---|---|---|
| `.../telemetry` | ESP32 → monitor/dashboard | `{"node_id":"esp32-kebun-01","temperature_c":26.4,"air_humidity_pct":68.0,"soil_moisture_pct":42.0}` | 0 / false |
| `.../status` | ESP32 → monitor/dashboard | `{"node_id":"esp32-kebun-01","status":"online"}`; will offline berisi `reason:"lwt"` | LWT 1 / true |
| `.../cmd/pump` | dashboard → ESP32 | `ON` atau `OFF` | subscribe QoS 1 |
| `.../alert` | ESP32 → monitor/dashboard | `{"node_id":"esp32-kebun-01","event":"soil_dry","soil_moisture_pct":24.0,"threshold_pct":30.0,"pump":"ON"}` | 0 / false |

## Aturan operasi

- Firmware menerbitkan telemetry setiap 5 detik bila pembacaan DHT valid.
- Status online dipublikasikan retained setelah koneksi MQTT berhasil. LWT offline dikonfigurasi pada CONNECT dengan QoS 1 dan retain true.
- Perintah `ON`/`OFF` mengubah permintaan pompa manual. Ketika soil moisture `<30%`, otomasi lokal memaksa pompa ON dan menerbitkan alert non-retained. Mode otomatis berakhir saat soil moisture `>=35%` untuk mencegah pompa berkedip di sekitar ambang.
- Broker Docker lokal menggunakan anonymous access hanya untuk praktikum. Jangan mengekspos port tersebut ke jaringan publik; deployment nyata harus menambahkan autentikasi, ACL, dan TLS.

## Pola subscription

- Seluruh topik kelompok: `unib/<GROUP_ID>/#`
- Seluruh telemetry kelompok: `unib/<GROUP_ID>/+/telemetry`
- Telemetry seluruh kelompok: `unib/+/+/telemetry`
- Status node: `unib/<GROUP_ID>/<NODE_ID>/status`

## Bukti desain dan pengujian

Lampirkan screenshot MQTT Explorer yang memperlihatkan pohon topik, satu payload telemetry, status retained, command pompa, serta alert kering (dengan retain tidak dicentang). Catat tanggal, broker/endpoint, `GROUP_ID` aktual, dan kondisi simulasi agar bukti dapat direproduksi.

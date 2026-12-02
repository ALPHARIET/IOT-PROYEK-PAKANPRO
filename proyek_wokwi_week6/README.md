# Praktikum Minggu 6 — MQTT, QoS, Retained, dan LWT

Proyek ini berisi firmware ESP32 (PlatformIO/Arduino dan Wokwi), broker Mosquitto lokal, dua alat uji Python, dan dokumen analisis praktikum. Seluruh pengujian broker lokal memakai konfigurasi anonim yang **hanya ditujukan untuk laboratorium lokal**.

## Isi proyek

- `src/main.cpp` — firmware ESP32 dengan DHT22, potensiometer, LED pompa, telemetry, perintah, status/LWT, dan otomasi C6.
- `diagram.json`, `wokwi.toml`, `platformio.ini` — rangkaian dan konfigurasi PlatformIO/Wokwi.
- `docker-compose.yml`, `mosquitto/config/mosquitto.conf` — Mosquitto 2.0, MQTT TCP 1883 dan WebSocket 9001, persistence, serta log protokol.
- `python_tools/mqtt_monitor_sub.py` — subscriber wildcard, indikator retained, dan persistent session.
- `python_tools/mqtt_device_sim.py` — publisher pengujian QoS/retained dan crash untuk LWT.
- `docs/laporan-lab04-minggu-06.md` — jawaban C1–C5, tabel pengamatan kosong untuk diisi dari pengukuran, dan bukti yang perlu dikumpulkan.
- `docs/desain-topik-mqtt.md` — dokumen desain topik proyek.

## Prasyarat

- VS Code dengan ekstensi PlatformIO IDE dan Wokwi for VS Code.
- PlatformIO Core (dipasang oleh ekstensi), Python 3.10+, Docker Desktop dengan Docker Compose, serta MQTT Explorer.
- Koneksi internet untuk mengunduh library PlatformIO dan mengakses broker Wokwi default.

## Instalasi dan menjalankan broker lokal

Jalankan perintah dari folder proyek:

```powershell
docker compose up -d
docker compose logs -f mosquitto
```

Port lokal: MQTT TCP `127.0.0.1:1883`, WebSocket `127.0.0.1:9001`. Konfigurasikan MQTT Explorer dengan host `127.0.0.1`, port `1883`, MQTT 3.1.1, tanpa autentikasi. Untuk menghentikan broker: `docker compose down`; volume persistence tetap ada. `docker compose down -v` menghapus data broker yang tersimpan.

Pasang dependensi Python:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r python_tools\requirements.txt
```

Jika PowerShell mencegah aktivasi, jalankan interpreter venv langsung: `.\.venv\Scripts\python.exe`.

## Topik MQTT

Prefix firmware diatur oleh `GROUP_ID` dan `NODE_ID` pada `platformio.ini` (default `kelompok-01` dan `esp32-kebun-01`). Ubah ID kelompok sebelum demonstrasi atau penggunaan broker publik.

| Topik | Arah | Payload / fungsi | QoS / retain |
|---|---|---|---|
| `unib/<GROUP_ID>/<NODE_ID>/telemetry` | ESP32 → broker | JSON suhu, kelembapan udara, dan kelembapan tanah | QoS 0, tidak retained |
| `unib/<GROUP_ID>/<NODE_ID>/status` | ESP32 ↔ broker | JSON status `online`/`offline`; offline dikirim sebagai LWT | LWT QoS 1, retained |
| `unib/<GROUP_ID>/<NODE_ID>/cmd/pump` | MQTT Explorer → ESP32 | Teks `ON` atau `OFF` | ESP32 subscribe QoS 1 |
| `unib/<GROUP_ID>/<NODE_ID>/alert` | ESP32 → broker | JSON peringatan saat tanah kering melewati ambang | QoS 0, retain=false |

`GROUP_ID` harus berbeda antar kelompok pada broker publik agar perintah tidak saling mengganggu. Prefix `unib/<GROUP_ID>/#` memantau semua node kelompok; `unib/+/+/telemetry` menunjukkan wildcard `+`.

## Menjalankan ESP32 di Wokwi

1. Buka folder proyek di VS Code. PlatformIO akan mengunduh framework dan library dari `platformio.ini`.
2. Jalankan **PlatformIO: Build**. Pastikan proses berhasil sebelum membuka simulasi.
3. Buka `diagram.json`, kemudian jalankan simulasi dengan ekstensi Wokwi. Rangkaian menggunakan DHT22 pada GPIO 4, potensiometer pada GPIO 34, dan LED pompa pada GPIO 26.
4. Serial Monitor menggunakan 115200 baud. DHT22 dapat diubah dari panel simulasi; putar potensiometer untuk mengubah nilai tanah.
5. Wokwi berjalan di lingkungan cloud, sehingga `127.0.0.1` milik komputer tidak dapat dijangkau oleh ESP32 simulasi. Secara default firmware memakai `broker.hivemq.com:1883`. Gunakan broker publik hanya dengan `GROUP_ID` unik. Untuk broker Docker pribadi, set `MQTT_HOST` ke endpoint yang dapat dijangkau Wokwi (misalnya endpoint tunnel yang memang Anda konfigurasi), lalu Build ulang. Jangan memasukkan kredensial ke repository.
6. Untuk mengubah broker, edit macro `MQTT_HOST` di `platformio.ini`; untuk mengganti kelompok/node, edit `GROUP_ID`/`NODE_ID`, lalu Build ulang.

Firmware memulai Wi-Fi tanpa menunggu dengan `delay()`, mencoba MQTT menurut interval retry, dan selalu menjalankan otomasi pompa lokal. Koneksi TCP/MQTT tetap bergantung pada timeout jaringan library. Saat soil moisture turun di bawah 30%, pompa lokal menyala dan satu alert non-retained disimpan untuk dikirim saat MQTT tersedia. Otomasi baru dilepas saat soil moisture mencapai 35% (histeresis); perintah manual ON/OFF tidak dapat mematikan pompa selama kondisi kering masih aktif. `PubSubClient` menerbitkan telemetry QoS 0; pengujian QoS 0/1/2 dilakukan dengan Paho Python.

## Prosedur eksperimen MQTT

### 1. Monitor dan wildcard

Jalankan monitor pada terminal pertama (biarkan tetap berjalan), dan jalankan perintah publisher pada terminal kedua:

```powershell
python python_tools\mqtt_monitor_sub.py --topic "unib/+/#" --qos 2
```

Bentuk topik tersebut memantau semua kelompok. Untuk fokus pada satu kelompok, gunakan `unib/kelompok-01/#`. Di MQTT Explorer, subscribe juga `unib/+/+/#` atau `unib/kelompok-01/#`. Perhatikan topik dari publisher pada uji berikutnya.

### 2. Perbandingan QoS 0, 1, dan 2

Jalankan setiap perintah satu per satu, dengan monitor aktif:

```powershell
python python_tools\mqtt_device_sim.py --qos 0 --count 1
python python_tools\mqtt_device_sim.py --qos 1 --count 1
python python_tools\mqtt_device_sim.py --qos 2 --count 1
```

Periksa log `docker compose logs -f mosquitto` atau tangkapan Wireshark (`mqtt`). Catat paket kontrol yang benar-benar terlihat. Secara protokol, QoS 0 tidak memerlukan acknowledgement, QoS 1 memakai PUBACK, dan QoS 2 memakai PUBREC, PUBREL, PUBCOMP. Jangan menganggap jumlah baris log sama dengan jumlah paket sebelum memeriksa format log.

### 3. Retained dan LWT

Uji retained: `python python_tools\mqtt_device_sim.py --qos 1 --count 1 --retain`. Setelah publisher selesai, mulai subscriber baru:

```powershell
python python_tools\mqtt_monitor_sub.py --topic "unib/kelompok-01/+/status" --qos 1
```

Subscriber menandai pesan retained dengan `[RETAINED]`. Pesan retained tertentu dapat dihapus dengan mengirim payload kosong dan retain flag:

```powershell
mosquitto_pub -h 127.0.0.1 -t "unib/kelompok-01/python-sim-01/status" -r -n
```

Untuk LWT, mulai monitor status sebelum menjalankan simulator:

Terminal pertama:

```powershell
python python_tools\mqtt_monitor_sub.py --topic "unib/kelompok-01/+/status" --qos 1
```

Terminal kedua:

```powershell
python python_tools\mqtt_device_sim.py --qos 1 --keepalive 10 --crash-after 15
```

Simulasi crash keluar tanpa DISCONNECT. Catat waktu crash dan waktu status offline muncul; waktu aktual dipengaruhi scheduler dan implementasi broker, jadi ukur sendiri. Bandingkan dengan acuan sekitar `1.5 × Keep-Alive`. Bandingkan pula dengan penghentian Ctrl+C pada simulator: penghentian sopan mengirim DISCONNECT sehingga LWT tidak diterbitkan.

### 4. Persistent session

Mulai subscriber persistent dengan ID tetap dan biarkan berjalan sampai sesi tercipta:

```powershell
python python_tools\mqtt_monitor_sub.py --persistent --client-id tim01-sub --topic "unib/kelompok-01/python-sim-01/telemetry" --qos 1
```

Tekan Ctrl+C untuk menghentikannya, lalu ketika offline kirim empat pesan QoS 1:

```powershell
python python_tools\mqtt_device_sim.py --client-id offline-publisher --topic "unib/kelompok-01/python-sim-01/telemetry" --qos 1 --count 4
```

Jalankan kembali perintah subscriber yang sama. Catat `session_present` dan pesan tertunda. Ulangi dengan `--qos 0`; pesan QoS 0 yang diterbitkan saat subscriber offline tidak dimasukkan antrean persistent. Gunakan broker dan ID subscriber yang sama, jangan menghapus volume, dan pastikan subscriber berhasil terhubung sebelum offline-kan agar sesi sudah ada.

### 5. Kendali pompa dan C6 pada Wokwi

Di MQTT Explorer, sambungkan ke broker yang sama dengan firmware, subscribe `unib/kelompok-01/#`, lalu publish ke `unib/kelompok-01/esp32-kebun-01/cmd/pump` dengan payload `ON` dan `OFF`. Uji C6 dengan mengubah potensiometer ke nilai soil di bawah 30%: LED harus menyala tanpa command, alert JSON muncul pada `/alert`, dan nilai alert bersifat non-retained. Naikkan kelembapan sampai sekurang-kurangnya 35% untuk melihat otomasi pompa berhenti. Untuk percobaan Wokwi, ganti `kelompok-01` jika memakai broker publik dan gunakan ID yang sama pada MQTT Explorer.

## Hasil pengujian

Belum ada hasil pengukuran broker/Wokwi yang dicatat oleh proyek ini. Isi tabel dan lampirkan screenshot/log setelah menjalankan pengujian di lingkungan Anda; jangan menyalin angka perkiraan sebagai hasil aktual. Instruksi dan jawaban analitis tersedia di [docs/laporan-lab04-minggu-06.md](docs/laporan-lab04-minggu-06.md).

# Praktikum Minggu Ke-5 (Lab-3): HTTP/REST (FastAPI), WebSocket Full-Duplex & Wireshark

Implementasi lengkap sistem IoT hibrida berbasis **FastAPI + Uvicorn (ASGI)**, **WebSocket Full-Duplex**, simulator klien Python (`simulated_esp32_client.py`), serta firmware **ESP32 (Wokwi / PlatformIO)** sesuai **Panduan Praktikum Minggu Ke-5 — Prodi S1 Informatika FT UNIB**.

## Struktur Proyek

```text
proyek_wokwi_week5/
├── backend/
│   ├── main.py                 # Server FastAPI + Pydantic + WS (/ws/device/{id}, /ws/dashboard) + C6
│   ├── requirements.txt        # Dependensi Python backend, simulator, dan pytest
│   └── static/
│       └── index.html          # Dashboard Web Real-Time (Nyalakan/Matikan Pompa, grafik, stats C6)
├── esp32_wokwi/
│   ├── diagram.json            # Rangkaian Wokwi: ESP32 DevKit v1 + DHT22 + Potensiometer + LED Merah + Tombol Biru
│   ├── platformio.ini          # Konfigurasi PlatformIO & library (DHT, ArduinoJson, WebSockets)
│   ├── wokwi.toml              # Konfigurasi simulasi Wokwi VS Code
│   └── src/
│       └── main.cpp            # Firmware ESP32 non-blocking (HTTP timeout 3s + WS heartbeat + tombol GPIO 15)
├── laporan-praktikum/
│   ├── Laporan_Praktikum_Minggu_5.docx # Laporan praktikum lengkap format Word
│   └── Laporan_Praktikum_Minggu_5.pdf  # Laporan praktikum versi PDF
├── scripts/
│   └── measure_loopback_wire.py      # Skrip inspeksi paket HTTP vs WS pada loopback 127.0.0.1
├── tests/
│   └── test_lab05.py                 # Pengujian otomatis pytest (REST, Pydantic, WS Push/ACK, C6)
├── simulated_esp32_client.py         # Simulator ESP32 hibrida (seq ganjil=HTTP POST, seq genap=WebSocket)
├── Dockerfile
└── docker-compose.yml
```

## Cara Menjalankan

### 1. Menjalankan Server FastAPI (Mode Lokal)
```bash
cd backend
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```
Atau menggunakan Docker Compose dari folder induk:
```bash
docker compose up --build
```
Buka:
- Dashboard Web: `http://127.0.0.1:8000/`
- Swagger UI: `http://127.0.0.1:8000/docs`
- Statistik 50 rekaman terakhir (C6): `http://127.0.0.1:8000/api/v1/stats`
- Rekaman terbaru: `http://127.0.0.1:8000/latest`

### 2. Menjalankan Simulator Klien ESP32
Di terminal kedua (pada folder `proyek_wokwi_week5`):
```bash
python simulated_esp32_client.py
```
Opsi tambahan untuk menguji skenario banjir (`>= 150.0 cm`) pada `seq` ke-7:
```bash
python simulated_esp32_client.py --duration 30 --flood-at-seq 7
```

### 3. Pengujian Otomatis & Pengukuran Loopback
```bash
pytest -v tests/test_lab05.py
python scripts/measure_loopback_wire.py
```

### 4. Kompilasi & Simulasi Firmware ESP32 (`esp32_wokwi/`)
```bash
pio run -d esp32_wokwi
```
- **Wokwi VS Code + Private Gateway**: gunakan `SERVER_HOST = "host.wokwi.internal"` (default di `esp32_wokwi/src/main.cpp`).
- **Wokwi Web**: arahkan `SERVER_HOST` ke tunnel publik `cloudflared` agar Wokwi cloud dapat menjangkau `127.0.0.1:8000`.
- **Tombol Biru (`GPIO 15`)** mengendalikan **LED Merah / Relai Pompa (`GPIO 26`)** secara instan dan non-blocking tanpa menghambat `webSocket.loop()`.

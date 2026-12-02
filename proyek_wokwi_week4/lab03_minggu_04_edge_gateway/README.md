# Lab 03 Minggu 4: Edge Gateway

Taruh folder ini di luar folder Dokumen, misalnya `C:\iot`. Di folder Dokumen, Windows bisa melarang Python menulis berkas.

## Persiapan

```powershell
pip install -r requirements.txt grpcio-tools
```

```powershell
python -m grpc_tools.protoc -I. --python_out=. telemetry.proto
```

## Eksperimen 1: baca serial

Terminal 1:

```powershell
python simulated_sender.py
```

Terminal 2:

```powershell
python gateway_service.py --port socket://127.0.0.1:7777
```

Di Linux, ganti nilai `--port` dengan `/dev/pts/X` yang dicetak simulator.

## Wokwi di VS Code (pengganti ESP32)

1. Pasang ekstensi **PlatformIO IDE** dan **Wokwi for VS Code**.
2. Buka folder `esp32_sender_wokwi` di jendela VS Code sendiri.
3. Tekan F1, pilih **Wokwi: Request a new License**, lalu masuk ke akun Wokwi.
4. Klik tanda centang (Build) PlatformIO di bilah bawah, tunggu sampai SUCCESS.
5. Tekan F1, pilih **Wokwi: Start Simulator**. Biarkan tab simulator tetap terlihat.
6. Di terminal lain, dari folder lab ini:

```powershell
python gateway_service.py --port rfc2217://localhost:4000
```

## Eksperimen 2: benchmark

```powershell
python benchmark_serialization.py
```

## Eksperimen 3: Docker Compose

Jalankan simulator dulu. Di Linux tambahkan `--host 0.0.0.0` agar kontainer bisa menjangkaunya.

```powershell
python simulated_sender.py --mode tcp
```

```powershell
docker compose up -d --build
```

```powershell
docker compose ps
```

```powershell
docker compose logs -f gateway-bridge
```

Uji serupa tanpa Docker (sekitar 2 menit):

```powershell
python uji_tanpa_docker/jalankan_uji.py
```

## Isi folder hasil_uji

- `eks1_*`, `eks2_*`, `eks3_*`, `ringkasan_uji.log`: hasil uji asli di laptop.
- `SIMULASI_docker_compose.log`: simulasi, tidak dijalankan di Docker.

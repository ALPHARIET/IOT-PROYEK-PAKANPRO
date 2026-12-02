# Tambahan Minggu 7: pos pantau air di Wokwi

Rangkaian ini di luar modul dan tidak memengaruhi hasil benchmarking.
Program ESP32 belum dijalankan di Wokwi. `wokwi_bridge.py` sudah diuji dengan serial tiruan.

| Komponen | Pin ESP32 | Fungsi |
|---|---|---|
| HC-SR04 | TRIG 23, ECHO 22 | Mengukur tinggi air |
| LED merah + resistor 220 ohm | 4 | Sirene |
| Potensiometer | 34 | Meniru baterai |

## Lewat browser

Buka https://wokwi.com/projects/new/esp32, lalu tempel isi `../wokwi_web/sketch.ino` dan `../wokwi_web/diagram.json`.

## Lewat VS Code

1. Pasang ekstensi PlatformIO IDE dan Wokwi for VS Code, lalu buka folder ini.
2. Klik Build, lalu tekan F1 dan pilih **Wokwi: Start Simulator**.
3. Nyalakan server CoAP: `python ../lab_minggu_07_coap_benchmark/coap_server.py --bind 127.0.0.1`
4. Di terminal lain: `pip install pyserial aiocoap`, lalu `python wokwi_bridge.py`

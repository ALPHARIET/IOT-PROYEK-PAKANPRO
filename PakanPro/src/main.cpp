// Entry point untuk PlatformIO/VS Code.
// Logika utama tetap disimpan di sketch.ino agar juga mudah dipakai di Wokwi web.
#include <Arduino.h>
#ifndef SIMULASI_WOKWI
#include <WiFi.h> // PlatformIO mendeteksi library WiFi dari direktori src.
#endif
#include "../sketch.ino"

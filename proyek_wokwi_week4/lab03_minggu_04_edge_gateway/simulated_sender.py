"""Simulator ESP32: mengirim satu baris JSON setiap 2 detik.

Linux/macOS : membuat port serial virtual (pty), misalnya /dev/pts/3.
Windows     : memakai TCP loopback, karena Windows tidak punya pty.

Contoh:
    python simulated_sender.py               # otomatis sesuai sistem operasi
    python simulated_sender.py --mode tcp    # paksa TCP (dipakai untuk Docker)
"""
import argparse
import json
import os
import random
import socket
import sys
import time

NODE_ID = "ESP32_UNIB_01"


class SensorPalsu:
    """Rumusnya sama dengan firmware main.cpp: semua nilai dihitung dari raw_adc."""

    def __init__(self) -> None:
        self.mulai = time.monotonic()
        self.raw_adc = 2048

    def baris(self) -> bytes:
        self.raw_adc = min(4095, max(0, self.raw_adc + random.randint(-120, 120)))
        volt = self.raw_adc / 4095.0 * 3.3
        paket = {
            "node_id": NODE_ID,
            "timestamp": int(time.monotonic() - self.mulai),
            "temp": round(25.0 + volt * 4.0, 2),
            "hum": round(60.0 + (4095 - self.raw_adc) / 4095.0 * 30.0, 1),
            "battery": round(3.6 + volt / 3.3 * 0.6, 2),
        }
        return json.dumps(paket, separators=(",", ":")).encode() + b"\r\n"


def potongan(baris: bytes) -> bytes:
    """Ekor sebuah paket: keadaan saat gateway tersambung di tengah kiriman."""
    return baris[len(baris) // 2:]


def jalankan_tcp(host: str, port: int, jeda: float) -> None:
    server = socket.create_server((host, port))
    server.settimeout(1.0)  # agar Ctrl+C tetap terbaca di Windows
    print(f"[sender] siap di socket://{host}:{port}", flush=True)
    sensor = SensorPalsu()
    while True:
        try:
            klien, alamat = server.accept()
        except socket.timeout:
            continue
        print(f"[sender] gateway tersambung dari {alamat[0]}", flush=True)
        try:
            klien.sendall(potongan(sensor.baris()))
            while True:
                time.sleep(jeda)
                baris = sensor.baris()
                klien.sendall(baris)
                print("[sender] kirim", baris.decode().strip(), flush=True)
        except OSError:
            print("[sender] gateway terputus", flush=True)
        finally:
            klien.close()


def jalankan_pty(jeda: float) -> None:
    import tty
    master, slave = os.openpty()
    tty.setraw(slave)
    print(f"[sender] port virtual: {os.ttyname(slave)}", flush=True)
    sensor = SensorPalsu()
    os.write(master, potongan(sensor.baris()))
    while True:
        time.sleep(jeda)
        baris = sensor.baris()
        os.write(master, baris)
        print("[sender] kirim", baris.decode().strip(), flush=True)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--mode", choices=["auto", "pty", "tcp"], default="auto")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=7777)
    p.add_argument("--jeda", type=float, default=2.0, help="jeda antar kiriman (detik)")
    a = p.parse_args()
    mode = a.mode if a.mode != "auto" else ("tcp" if sys.platform == "win32" else "pty")
    try:
        if mode == "tcp":
            jalankan_tcp(a.host, a.port, a.jeda)
        else:
            jalankan_pty(a.jeda)
    except KeyboardInterrupt:
        print("[sender] berhenti", flush=True)


if __name__ == "__main__":
    main()

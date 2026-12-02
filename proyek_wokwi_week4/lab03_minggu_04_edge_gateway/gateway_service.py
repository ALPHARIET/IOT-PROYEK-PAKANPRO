"""Edge gateway: baca JSON dari serial, ubah ke CBOR dan Protobuf, kirim ke MQTT.

Contoh:
    python gateway_service.py --port /dev/ttyUSB0
    python gateway_service.py --port /dev/pts/3
    python gateway_service.py --port socket://127.0.0.1:7777
"""
import argparse
import json
import logging
import os
import time

import cbor2
import paho.mqtt.client as mqtt
import serial

import telemetry_pb2
from store_and_forward import OfflineStore

log = logging.getLogger("gateway")


def baca_argumen() -> argparse.Namespace:
    env = os.environ.get
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", default=env("SERIAL_PORT", "/dev/ttyUSB0"))
    p.add_argument("--baud", type=int, default=int(env("SERIAL_BAUD", "115200")))
    p.add_argument("--mqtt-host", default=env("MQTT_HOST", ""),
                   help="kosong = tanpa MQTT (Eksperimen 1)")
    p.add_argument("--mqtt-port", type=int, default=int(env("MQTT_PORT", "1883")))
    p.add_argument("--data-dir", default=env("DATA_DIR", "data"))
    p.add_argument("--retry", type=float, default=float(env("RETRY_DELAY", "3")),
                   help="jeda sebelum mencoba sambung ulang serial (detik)")
    p.add_argument("--max-records", type=int, default=0, help="0 = jalan terus")
    return p.parse_args()


class Publisher:
    """Kirim ke broker. Kalau broker mati, simpan dulu ke SQLite (C6)."""

    def __init__(self, host: str, port: int, store: OfflineStore) -> None:
        self.store = store
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="gateway-bridge")
        self.client.on_connect = lambda c, u, f, rc, p: log.info(
            "MQTT tersambung ke %s:%d (%s)", host, port, rc)
        self.client.on_disconnect = lambda c, u, f, rc, p: log.warning("MQTT terputus (%s)", rc)
        self.client.reconnect_delay_set(min_delay=1, max_delay=5)
        self.client.connect_async(host, port, keepalive=15)
        self.client.loop_start()

    def _kirim(self, topik: str, payload: bytes) -> bool:
        """True hanya jika broker sudah membalas PUBACK (QoS 1)."""
        if not self.client.is_connected():
            return False
        info = self.client.publish(topik, payload, qos=1)
        try:
            info.wait_for_publish(timeout=3)
        except (RuntimeError, ValueError):
            return False
        return info.is_published()

    def _kirim_proto(self, payload: bytes) -> bool:
        node = telemetry_pb2.TelemetryPacket.FromString(payload).node_id
        return self._kirim(f"unib/edge/{node}/proto", payload)

    def kirim(self, node_id: str, cbor: bytes, proto: bytes) -> str:
        lama = self.store.kirim_semua(self._kirim_proto) if self.store.jumlah() else 0
        if lama:
            log.info("STORE-FORWARD %d paket tertunda berhasil dikirim (FIFO)", lama)
        # Paket baru hanya boleh dikirim langsung jika antrean lama sudah kosong.
        if self.store.jumlah() == 0 and self._kirim_proto(proto):
            self._kirim(f"unib/edge/{node_id}/cbor", cbor)
            return "terkirim"
        self.store.simpan(proto)
        return f"disimpan lokal, antrean={self.store.jumlah()}"

    def tutup(self) -> None:
        self.client.disconnect()
        self.client.loop_stop()


def lengkapi(paket: dict, seq: int) -> dict:
    """Samakan isi paket ESP32 (5 field) dengan skema telemetry.proto (8 field)."""
    ts = int(paket["timestamp"])
    return {
        "node_id": str(paket["node_id"]),
        # ESP32 mengirim lama menyala (millis), jadi diganti jam gateway.
        "timestamp": ts if ts > 1_000_000_000 else int(time.time()),
        "seq": int(paket.get("seq", seq)),
        "temp": float(paket["temp"]),
        "hum": float(paket["hum"]),
        "lux": int(paket.get("lux", 0)),
        "battery": float(paket["battery"]),
        "status": str(paket.get("status", "ONLINE")),
    }


def baca_baris(ser: serial.SerialBase):
    """Hasilkan satu baris utuh. Sisa baris disimpan bila timeout terjadi di tengah."""
    buffer = b""
    while True:
        potongan = ser.read_until(b"\n")
        if not potongan:
            log.warning("Belum ada data dari serial")
            continue
        buffer += potongan
        if buffer.endswith(b"\n"):
            yield buffer.strip()
            buffer = b""


def main() -> None:
    a = baca_argumen()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    os.makedirs(a.data_dir, exist_ok=True)
    arsip_path = os.path.join(a.data_dir, "telemetry_archive.cbor")
    store = OfflineStore(os.path.join(a.data_dir, "pending.db"))
    publisher = Publisher(a.mqtt_host, a.mqtt_port, store) if a.mqtt_host else None

    seq = 0
    log.info("Gateway mulai, port=%s baud=%d", a.port, a.baud)
    try:
        with open(arsip_path, "ab") as arsip:
            # Loop luar: kalau serial putus, tunggu sebentar lalu sambung lagi.
            while True:
                try:
                    with serial.serial_for_url(a.port, baudrate=a.baud, timeout=5) as ser:
                        log.info("SERIAL tersambung ke %s", a.port)
                        for mentah in baca_baris(ser):
                            if not mentah:
                                continue
                            try:
                                rec = lengkapi(json.loads(mentah), seq + 1)
                            except (json.JSONDecodeError, UnicodeDecodeError,
                                    KeyError, TypeError, ValueError):
                                log.warning("FRAME dibuang, bukan JSON utuh: %r", mentah)
                                continue
                            seq += 1

                            # C3: arsipkan setiap rekaman sebagai CBOR.
                            cbor = cbor2.dumps(rec)
                            arsip.write(cbor)
                            arsip.flush()

                            proto = telemetry_pb2.TelemetryPacket(**rec).SerializeToString()
                            status = (publisher.kirim(rec["node_id"], cbor, proto)
                                      if publisher else "tanpa MQTT")
                            log.info("DATA seq=%d temp=%.2f hum=%.1f bat=%.2f | "
                                     "JSON=%dB CBOR=%dB Proto=%dB | %s",
                                     rec["seq"], rec["temp"], rec["hum"], rec["battery"],
                                     len(mentah), len(cbor), len(proto), status)
                            if a.max_records and seq >= a.max_records:
                                return
                except (serial.SerialException, OSError) as e:
                    log.error("SERIAL putus: %s. Coba lagi %.0f detik", e, a.retry)
                    time.sleep(a.retry)
    except KeyboardInterrupt:
        log.info("Dihentikan pengguna")
    finally:
        if publisher:
            publisher.tutup()
        store.tutup()
        log.info("Gateway berhenti, total=%d rekaman, arsip=%d byte",
                 seq, os.path.getsize(arsip_path))


if __name__ == "__main__":
    main()

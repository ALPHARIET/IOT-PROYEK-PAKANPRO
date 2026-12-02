"""Eksperimen 2: bandingkan ukuran dan waktu encode JSON, CBOR, dan Protobuf."""
import json
import time

import cbor2

import telemetry_pb2

data = {"node_id": "ESP32_UNIB_01", "timestamp": 1794212500, "seq": 1024,
        "temp": 29.85, "hum": 78.4, "lux": 650, "battery": 3.95, "status": "ONLINE"}
N = 10000

t0 = time.perf_counter()
for _ in range(N):
    jb = json.dumps(data).encode("utf-8")
t_json = (time.perf_counter() - t0) / N * 1e6

t0 = time.perf_counter()
for _ in range(N):
    cb = cbor2.dumps(data)
t_cbor = (time.perf_counter() - t0) / N * 1e6

pkt = telemetry_pb2.TelemetryPacket(**data)
t0 = time.perf_counter()
for _ in range(N):
    pb = pkt.SerializeToString()
t_proto = (time.perf_counter() - t0) / N * 1e6

# Tambahan: JSON tanpa spasi, seperti keluaran serializeJson() di ESP32.
jc = json.dumps(data, separators=(",", ":")).encode("utf-8")

# Tambahan: Protobuf termasuk mengisi objek, agar sebanding dengan JSON dan CBOR
# yang juga mulai dari dict Python.
t0 = time.perf_counter()
for _ in range(N):
    telemetry_pb2.TelemetryPacket(**data).SerializeToString()
t_proto_full = (time.perf_counter() - t0) / N * 1e6

print(f"JSON={len(jb)}B ({t_json:.2f}us) | CBOR={len(cb)}B ({t_cbor:.2f}us) | "
      f"Proto={len(pb)}B ({t_proto:.2f}us)")


def hemat(n: int) -> float:
    return (1 - n / len(jb)) * 100


print(f"Reduksi vs JSON: CBOR={hemat(len(cb)):.1f}% | Proto={hemat(len(pb)):.1f}%")
print(f"Tambahan: JSON tanpa spasi={len(jc)}B | Proto termasuk isi objek={t_proto_full:.2f}us")

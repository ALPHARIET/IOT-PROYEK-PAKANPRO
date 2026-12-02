"""Broker MQTT 3.1.1 kecil sebagai pengganti Mosquitto, khusus untuk uji di laptop.

Hanya mendukung yang dipakai gateway: CONNECT, PUBLISH QoS 0/1, PINGREQ.
Setiap paket Protobuf yang diterima dicatat nomor seq-nya.
"""
import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import telemetry_pb2  # noqa: E402


def catat(pesan: str) -> None:
    print(time.strftime("%Y-%m-%d %H:%M:%S"), pesan, flush=True)


async def baca_paket(r: asyncio.StreamReader):
    kepala = (await r.readexactly(1))[0]
    panjang, geser = 0, 0
    while True:
        b = (await r.readexactly(1))[0]
        panjang |= (b & 0x7F) << geser
        geser += 7
        if not b & 0x80:
            break
    return kepala, await r.readexactly(panjang)


async def layani(r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
    try:
        while True:
            kepala, isi = await baca_paket(r)
            jenis = kepala >> 4
            if jenis == 1:  # CONNECT
                w.write(b"\x20\x02\x00\x00")
                catat("klien tersambung")
            elif jenis == 3:  # PUBLISH
                qos = (kepala >> 1) & 3
                n = int.from_bytes(isi[:2], "big")
                topik, pos = isi[2:2 + n].decode(), 2 + n
                if qos:
                    w.write(b"\x40\x02" + isi[pos:pos + 2])  # PUBACK
                    pos += 2
                payload = isi[pos:]
                ket = ""
                if topik.endswith("/proto"):
                    ket = f" seq={telemetry_pb2.TelemetryPacket.FromString(payload).seq}"
                catat(f"terima {topik} {len(payload)}B{ket}")
            elif jenis == 12:  # PINGREQ
                w.write(b"\xd0\x00")
            elif jenis == 14:  # DISCONNECT
                return
            await w.drain()
    except (asyncio.IncompleteReadError, ConnectionError):
        pass
    finally:
        catat("klien terputus")
        w.close()


async def main() -> None:
    server = await asyncio.start_server(layani, "127.0.0.1", 1883)
    catat("mini broker siap di port 1883")
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())

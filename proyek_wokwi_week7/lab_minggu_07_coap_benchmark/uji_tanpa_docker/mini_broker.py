"""Broker MQTT 3.1.1 kecil pengganti Mosquitto: PUBLISH QoS 0/1 dan SUBSCRIBE QoS 0."""
import asyncio

pelanggan: dict[str, set] = {}


def panjang(n: int) -> bytes:
    out = b""
    while True:
        n, d = n >> 7, n & 0x7F
        out += bytes([d | (0x80 if n else 0)])
        if not n:
            return out


async def baca_paket(r: asyncio.StreamReader):
    kepala = (await r.readexactly(1))[0]
    total, geser = 0, 0
    while True:
        b = (await r.readexactly(1))[0]
        total |= (b & 0x7F) << geser
        geser += 7
        if not b & 0x80:
            return kepala, await r.readexactly(total)


async def layani(r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
    try:
        while True:
            kepala, isi = await baca_paket(r)
            jenis = kepala >> 4
            if jenis == 1:  # CONNECT
                w.write(b"\x20\x02\x00\x00")
            elif jenis == 3:  # PUBLISH
                qos = (kepala >> 1) & 3
                n = int.from_bytes(isi[:2], "big")
                topik, pos = isi[2:2 + n].decode(), 2 + n
                if qos:
                    w.write(b"\x40\x02" + isi[pos:pos + 2])  # PUBACK
                    pos += 2
                badan = isi[:2 + n] + isi[pos:]
                for lain in pelanggan.get(topik, set()):
                    lain.write(b"\x30" + panjang(len(badan)) + badan)
            elif jenis == 8:  # SUBSCRIBE
                n = int.from_bytes(isi[2:4], "big")
                pelanggan.setdefault(isi[4:4 + n].decode(), set()).add(w)
                w.write(b"\x90\x03" + isi[:2] + b"\x00")
            elif jenis == 12:  # PINGREQ
                w.write(b"\xd0\x00")
            elif jenis == 14:  # DISCONNECT
                return
            await w.drain()
    except (asyncio.IncompleteReadError, ConnectionError):
        pass
    finally:
        for s in pelanggan.values():
            s.discard(w)
        w.close()


async def main() -> None:
    server = await asyncio.start_server(layani, "127.0.0.1", 1883)
    print("mini broker siap di port 1883", flush=True)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())

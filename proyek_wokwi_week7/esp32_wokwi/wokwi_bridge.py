"""Jembatan: baca JSON dari serial Wokwi, kirim ke server CoAP, kembalikan status sirene.

    pip install pyserial aiocoap
    python wokwi_bridge.py
"""
import argparse
import asyncio
import json

import aiocoap
import serial


async def minta(ctx, code, uri: str, payload: bytes = b"") -> aiocoap.Message:
    msg = aiocoap.Message(code=code, uri=uri, payload=payload)
    if payload:
        msg.opt.content_format = 50
    return await asyncio.wait_for(ctx.request(msg).response, timeout=10)


async def main() -> None:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", default="rfc2217://localhost:4000")
    p.add_argument("--coap", default="coap://127.0.0.1:5683")
    p.add_argument("--max", type=int, default=0, help="berhenti setelah n data")
    a = p.parse_args()
    ctx = await aiocoap.Context.create_client_context()
    n = 0
    while True:
        try:
            with serial.serial_for_url(a.port, baudrate=115200, timeout=5) as ser:
                print(f"Serial tersambung ke {a.port}", flush=True)
                while True:
                    baris = await asyncio.to_thread(ser.read_until, b"\n")
                    try:
                        data = json.loads(baris)
                        data["water_cm"]
                    except (ValueError, KeyError, TypeError):
                        continue  # baris kosong, potongan, atau pesan galat
                    try:
                        r = await minta(ctx, aiocoap.POST, f"{a.coap}/sensor/water", baris.strip())
                        s = await minta(ctx, aiocoap.GET, f"{a.coap}/actuator/siren")
                    except (asyncio.TimeoutError, aiocoap.error.Error, OSError) as e:
                        print(f"CoAP gagal: {type(e).__name__}", flush=True)
                        continue
                    sirene = json.loads(s.payload)["siren"]
                    await asyncio.to_thread(ser.write, sirene.encode() + b"\n")
                    print(f"seq={data['seq']} air={data['water_cm']} cm "
                          f"-> POST {r.code} | sirene server={sirene}", flush=True)
                    n += 1
                    if a.max and n >= a.max:
                        await ctx.shutdown()
                        return
        except (serial.SerialException, OSError) as e:
            print(f"Serial belum siap ({e}). Coba lagi 3 detik", flush=True)
            await asyncio.sleep(3)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass

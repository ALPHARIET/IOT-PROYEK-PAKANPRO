"""Klien uji CoAP: discover, get, put, observe, battery-get, battery-put."""
import argparse
import asyncio
import time

import aiocoap


async def minta(ctx, a, code, path, payload=b"", non=False) -> None:
    tuning = aiocoap.Unreliable if non else aiocoap.Reliable
    msg = aiocoap.Message(code=code, uri=f"coap://{a.host}:{a.port}{path}", payload=payload,
                          transport_tuning=tuning)
    t0 = time.perf_counter()
    r = await asyncio.wait_for(ctx.request(msg).response, timeout=10)
    ms = (time.perf_counter() - t0) * 1000
    print(f"{code} {path} [{'NON' if non else 'CON'}] -> {r.code} ({ms:.1f} ms)")
    teks = r.payload.decode()
    print(teks.replace(",<", ",\n<") if path.endswith("core") else teks)


async def observe(ctx, a) -> None:
    msg = aiocoap.Message(code=aiocoap.GET, uri=f"coap://{a.host}:{a.port}/sensor/water", observe=0)
    req = ctx.request(msg)
    awal = await req.response
    print(f"[OBS AWAL] {awal.payload.decode()} observe={awal.opt.observe}")
    t0, n = time.perf_counter(), 0
    async for r in req.observation:
        n += 1
        print(f"[OBS PUSH] +{time.perf_counter() - t0:5.2f} s {r.payload.decode()} "
              f"observe={r.opt.observe}", flush=True)
        if a.count and n >= a.count:
            return


async def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=5683)
    p.add_argument("--mode", default="discover",
                   choices=["discover", "get", "put", "observe", "battery-get", "battery-put"])
    p.add_argument("--payload", default="ON")
    p.add_argument("--non", action="store_true", help="kirim sebagai NON, bukan CON")
    p.add_argument("--count", type=int, default=0, help="observe: berhenti setelah n notifikasi")
    a = p.parse_args()
    ctx = await aiocoap.Context.create_client_context()
    try:
        data = a.payload.encode()
        if a.mode == "discover":
            await minta(ctx, a, aiocoap.GET, "/.well-known/core")
        elif a.mode == "get":
            await minta(ctx, a, aiocoap.GET, "/sensor/water", non=a.non)
        elif a.mode == "put":
            await minta(ctx, a, aiocoap.PUT, "/actuator/siren", data)
        elif a.mode == "battery-get":
            await minta(ctx, a, aiocoap.GET, "/sensor/battery")
        elif a.mode == "battery-put":
            await minta(ctx, a, aiocoap.PUT, "/sensor/battery", data)
        else:
            await observe(ctx, a)
    finally:
        await ctx.shutdown()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass

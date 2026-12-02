"""Eksperimen 2: ukur RTT dan Delivery Ratio HTTP, MQTT, dan CoAP.

Aturan yang sama untuk semua protokol: payload 60 byte, jumlah sampel sama,
dan batas tunggu 4,5 detik. Lewat dari itu dihitung gagal.
"""
import argparse
import asyncio
import csv
import os
import threading
import time

import aiocoap
import httpx
import paho.mqtt.client as mqtt

BATAS = 4.5
UKURAN = 60
HEADER = {"HTTP POST (Close)": 185, "HTTP POST (Keep-Alive)": 185, "MQTT QoS 0": 32,
          "MQTT QoS 1": 34, "CoAP CON": 18, "CoAP NON": 18}  # perkiraan dari modul


def payload(i: int) -> bytes:
    isi = f'{{"id":"UNIB01","seq":{i},"water_cm":142.5,"pad":"'
    return (isi + "x" * (UKURAN - len(isi) - 2) + '"}').encode()


def percentile(data: list[float], p: float) -> float | None:
    if not data:
        return None
    d = sorted(data)
    k = (len(d) - 1) * p / 100
    f = int(k)
    c = min(f + 1, len(d) - 1)
    return d[f] + (d[c] - d[f]) * (k - f)


async def bench_http(url: str, n: int, keep_alive: bool) -> list[float | None]:
    hasil = []
    async with httpx.AsyncClient(timeout=BATAS, trust_env=False) as tetap:
        for i in range(n):
            # Klien dibuat sebelum stopwatch, supaya yang diukur hanya jaringan.
            klien = tetap if keep_alive else httpx.AsyncClient(timeout=BATAS, trust_env=False)
            kepala = {} if keep_alive else {"Connection": "close"}
            t0 = time.perf_counter()
            try:
                r = await asyncio.wait_for(klien.post(url, content=payload(i), headers=kepala),
                                           BATAS)
                dt = (time.perf_counter() - t0) * 1000
                hasil.append(dt if r.status_code == 201 else None)
            except (httpx.HTTPError, asyncio.TimeoutError, OSError):
                hasil.append(None)
            finally:
                if not keep_alive:
                    await klien.aclose()
    return hasil


def bench_mqtt(host: str, port: int, n: int, qos: int) -> list[float | None]:
    """QoS 1 diukur sampai PUBACK. QoS 0 tidak punya balasan, jadi diukur sampai
    pesannya sendiri kembali lewat langganan ke topik yang sama."""
    topik = f"bench/{os.getpid()}/{qos}"
    tiba: dict[bytes, threading.Event] = {}
    siap = threading.Event()
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"bench{os.getpid()}{qos}")
    c.on_message = lambda _c, _u, m: tiba[m.payload].set() if m.payload in tiba else None
    c.on_subscribe = lambda *_: siap.set()
    c.on_connect = lambda *_: c.subscribe(topik, 0) if qos == 0 else siap.set()
    c.connect_async(host, port, keepalive=60)
    c.loop_start()
    hasil = []
    try:
        if not siap.wait(30):
            return [None] * n
        for i in range(n):
            data = payload(i)
            tiba[data] = threading.Event()
            t0 = time.perf_counter()
            info = c.publish(topik, data, qos=qos)
            if qos == 0:
                ok = tiba[data].wait(BATAS)
            else:
                try:
                    info.wait_for_publish(BATAS)
                    ok = info.is_published()
                except (RuntimeError, ValueError):
                    ok = False
            hasil.append((time.perf_counter() - t0) * 1000 if ok else None)
    finally:
        c.disconnect()
        c.loop_stop()
    return hasil


async def bench_coap(host: str, port: int, n: int, confirmable: bool) -> list[float | None]:
    ctx = await aiocoap.Context.create_client_context()
    tuning = aiocoap.Reliable if confirmable else aiocoap.Unreliable
    hasil = []
    for i in range(n):
        req = aiocoap.Message(code=aiocoap.POST, uri=f"coap://{host}:{port}/sensor/water",
                              payload=payload(i), content_format=50, transport_tuning=tuning)
        t0 = time.perf_counter()
        try:
            r = await asyncio.wait_for(ctx.request(req).response, timeout=BATAS)
            hasil.append((time.perf_counter() - t0) * 1000 if r.code.is_successful() else None)
        except (asyncio.TimeoutError, aiocoap.error.Error, OSError):
            hasil.append(None)
    await ctx.shutdown()
    return hasil


def tulis(path: str, kepala: list[str], baris: list[list]) -> None:
    baru = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if baru:
            w.writerow(kepala)
        w.writerows(baris)


def bulat(x: float | None) -> float | str:
    return "" if x is None else round(x, 2)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--http-host", default="127.0.0.1")
    p.add_argument("--http-port", type=int, default=8000)
    p.add_argument("--mqtt-host", default="127.0.0.1")
    p.add_argument("--mqtt-port", type=int, default=1883)
    p.add_argument("--coap-host", default="127.0.0.1")
    p.add_argument("--coap-port", type=int, default=5683)
    p.add_argument("--samples", type=int, default=30)
    p.add_argument("--label", required=True)
    p.add_argument("--out", default="benchmark_results.csv")
    p.add_argument("--raw", default="benchmark_raw.csv")
    a = p.parse_args()
    url, n = f"http://{a.http_host}:{a.http_port}/telemetry", a.samples
    uji = {
        "HTTP POST (Close)": lambda: asyncio.run(bench_http(url, n, False)),
        "HTTP POST (Keep-Alive)": lambda: asyncio.run(bench_http(url, n, True)),
        "MQTT QoS 0": lambda: bench_mqtt(a.mqtt_host, a.mqtt_port, n, 0),
        "MQTT QoS 1": lambda: bench_mqtt(a.mqtt_host, a.mqtt_port, n, 1),
        "CoAP CON": lambda: asyncio.run(bench_coap(a.coap_host, a.coap_port, n, True)),
        "CoAP NON": lambda: asyncio.run(bench_coap(a.coap_host, a.coap_port, n, False)),
    }
    print(f"=== {a.label}: {n} sampel, payload {len(payload(0))} byte, batas {BATAS} s", flush=True)
    for nama, jalan in uji.items():
        semua = jalan()
        ok = [x for x in semua if x is not None]
        mean = sum(ok) / len(ok) if ok else None
        baris = [a.label, nama, n, len(ok), round(len(ok) / n * 100, 1), bulat(mean),
                 bulat(percentile(ok, 50)), bulat(percentile(ok, 95)), HEADER[nama]]
        tulis(a.out, ["label", "protocol", "samples", "success", "delivery_pct", "mean_ms",
                      "p50_ms", "p95_ms", "app_hdr_bytes"], [baris])
        tulis(a.raw, ["label", "protocol", "i", "rtt_ms"],
              [[a.label, nama, i, bulat(x)] for i, x in enumerate(semua)])
        print(f"{nama:24s} sukses={baris[4]:5}% mean={baris[5]} p50={baris[6]} p95={baris[7]}",
              flush=True)


if __name__ == "__main__":
    main()

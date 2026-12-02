"""Uji sungguhan Eksperimen 1 dan 3 di laptop, tanpa Docker.

Log disimpan di folder hasil_uji/. Lama uji sekitar 2 menit.
"""
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import cbor2

ROOT = Path(__file__).resolve().parent.parent
HASIL = ROOT / "hasil_uji"
HASIL.mkdir(exist_ok=True)


def mulai(nama_log: str, *cmd: str, mode: str = "w") -> subprocess.Popen:
    berkas = open(HASIL / nama_log, mode, encoding="utf-8")
    return subprocess.Popen([sys.executable, "-u", *cmd], cwd=ROOT,
                            stdout=berkas, stderr=subprocess.STDOUT)


def henti(p: subprocess.Popen) -> None:
    p.kill()
    p.wait()


def catat(pesan: str) -> None:
    print(time.strftime("%H:%M:%S"), pesan, flush=True)


def eksperimen_1(data: Path) -> None:
    catat("EKSPERIMEN 1: baca 20 rekaman")
    sender = mulai("eks1_sender.log", "simulated_sender.py", "--mode", "tcp")
    try:
        time.sleep(1)
        gw = mulai("eks1_gateway.log", "gateway_service.py", "--port",
                   "socket://127.0.0.1:7777", "--data-dir", str(data), "--max-records", "20")
        try:
            gw.wait(timeout=90)
        finally:
            henti(gw)
    finally:
        henti(sender)
    arsip = data / "telemetry_archive.cbor"
    rekaman = []
    with open(arsip, "rb") as f:
        while f.tell() < arsip.stat().st_size:
            rekaman.append(cbor2.load(f))
    shutil.copy(arsip, HASIL / arsip.name)
    catat(f"arsip CBOR: {len(rekaman)} rekaman, {arsip.stat().st_size} byte")
    assert len(rekaman) == 20


def eksperimen_3(data: Path) -> None:
    broker = mulai("eks3_broker.log", "uji_tanpa_docker/mini_broker.py")
    sender = mulai("eks3_sender.log", "simulated_sender.py", "--mode", "tcp")
    time.sleep(1)
    gw = mulai("eks3_gateway.log", "gateway_service.py", "--port",
               "socket://127.0.0.1:7777", "--mqtt-host", "127.0.0.1", "--data-dir", str(data))
    try:
        catat("EKSPERIMEN 3: startup normal")
        time.sleep(15)
        catat("sumber serial DIPUTUS 10 detik")
        henti(sender)
        time.sleep(10)
        catat("sumber serial DISAMBUNG lagi")
        sender = mulai("eks3_sender.log", "simulated_sender.py", "--mode", "tcp", mode="a")
        time.sleep(15)
        catat("broker DIMATIKAN 10 detik (uji C6)")
        henti(broker)
        time.sleep(10)
        catat("broker DIHIDUPKAN lagi")
        broker = mulai("eks3_broker.log", "uji_tanpa_docker/mini_broker.py", mode="a")
        time.sleep(15)
        assert gw.poll() is None, "gateway ikut mati"
        catat("gateway tetap hidup sampai akhir uji (proses tidak pernah restart)")
    finally:
        for p in (gw, sender, broker):
            henti(p)
    teks = (HASIL / "eks3_broker.log").read_text(encoding="utf-8")
    seq = [int(s) for s in re.findall(r"/proto \d+B seq=(\d+)", teks)]
    catat(f"seq diterima broker: {seq}")
    assert seq == list(range(1, len(seq) + 1)), "ada paket hilang, ganda, atau tidak urut"
    catat(f"{len(seq)} paket diterima lengkap, urut, tidak ada yang ganda")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        eksperimen_1(Path(t) / "eks1")
        eksperimen_3(Path(t) / "eks3")

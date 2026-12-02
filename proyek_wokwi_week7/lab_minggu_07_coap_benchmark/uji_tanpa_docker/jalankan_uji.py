"""Jalankan Eksperimen 1 dan 2 di laptop tanpa Docker (sekitar 15 menit)."""
import argparse
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HASIL = ROOT / "hasil_uji"
SKENARIO = [("A_baseline_0loss_0ms", 0, 0, 0), ("B_cellular_5loss_100ms", 100, 20, 5),
            ("C_poor_15loss_200ms", 200, 50, 15)]


def mulai(log: str, *cmd: str) -> subprocess.Popen:
    f = open(HASIL / log, "w", encoding="utf-8")
    return subprocess.Popen([sys.executable, "-u", *cmd], cwd=ROOT, stdout=f,
                            stderr=subprocess.STDOUT)


def henti(p: subprocess.Popen) -> None:
    p.kill()
    p.wait()


def klien(f, *arg: str) -> None:
    cmd = ["coap_client_demo.py", *arg]
    r = subprocess.run([sys.executable, *cmd], cwd=ROOT, text=True, capture_output=True, timeout=60)
    f.write(f"$ python {' '.join(cmd)}\n{r.stdout}{r.stderr}\n")
    f.flush()
    if r.returncode:
        raise SystemExit(f"gagal: {cmd}\n{r.stderr}")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--samples", type=int, default=100)
    a = p.parse_args()
    HASIL.mkdir(exist_ok=True)
    for nama in ("benchmark_results.csv", "benchmark_raw.csv"):
        (HASIL / nama).unlink(missing_ok=True)
    server = [mulai("server_http.log", "-m", "uvicorn", "http_server:app", "--port", "8000",
                    "--log-level", "warning"),
              mulai("server_mqtt.log", "uji_tanpa_docker/mini_broker.py"),
              mulai("server_coap.log", "coap_server.py", "--bind", "127.0.0.1")]
    try:
        time.sleep(4)
        with open(HASIL / "eks1_coap.log", "w", encoding="utf-8") as f:
            klien(f, "--mode", "discover")
            klien(f, "--mode", "get")
            klien(f, "--mode", "get", "--non")
            klien(f, "--mode", "put", "--payload", "ON")
            klien(f, "--mode", "observe", "--count", "5")
            klien(f, "--mode", "battery-get")
            klien(f, "--mode", "battery-put", "--payload", '{"low_batt_v": 3.8}')
            klien(f, "--mode", "battery-get")
            klien(f, "--mode", "battery-put", "--payload", '{"low_batt_v": 9}')
        with open(HASIL / "eks2_benchmark.log", "w", encoding="utf-8") as f:
            for label, delay, jitter, loss in SKENARIO:
                emu = mulai(f"emulator_{label[0]}.log", "uji_tanpa_docker/net_emulator.py",
                            "--delay", str(delay), "--jitter", str(jitter), "--loss", str(loss))
                try:
                    time.sleep(2)
                    subprocess.run([sys.executable, "-u", "benchmark_protocols.py",
                                    "--http-port", "18000", "--mqtt-port", "11883",
                                    "--coap-port", "15683", "--samples", str(a.samples),
                                    "--label", label, "--out", str(HASIL / "benchmark_results.csv"),
                                    "--raw", str(HASIL / "benchmark_raw.csv")],
                                   cwd=ROOT, stdout=f, stderr=subprocess.STDOUT, check=True)
                finally:
                    henti(emu)
    finally:
        for s in server:
            henti(s)
    print("selesai")


if __name__ == "__main__":
    main()

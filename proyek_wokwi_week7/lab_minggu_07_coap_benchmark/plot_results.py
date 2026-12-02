"""C3: dua grafik batang dari benchmark_results.csv."""
import csv
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

BIRU, JINGGA = "#257de0", "#f47230"
TANGGA = ["#84b9f3", "#257de0", "#0e3d7e"]  # makin gelap = jaringan makin buruk
TINTA, TINTA2, GARIS = "#191919", "#666666", "#e7e7e7"
JUDUL = {"A": "A: tanpa gangguan", "B": "B: loss 5%, delay 100 ms", "C": "C: loss 15%, delay 200 ms"}

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "text.color": TINTA,
                     "axes.labelcolor": TINTA2, "xtick.color": TINTA2, "ytick.color": TINTA,
                     "axes.edgecolor": "#c2c2c2"})


def rapi(ax) -> None:
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="x", color=GARIS, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)


def main() -> None:
    sumber = Path(sys.argv[1] if len(sys.argv) > 1 else "benchmark_results.csv")
    keluar = Path(sys.argv[2] if len(sys.argv) > 2 else ".")
    with open(sumber, encoding="utf-8") as f:
        data = list(csv.DictReader(f))
    skenario = sorted({d["label"][0] for d in data})
    protokol = list(dict.fromkeys(d["protocol"] for d in data))
    ambil = {(d["label"][0], d["protocol"]): d for d in data}
    angka = lambda s, p, k: float(ambil[s, p][k] or 0)

    # (a) P50 vs P95, satu panel per skenario karena rentang nilainya jauh berbeda.
    fig, axs = plt.subplots(len(skenario), 1, figsize=(7, 8.6))
    for ax, s in zip(axs, skenario):
        for i, p in enumerate(protokol):
            for geser, kunci, warna in ((-0.19, "p50_ms", BIRU), (0.19, "p95_ms", JINGGA)):
                v = angka(s, p, kunci)
                ax.barh(i + geser, v, height=0.34, color=warna)
                ax.text(v, i + geser, f" {v:,.1f}" if s == "A" else f" {v:,.0f}",
                        va="center", fontsize=8, color=TINTA)
        ax.set_yticks(range(len(protokol)), protokol)
        ax.invert_yaxis()
        ax.margins(x=0.12)
        ax.set_title(JUDUL[s], loc="left", fontsize=10, fontweight="bold")
        rapi(ax)
    axs[-1].set_xlabel("RTT (ms). Skala tiap panel berbeda.")
    fig.legend([plt.Rectangle((0, 0), 1, 1, color=c) for c in (BIRU, JINGGA)],
               ["P50 (median)", "P95"], loc="upper right", ncol=2, frameon=False)
    fig.suptitle("P50 dan P95 RTT tiap protokol", x=0.02, ha="left", fontsize=12, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.98))
    fig.savefig(keluar / "grafik_p50_p95.png", dpi=170)

    # (b) Delivery Ratio.
    fig, ax = plt.subplots(figsize=(7, 4.8))
    for j, s in enumerate(skenario):
        for i, p in enumerate(protokol):
            v = angka(s, p, "delivery_pct")
            y = i + (j - 1) * 0.27
            ax.barh(y, v, height=0.24, color=TANGGA[j])
            ax.text(v, y, f" {v:.0f}%", va="center", fontsize=8, color=TINTA)
    ax.set_yticks(range(len(protokol)), protokol)
    ax.invert_yaxis()
    ax.set_xlim(0, 110)
    ax.set_xlabel("Pesan yang berhasil (%) dalam batas 4,5 detik")
    rapi(ax)
    fig.legend([plt.Rectangle((0, 0), 1, 1, color=c) for c in TANGGA],
               [JUDUL[s] for s in skenario], loc="lower center", ncol=3, frameon=False, fontsize=8)
    fig.suptitle("Delivery Ratio tiap protokol", x=0.02, ha="left", fontsize=12, fontweight="bold")
    fig.tight_layout(rect=(0, 0.06, 1, 0.98))
    fig.savefig(keluar / "grafik_delivery_ratio.png", dpi=170)


if __name__ == "__main__":
    main()

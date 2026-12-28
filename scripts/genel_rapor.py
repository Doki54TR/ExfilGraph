"""Genel raporu derler: kayıtlı sonuçlardan şekiller, reports/genel_rapor.md -> reports/ExfilGraph_Genel_Rapor.pdf.

    pip install markdown matplotlib
    python scripts/genel_rapor.py --tarayici "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"

Veri arşivi gerekmez. Tarayıcı (Edge ya da Chrome) yalnızca HTML'yi PDF'e basar.
"""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import markdown
import matplotlib
import numpy as np

matplotlib.use("svg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
FIGURES = REPORTS / "sekiller"
TLS, QUIC, DOH, INK, SOFT, GRID = "#257de0", "#f47230", "#00b894", "#191919", "#666666", "#e4e4e4"
COLORS = {"exfil_tls": ("TLS", TLS), "exfil_quic": ("QUIC", QUIC), "exfil_doh": ("DoH", DOH)}
CSS = """
@page { size: A4; margin: 18mm 18mm 18mm 18mm; @bottom-center { content: counter(page) " / " counter(pages); font: 8.5pt Cambria, Georgia, serif; color: #666; } }
body { font: 10.2pt/1.42 Cambria, Georgia, serif; font-variant-numeric: lining-nums; color: #191919; margin: 0; }
h1 { font-size: 18pt; line-height: 1.25; text-align: center; margin: 0 0 4mm; }
h1 + p, h1 + p + p { text-align: center; margin: 0 0 1.5mm; }
h2 { font-size: 13pt; margin: 7mm 0 2mm; break-after: avoid; } h3 { font-size: 11pt; margin: 4.5mm 0 1.5mm; break-after: avoid; }
p { margin: 0 0 2.6mm; } li { margin-bottom: 1mm; } ul, ol { margin: 0 0 3mm; padding-left: 6mm; }
blockquote { margin: 4mm 6mm; padding: 0; font-size: 9.7pt; } a { color: #1a5fae; text-decoration: none; overflow-wrap: anywhere; }
table { border-collapse: collapse; width: 100%; font-size: 8.8pt; line-height: 1.35; margin: 1mm 0 4.5mm; break-inside: avoid; }
th { border-top: 1.2px solid #191919; border-bottom: .8px solid #191919; text-align: left; padding: 1.2mm 1.6mm; }
td { border-bottom: .5px solid #dcdcdc; padding: 1mm 1.6mm; vertical-align: top; } tbody tr:last-child td { border-bottom: 1.2px solid #191919; }
code { font: 8.8pt Consolas, monospace; } img { display: block; margin: 2mm auto 1mm; max-width: 100%; }
p:has(> img) { break-inside: avoid; break-after: avoid; margin: 0; } p.baslik { font-size: 9pt; color: #333; break-after: avoid; margin: 3mm 0 1mm; }
p.sekil { font-size: 9pt; color: #333; text-align: center; margin: 0 0 5mm; } p.formul { text-align: center; font-style: italic; margin: 2mm 0 3mm; }
"""


def load(name):
    return json.loads((REPORTS / name).read_text(encoding="utf-8"))


def axes(width, height, limit, label):
    figure, ax = plt.subplots(figsize=(width, height))
    ax.set_xlim(0, limit)
    ax.set_xlabel(label, color=SOFT)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.spines[["top", "right", "bottom"]].set_visible(False)
    ax.spines["left"].set_color("#b5b5b5")
    ax.tick_params(length=0, colors=INK)
    return figure, ax


def save(figure, name):
    figure.savefig(FIGURES / name, bbox_inches="tight", metadata={"Date": None})
    plt.close(figure)


def p7_figure():
    """Türe göre olay recall'u ve kesin (Clopper-Pearson) aralığı."""
    from scipy.stats import beta
    first = load("faz4/p7/p7_sonuc.json")
    figure, ax = axes(6.2, 2.1, 100, "Yakalanan olay (%)")
    rows = [(COLORS[k][0], v["yakalanan"], v["olay"], COLORS[k][1]) for k, v in first["ilk_alarm"].items()]
    rows.append(("Toplam", first["genel"]["olay_yakalanan"], first["genel"]["olay"], INK))
    for i, (name, k, n, color) in enumerate(rows):
        low, high = beta.ppf(0.025, k, n - k + 1), beta.ppf(0.975, k + 1, n - k) if k < n else 1.0
        ax.plot([100 * low, 100 * high], [i, i], color=color, linewidth=2, solid_capstyle="round")
        ax.plot(100 * k / n, i, "o", color=color, markersize=8, markeredgecolor="white", markeredgewidth=1.5, clip_on=False, zorder=3)
        ax.text(100 * low - 2, i, f"{k} / {n}", ha="right", va="center", color=INK)
    ax.axvline(95, color=SOFT, linewidth=1.5, dashes=(4, 2.7))
    ax.text(94, -0.62, "hedef %95", ha="right", va="center", color=SOFT)
    ax.set_yticks(range(len(rows)), [r[0] for r in rows])
    ax.set_ylim(len(rows) - 0.5, -0.95)
    save(figure, "p7_olay_recall.svg")


def gnn_figure():
    """P4 kollarının birleşik AP'si; A için üç tohumun ortalaması."""
    p4 = load("faz4/p4_gnn.json")
    arms = {"A (XGBoost + skor birikimi)": float(np.mean(p4["karar"]["a_ap"])),
            **{NAMES[k]: v["genel"]["ap"] for k, v in p4["sonuclar"]["birikimli"].items()}}
    rows = sorted(arms.items(), key=lambda r: -r[1])
    figure, ax = axes(6.2, 2.6, 1, "Ortalama kesinlik (AP)")
    for i, (name, value) in enumerate(rows):
        ax.barh(i, value, height=0.58, color=TLS if name.startswith("A (") else "#a9a9a9")
        ax.text(value + 0.012, i, f"{value:.3f}".replace(".", ","), va="center", color=INK)
    ax.set_yticks(range(len(rows)), [r[0] for r in rows])
    ax.set_xticks(np.arange(0, 1.01, 0.2), [f"{t:.1f}".replace(".", ",") for t in np.arange(0, 1.01, 0.2)])
    ax.invert_yaxis()
    save(figure, "p4_gnn_ap.svg")


def evasion_figure():
    """Bozma koluna göre yakalanan olay (3 tohum ortalaması), türlere bölünmüş."""
    arms = load("faz5/kacinma.json")["kollar"]
    names = {"bozmasiz": "Bozmasız", "dolgu_giden_100": "Giden dolgu, 100 bayt", "dolgu_giden_600": "Giden dolgu, 600 bayt",
             "dolgu_gelen_100": "Yanıt dolgusu, 100 bayt", "dolgu_gelen_600": "Yanıt dolgusu, 600 bayt", "titresim_30": "Titreşim, 30 sn",
             "titresim_120": "Titreşim, 120 sn", "titresim_300": "Titreşim, 300 sn", "birlikte_300_120": "İki yönde 300 bayt + 120 sn"}
    figure, ax = axes(6.2, 3.4, 72, "Yakalanan olay (72 üzerinden)")
    for i, arm in enumerate(names):
        left = 0.0
        for kind in ("exfil_doh", "exfil_tls", "exfil_quic"):
            value = float(np.mean(arms[arm]["tur_olay"][kind]))
            ax.barh(i, value, left=left, height=0.6, color=COLORS[kind][1], edgecolor="white", linewidth=1.5, label=COLORS[kind][0] if i == 0 else None)
            left += value
        ax.text(left + 0.8, i, f"{left:.1f}".replace(".", ",").removesuffix(",0"), va="center", color=INK)
    ax.set_yticks(range(len(names)), names.values())
    ax.set_xticks(range(0, 73, 12))
    ax.invert_yaxis()
    ax.legend(loc="lower center", bbox_to_anchor=(0.4, 1.0), ncol=3, frameon=False, handlelength=1, handleheight=1)
    save(figure, "faz5_kacinma.svg")


NAMES = {"mlp": "MLP", "mlp_gecmissiz": "MLP, geçmiş özellikleri yok", "graf": "Graf", "gru": "GRU", "graf+gru": "Graf + GRU",
         "gru_gecmissiz": "GRU, geçmiş özellikleri yok", "graf+gru_gecmissiz": "Graf + GRU, geçmiş özellikleri yok"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tarayici", required=True)
    args = parser.parse_args()
    FIGURES.mkdir(exist_ok=True)
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8.5, "svg.hashsalt": "exfilgraph"})
    p7_figure(), gnn_figure(), evasion_figure()
    source = (REPORTS / "genel_rapor.md").read_text(encoding="utf-8")
    body = markdown.markdown(source, extensions=["tables", "attr_list", "sane_lists"])
    base = REPORTS.as_uri() + "/"
    page = f'<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8"><base href="{base}"><title>ExfilGraph Genel Raporu</title><style>{CSS}</style></head><body>{body}</body></html>'
    out = REPORTS / "ExfilGraph_Genel_Rapor.pdf"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        html, pdf = Path(folder) / "rapor.html", Path(folder) / "rapor.pdf"
        html.write_text(page, encoding="utf-8")
        subprocess.run([args.tarayici, "--headless", "--disable-gpu", f"--user-data-dir={folder}/profil", "--no-pdf-header-footer",
                        f"--print-to-pdf={pdf}", html.as_uri()], check=True, capture_output=True, timeout=120)
        out.write_bytes(pdf.read_bytes())
    print(out.name, out.stat().st_size, "bayt")


if __name__ == "__main__":
    sys.exit(main())

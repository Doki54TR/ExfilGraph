"""Faz 5: donmuş modelin hız ölçümü, kayıtlı P7 koşularında (reports/faz5_raporu.md).

    python scripts/faz5_hiz.py    # reports/faz5/hiz.json; varsa üzerine yazmaz

Tek süreç, tek iş parçacığı. Başka ağır iş çalışırken ölçülmemelidir. PCAP'ler yalnızca okunur.
"""
import json
import os
import platform
import sys
import time
from importlib.metadata import version
from pathlib import Path

for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[name] = "1"  # numpy ve xgboost yüklenmeden önce

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
from exfilgraph.alt_edges import load_flows  # noqa: E402
from exfilgraph.analysis import edge_table  # noqa: E402
from exfilgraph.donmus import FrozenModel  # noqa: E402
from exfilgraph.flows import read_flows  # noqa: E402
from exfilgraph.verify import INTERNAL  # noqa: E402
from faz4_p5 import SPEC  # noqa: E402
from faz4_p7 import FROZEN, IDS, check_frozen  # noqa: E402

BASE = ROOT / "data/synthetic/havuz_v2_p7"
OUT = ROOT / "reports/faz5/hiz.json"
RUNS, REPEATS, PCAP_RUNS, TARGET_MS = 8, 20, 6, 50.0  # tekrar yalnız çıkarımda; özellik hesabı koşu başına ~20 sn


def clock(work, *args):
    start = time.perf_counter()
    result = work(*args)
    return (time.perf_counter() - start) * 1000, result


def stats(values) -> dict:
    return {"medyan": float(np.median(values)), "p95": float(np.percentile(values, 95)), "en_cok": float(np.max(values)), "olcum": len(values)}


def main():
    if OUT.exists():
        raise SystemExit(f"{OUT} zaten var; üzerine yazılmaz.")
    check_frozen()
    model = FrozenModel.load(FROZEN)
    model.trees.set_params(n_jobs=1)
    runs = [f"p7_{i:02d}" for i in range(1, RUNS + 1)]
    flows = {r: load_flows(BASE / r) for r in runs}

    def table_of(f, run):
        return edge_table(f, SPEC[0], SPEC[1], run, "hiz", SPEC[2]).sort_values(IDS, ignore_index=True)

    small = flows[runs[0]].head(60)
    model.score(table_of(small, runs[0]))  # ısınma
    infer, features, total, count, windows, edges = [], [], [], 0, 0, 0
    for run in runs:
        f = flows[run]
        first, last = int(f["window"].min()), int(f["window"].max())
        # Bütün koşu (1 saat) baştan hesaplanır: bugünkü kodda yeni bir pencerenin bedeli budur.
        spent, table = clock(table_of, f, run)
        mine = [clock(model.score, table)[0] for _ in range(REPEATS)]
        features.append(spent), infer.extend(mine), total.append(spent + float(np.median(mine)))
        count, windows, edges = count + len(f), windows + last - first + 1, edges + len(table)
    whole = sum(total) / 1000
    parse_s, packets, parsed = [], 0, 0
    for run in runs[:PCAP_RUNS]:
        conf = json.loads((BASE / run / "senaryo.json").read_text(encoding="utf-8"))
        ms, f = clock(read_flows, BASE / run / "trafik.pcap.gz", INTERNAL, SPEC[0], frozenset(conf["cozumleyiciler"]))
        parse_s.append(ms / 1000)
        packets, parsed = packets + f.attrs["packets"], parsed + len(f)
    cpu = next((line.split(":")[1].strip() for line in open("/proc/cpuinfo") if line.startswith("model name")), platform.processor())
    peak = next(int(line.split()[1]) / 1024 for line in open("/proc/self/status") if line.startswith("VmHWM"))
    report = {
        "ortam": {"islemci": cpu, "sistem": platform.platform(), "python": platform.python_version(), "is_parcacigi": 1,
                  **{p: version(p) for p in ("numpy", "pandas", "xgboost")}},
        "veri": {"kosu": len(runs), "akis_dilimi": count, "pencere": windows, "kenar": edges, "cikarim_tekrari": REPEATS},
        "cikarim_ms": {"aciklama": "ölçekleme + ağaçlar + skor birikimi; 1 saatlik tablonun tamamı", **stats(infer)},
        "ozellik_ms": {"aciklama": "akış tablosundan özellikler; 1 saatlik geçmişin tamamı", **stats(features)},
        "uctan_uca_ms": {"aciklama": "özellik + çıkarım; yeni pencerede bütün geçmiş baştan hesaplanırsa gecikme", **stats(total)},
        "pencere_basina_ms": {"aciklama": "toplu işlemede ortalama", "deger": whole * 1000 / windows},
        "akis_dilimi_saniye": count / whole,
        "pcap_okuma": {"kosu": PCAP_RUNS, "paket": packets, "paket_saniye": packets / sum(parse_s), "akis_dilimi_saniye": parsed / sum(parse_s),
                       "saniye_kosu_basina": float(np.mean(parse_s))},
        "bellek_en_cok_mib": peak,
        "hedef_50ms": {"cikarim": bool(np.percentile(infer, 95) < TARGET_MS), "uctan_uca": bool(np.max(total) < TARGET_MS)},
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

"""Faz 4 P2: senaryo ipucu ablasyonları (docs/06_faz4_plani.md, bölüm 7).

    python scripts/faz4_p2.py            # reports/faz4/p2_ablasyon.json ve p2_skorlar.parquet
    python scripts/faz4_p2.py --deneme   # 2 kat, 2 deney; dosya yazmaz

Referans: XGBoost `session`, 200 sabit ağaç. Yalnızca 10 geliştirme koşusu okunur; `v2_test_*` dosyaları açılmaz.
"""
import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from importlib.metadata import version
from itertools import combinations
from multiprocessing import get_context
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")  # paralellik süreç düzeyinde
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
from exfilgraph import dataset  # noqa: E402
from exfilgraph.dataset import DURATION, read_manifest  # noqa: E402
from exfilgraph.faz4 import DEV_RUNS, OUT, POOL, leak_schedule, load_dev, nested_fold, summarize  # noqa: E402
from faz4_p1 import learn_tree  # noqa: E402

SPEC, TREES = (300, "session", 12), 200
FAMILIES = {"periyodiklik": ("periodicity", "long_periodicity"),  # sıra, onaylanan karar sırasıdır
            "yanit_boyutu": ("size_down_mean", "size_down_std", "bytes_down"),
            "doh_suresi": DURATION}
REFERENCE, DOH_ONLY = "referans", "tani_sure_yalniz_doh"
EXCLUDE = {REFERENCE: (),
           **{"+".join(c): tuple(f for n in c for f in FAMILIES[n]) for k in (1, 2, 3) for c in combinations(FAMILIES, k)},
           "tani_genis_periyodiklik": (*FAMILIES["periyodiklik"], "long_interval", "iat_mean", "iat_std"),
           "tani_genis_yanit": (*FAMILIES["yanit_boyutu"], "pkts_down", "uplink_ratio", "dst_uplink_ratio", "host_uplink_ratio"),
           DOH_ONLY: ()}
EXTRA_SEEDS = (1, 2)
MAX_LOSS, MIN_RUNS = 0.02, 8
_TABLE = {}


def without_doh_duration(table):
    """Süreyi yalnızca DoH kenarlarında siler; `ch_doh` modelde olduğundan boşluk yeni bilgi vermez."""
    return table.assign(**{c: table[c].mask(table["ch_doh"] > 0) for c in DURATION})


def loss_against(reference, result):
    """Birleşik AP kaybı ve koşu içi AP'si referansın altına düşen sızıntılı koşu sayısı."""
    pairs = [(a["kosu"], a["ap"] - b["ap"]) for a, b in zip(reference["kosular"], result["kosular"], strict=True) if a["ap"] is not None]
    loss = reference["genel"]["ap"] - result["genel"]["ap"]
    worse = sum(d > 0 for _, d in pairs)
    return {"ap_kaybi": loss, "kotulesen_kosu": worse, "sizintili_kosu": len(pairs), "kosu_kayiplari": dict(pairs),
            "kayip_sayilir": bool(loss > MAX_LOSS and worse >= MIN_RUNS)}


def decide(losses):
    """Sıralı karar: her aday, daha önce çıkarılanlarla birlikte ve hep ilk referansa göre ölçülür."""
    removed, steps = [], []
    for family in FAMILIES:
        name = "+".join([*removed, family])
        keep = losses[name]["kayip_sayilir"]
        steps.append({"aile": family, "olculen": name, "ap_kaybi": losses[name]["ap_kaybi"],
                      "kotulesen_kosu": losses[name]["kotulesen_kosu"], "karar": "kalır" if keep else "çıkarılır"})
        if not keep:
            removed.append(family)
    return {"adimlar": steps, "cikarilan": removed}


def once(function):
    """Özellik istatistiği ablasyona bağlı değildir; aynı eğitim koşuları için bir kez hesaplanır."""
    memory = {}

    def cached(table, **options):
        key = (tuple(table["run"].unique()), len(table), int(table[DURATION[0]].isna().sum()), *options.items())  # boş süre: DoH tanısı
        if key not in memory:
            memory[key] = function(table, **options)
        return memory[key]
    return cached


def start(table):
    _TABLE["t"] = table
    dataset.feature_report, dataset.correlated_pairs = once(dataset.feature_report), once(dataset.correlated_pairs)


def jobs(trials, outer):
    return {t: job(*t, outer) for t in trials}


def job(name, seed, outer):
    began = time.perf_counter()
    table = without_doh_duration(_TABLE["t"]) if name == DOH_ONLY else _TABLE["t"]
    fold = nested_fold(table, outer, lambda *a: learn_tree(SPEC[1], *a, fixed=TREES, exclude=EXCLUDE[name], seed=seed))
    return {k: v for k, v in fold.items() if k not in ("ic_tablo", "ic_skor")} | {"sure_s": round(time.perf_counter() - began, 1)}


def check_reference(folds):
    """P1'de kaydedilen 200 ağaçlı skorlarla birebir aynı olmalı; değilse karşılaştırma geçersizdir."""
    saved = pd.read_parquet(OUT / "p1_ek_sabit_agac_skorlar.parquet").query("model == @m and duzey == 'session'", local_dict={"m": f"xgb{TREES}"})
    for f in folds:
        old = saved[saved["run"] == f["kosu"]]
        if not (np.array_equal(old["key"], f["tablo"]["key"]) and np.array_equal(old["skor"], f["skor"]) and (old["esik"] == f["esik"]).all()):
            raise SystemExit(f"{f['kosu']}: referans P1 skorlarını yinelemiyor; sonuç yazılmadı.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--deneme", action="store_true")
    parser.add_argument("--isci", type=int, default=6)
    args = parser.parse_args()
    target, scores_path = OUT / "p2_ablasyon.json", OUT / "p2_skorlar.parquet"
    if not args.deneme and (target.exists() or scores_path.exists()):
        raise SystemExit(f"{target.parent}: P2 sonucu zaten var; üzerine yazılmaz.")
    clock, run_s = time.perf_counter(), read_manifest(POOL)["sure_s"]
    table = load_dev([SPEC], workers=args.isci)[SPEC]
    runs = DEV_RUNS[:2] if args.deneme else DEV_RUNS
    trials = [(n, 0) for n in EXCLUDE] + [(n, s) for s in EXTRA_SEEDS for n in (REFERENCE, *FAMILIES)]
    if args.deneme:
        trials = [(REFERENCE, 0), (DOH_ONLY, 0)]
    print(f"{len(trials)} deney, koşular: {sorted(set(table.run))}", flush=True)
    lognormal, results, saved = leak_schedule(runs), {}, []
    with ProcessPoolExecutor(args.isci, mp_context=get_context("spawn"), initializer=start, initargs=(table,)) as pool:
        waiting = [(r, pool.submit(jobs, trials[i::2], r)) for r in runs for i in (0, 1)]
        done = {(t, r): fold for r, f in waiting for t, fold in f.result().items()}
        for name, seed in trials:
            folds = [done[(name, seed), r] for r in runs]
            if (name, seed) == (REFERENCE, 0):
                check_reference(folds)
                print("referans P1 ile birebir aynı", flush=True)
            r = results[name, seed] = summarize(folds, run_s, lognormal)
            saved += [f["tablo"][["run", "w", "src_ip", "dst_ip", "key", "y", "label_raw"]].assign(deney=name, tohum=seed, skor=f["skor"], esik=f["esik"]) for f in folds]
            g, hard = r["genel"], r["zor_negatif"]["log_normal"]
            print(f"{name:42} t{seed} AP {g['ap']:.3f} R {g['recall']:.3f} FP {g['fp']} log-normal {hard['yanlis_alarm']}/{hard['kenar']} "
                  f"olay {g['olay_yakalanan']}/{g['olay']} [{time.perf_counter() - clock:.0f} sn]", flush=True)
    if args.deneme:
        return
    losses = {n: loss_against(results[REFERENCE, 0], results[n, 0]) for n in EXCLUDE if n != REFERENCE}
    seeds = {n: {str(s): loss_against(results[REFERENCE, s], results[n, s]) for s in (0, *EXTRA_SEEDS)} for n in FAMILIES}
    decision = decide(losses)
    print(json.dumps(decision, ensure_ascii=False, indent=1))
    pd.concat(saved, ignore_index=True).to_parquet(scores_path, index=False)
    report = {"protokol": "docs/06_faz4_plani.md, bölüm 7", "kosular": list(runs), "referans": f"xgb{TREES}/session", "cikarilan_ozellikler": EXCLUDE,
              "sure_s": round(time.perf_counter() - clock), "surumler": {p: version(p) for p in ("numpy", "pandas", "scikit-learn", "xgboost")},
              "karar": decision, "kayiplar": losses, "tohum_kayiplari": seeds, "sonuclar": {f"{n}/t{s}": r for (n, s), r in results.items()}}
    target.write_text(json.dumps(report, ensure_ascii=False, indent=1, default=float), encoding="utf-8")


if __name__ == "__main__":
    main()

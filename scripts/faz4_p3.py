"""Faz 4 P3: TLS için pencereler arası kanıt biriktirme ve ilk pencere (docs/06_faz4_plani.md, bölüm 8).

    python scripts/faz4_p3.py            # reports/faz4/p3_birikim.json ve p3_skorlar.parquet
    python scripts/faz4_p3.py --deneme   # 2 kat, 1 tohum; dosya yazmaz

Yalnızca 10 geliştirme koşusu okunur; `v2_test_*` dosyaları açılmaz.
"""
import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from importlib.metadata import version
from multiprocessing import get_context
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")  # paralellik süreç düzeyinde
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.metrics import average_precision_score  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
import faz4_p2 as p2  # noqa: E402
from exfilgraph.birikim import PER_BURST, POOLED, accumulate, add_features  # noqa: E402
from exfilgraph.dataset import read_manifest  # noqa: E402
from exfilgraph.faz4 import DEV_RUNS, OUT, POOL, leak_schedule, load_dev, nested_fold, summarize  # noqa: E402
from faz4_p1 import learn_tree  # noqa: E402

BASE, P2_NAME = "baslangic", "periyodiklik+doh_suresi"
EXTRA = {"": (), "B": POOLED, "B+C": (*POOLED, *PER_BURST)}
CANDIDATES = ("A", "B", "A+B", "B+C", "A+B+C")  # sıra, seçim sırasıdır: basitten karmaşığa
ALPHAS = (0.0, 0.25, 0.5, 0.75)
SEEDS = (0, 1, 2)
MISSED, MAX_FP, MIN_FIRST = "v2_val_04/exfil_tls", 12, 6


def blended(parts, held, raw):
    """Aynı modelin skorlarına birikim uygular; α yalnızca iç gruplarda seçilir."""
    inner, outer, info = raw
    tried = {a: [accumulate(v, s, a) for (_, v), s in zip(parts, inner)] for a in ALPHAS}
    aps = {a: float(np.mean([average_precision_score(v.y, s) for (_, v), s in zip(parts, got)])) for a, got in tried.items()}
    best = max(ALPHAS, key=aps.get)  # eşitlikte küçük α
    return tried[best], accumulate(held, outer, best), info | {"alfa": best, "alfa_ic_ap": aps}


def job(features, seed, outer):
    """Bir modelin birikimsiz ve birikimli katları."""
    raw = []

    def learn(parts, full, held):
        raw[:] = learn_tree(p2.SPEC[1], parts, full, held, fixed=p2.TREES, exclude=p2.EXCLUDE[P2_NAME], seed=seed, extra=EXTRA[features])
        return raw
    plain = nested_fold(p2._TABLE["t"], outer, learn)
    mixed = nested_fold(p2._TABLE["t"], outer, lambda parts, full, held: blended(parts, held, raw))
    names = (features or BASE, "+".join(filter(None, ("A", features))))
    return {(n, seed): {k: v for k, v in f.items() if k not in ("ic_tablo", "ic_skor")} for n, f in zip(names, (plain, mixed))}


def jobs(trials, outer):
    return {k: v for t in trials for k, v in job(*t, outer).items()}


def judge(base, candidate):
    """base, candidate: tohum -> özet. Ölçütler plandaki gibi; olay kaybı olay olay denetlenir."""
    def caught(r):
        return {n for n, e in r["genel"]["olaylar"].items() if e["yakalanan"]}

    def tls(r):
        return r["genel"]["turler"]["exfil_tls"]["yakalanan"]
    rows = {s: {"tls": tls(candidate[s]), "tls_baslangic": tls(base[s]), "kaybedilen": sorted(caught(base[s]) - caught(candidate[s])),
                "kazanilan": sorted(caught(candidate[s]) - caught(base[s])), "yanlis_alarm": candidate[s]["genel"]["fp"],
                "ilk_pencerede": sum(candidate[s]["ilk_alarm"][k]["ilk_pencerede"] for k in ("exfil_tls", "exfil_quic"))} for s in base}
    gain = all(r["tls"] > r["tls_baslangic"] for r in rows.values())
    found = any(MISSED in caught(r) for r in candidate.values())
    no_loss, quiet = all(not r["kaybedilen"] for r in rows.values()), all(r["yanlis_alarm"] <= MAX_FP for r in rows.values())
    return {"tohumlar": rows, "tls_artti": gain, "kacan_olay_yakalandi": found, "olay_kaybi_yok": no_loss, "yanlis_alarm_uygun": quiet,
            "ek_olcut": (gain or found) and no_loss and quiet, "ilk_pencere_olcutu": all(r["ilk_pencerede"] >= MIN_FIRST for r in rows.values())}


def check_base(folds):
    saved = pd.read_parquet(OUT / "p2_skorlar.parquet").query("deney == @n and tohum == 0", local_dict={"n": P2_NAME})
    for f in folds:
        old = saved[saved["run"] == f["kosu"]]
        if not (np.array_equal(old["key"], f["tablo"]["key"]) and np.array_equal(old["skor"], f["skor"]) and (old["esik"] == f["esik"]).all()):
            raise SystemExit(f"{f['kosu']}: başlangıç modeli P2 skorlarını yinelemiyor; sonuç yazılmadı.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--deneme", action="store_true")
    parser.add_argument("--isci", type=int, default=6)
    args = parser.parse_args()
    target, scores_path = OUT / "p3_birikim.json", OUT / "p3_skorlar.parquet"
    if not args.deneme and (target.exists() or scores_path.exists()):
        raise SystemExit(f"{target.parent}: P3 sonucu zaten var; üzerine yazılmaz.")
    clock, run_s = time.perf_counter(), read_manifest(POOL)["sure_s"]
    table = add_features(load_dev([p2.SPEC], workers=args.isci)[p2.SPEC])
    runs, seeds = (DEV_RUNS[:2], SEEDS[:1]) if args.deneme else (DEV_RUNS, SEEDS)
    trials = [(e, s) for e in EXTRA for s in seeds]
    with ProcessPoolExecutor(args.isci, mp_context=get_context("spawn"), initializer=p2.start, initargs=(table,)) as pool:
        waiting = [(r, pool.submit(jobs, trials[i::2], r)) for r in runs for i in (0, 1)]
        done = {(k, r): fold for r, f in waiting for k, fold in f.result().items()}
    check_base([done[(BASE, 0), r] for r in runs])
    print(f"başlangıç modeli P2 ile birebir aynı [{time.perf_counter() - clock:.0f} sn]", flush=True)
    lognormal, results, saved = leak_schedule(runs), {}, []
    for name in (BASE, *CANDIDATES):
        for seed in seeds:
            folds = [done[(name, seed), r] for r in runs]
            r = results.setdefault(name, {})[seed] = summarize(folds, run_s, lognormal)
            saved += [f["tablo"][["run", "w", "src_ip", "dst_ip", "key", "y", "label_raw"]].assign(deney=name, tohum=seed, skor=f["skor"], esik=f["esik"]) for f in folds]
            g = r["genel"]
            print(f"{name:10} t{seed} AP {g['ap']:.3f} R {g['recall']:.3f} FP {g['fp']} olay {g['olay_yakalanan']}/{g['olay']} "
                  f"{({k[6:]: v['yakalanan'] for k, v in g['turler'].items()})} ilk pencere {[v['ilk_pencerede'] for v in r['ilk_alarm'].values()]} "
                  f"medyan {[v['medyan'] for v in r['ilk_alarm'].values()]}", flush=True)
    verdicts = {n: judge(results[BASE], results[n]) for n in CANDIDATES}
    chosen = next((n for n in CANDIDATES if verdicts[n]["ek_olcut"]), None)
    for n, v in verdicts.items():
        print(n, json.dumps(v, ensure_ascii=False))
    print("seçilen:", chosen)
    if args.deneme:
        return
    pd.concat(saved, ignore_index=True).to_parquet(scores_path, index=False)
    report = {"protokol": "docs/06_faz4_plani.md, bölüm 8", "kosular": list(runs), "tohumlar": list(seeds), "sure_s": round(time.perf_counter() - clock),
              "surumler": {p: version(p) for p in ("numpy", "pandas", "scikit-learn", "xgboost")}, "secilen": chosen, "olcutler": verdicts, "sonuclar": results}
    target.write_text(json.dumps(report, ensure_ascii=False, indent=1, default=float), encoding="utf-8")


if __name__ == "__main__":
    main()

"""Faz 4 P1: XGBoost ve MLP için koşu bazlı iç içe çapraz doğrulama (docs/06_faz4_plani.md, bölüm 5).

    python scripts/faz4_p1.py                 # reports/faz4/p1_taban.json ve p1_skorlar.parquet
    python scripts/faz4_p1.py --sabit-agac 100 200 400   # ek tanı: erken durdurmasız XGBoost, p1_ek_sabit_agac.json
    python scripts/faz4_p1.py --deneme        # 2 kat, 1 tohum; süre ve hata denemesi, dosya yazmaz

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
import torch  # noqa: E402
import xgboost as xgb  # noqa: E402
from sklearn.metrics import average_precision_score  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from exfilgraph.dataset import Encoder, read_manifest  # noqa: E402
from exfilgraph.faz4 import DEV_RUNS, OUT, POOL, leak_schedule, load_dev, nested_fold, summarize  # noqa: E402
from exfilgraph.metrics import evaluate, pick_threshold, to_pairs  # noqa: E402
from exfilgraph.model import TemporalGNN, fit, run_graph, score  # noqa: E402

LEVELS = {"pair": (300, "pair", 12), "session": (300, "session", 12)}
GRID = [(d, c) for d in (3, 5) for c in (1, 5)]  # Faz 3 ile aynı
SEEDS = 5
MLP = {"use_graph": False, "use_time": False}
_TABLES = {}


def tree(depth, child, y, trees=600, **extra):
    return xgb.XGBClassifier(n_estimators=trees, learning_rate=0.05, max_depth=depth, min_child_weight=child, subsample=0.8,
                             colsample_bytree=0.8, scale_pos_weight=float(np.sqrt((y == 0).sum() / y.sum())), eval_metric="aucpr",
                             tree_method="hist", n_jobs=1, random_state=0, **extra)


def margins(model, x):
    return model.predict(x, output_margin=True).astype(float)


def learn_tree(level, parts, full, held, fixed=None, exclude=(), seed=0, extra=()):
    """fixed: bütün modellerde aynı ağaç sayısı; böylece iç ve son modelin skorları aynı ölçekte kalır.

    exclude: seçimden önce çıkarılan özellikler (P2 ablasyonu). extra: ölçeklenmeden eklenen sütunlar (P3).
    """
    def encode(encoder, table):
        x = encoder.transform(table)
        return np.hstack([x, table[list(extra)].to_numpy(np.float32)]) if extra else x

    coded = []
    for train, val in parts:
        encoder = Encoder.fit(train, level, exclude)
        coded.append((encode(encoder, train), train.y, encode(encoder, val), val.y))
    best = None
    for depth, child in GRID:
        scores, trees = [], []
        for x, y, xv, yv in coded:
            if fixed:
                model = tree(depth, child, y, fixed).set_params(random_state=seed).fit(x, y)
            else:
                model = tree(depth, child, y, early_stopping_rounds=50).set_params(random_state=seed).fit(x, y, eval_set=[(xv, yv)], verbose=False)
            scores.append(margins(model, xv))
            trees.append(fixed or model.best_iteration + 1)
        ap = float(np.mean([average_precision_score(c[3], s) for c, s in zip(coded, scores)]))
        if best is None or ap > best[0]:
            best = ap, scores, trees, depth, child
    ap, scores, trees, depth, child = best
    encoder, count = Encoder.fit(full, level, exclude), int(np.median(trees))
    model = tree(depth, child, full.y, count).set_params(random_state=seed).fit(encode(encoder, full), full.y)
    return scores, margins(model, encode(encoder, held)), {
        "max_depth": depth, "min_child_weight": child, "agac": count, "ic_agac": trees, "ic_ap": ap}


def graphs_of(table, encoder):
    """Koşu sırası korunur: satırlar koşuya göre sıralı ve bitişik olduğundan skorlar tabloyla hizalıdır."""
    return [run_graph(g.reset_index(drop=True), encoder) for _, g in table.groupby("run")]


def fit_fixed(graphs, dims, seed, epochs, lr=3e-3):
    """`model.fit` ile aynı güncelleme; doğrulama kümesi olmadığı için tur sayısı sabittir."""
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    model = TemporalGNN(dims, **MLP)
    optimizer = torch.optim.AdamW(model.parameters(), lr, weight_decay=1e-3)
    y = torch.cat([g.y for g in graphs])
    loss_fn = torch.nn.BCEWithLogitsLoss(pos_weight=((y == 0).sum() / y.sum()).sqrt())
    model.train()
    for _ in range(epochs):
        for i in rng.permutation(len(graphs)):
            optimizer.zero_grad()
            loss_fn(model(graphs[i]), graphs[i].y).backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
    return model


def learn_mlp(level, seeds, parts, full, held):
    def sizes(encoder):
        return {k: len(encoder.names(k)) for k in ("edge", "host", "dst")}

    coded = []
    for train, val in parts:
        encoder = Encoder.fit(train, level)
        coded.append((graphs_of(train, encoder), graphs_of(val, encoder), sizes(encoder)))
    encoder = Encoder.fit(full, level)
    graphs, held_graphs = graphs_of(full, encoder), graphs_of(held.assign(y=0), encoder)  # y yalnızca yer tutucu
    inner, outer, turns = [], [], []
    for seed in range(seeds):
        done = [(score((m := fit(t, v, d, seed, **MLP))[0], v), m[1]["en_iyi_tur"]) for t, v, d in coded]
        inner.append([s for s, _ in done])
        turns.append([e for _, e in done])
        outer.append(score(fit_fixed(graphs, sizes(encoder), seed, int(np.median(turns[-1]))), held_graphs))
    return [np.mean(s, axis=0) for s in zip(*inner)], np.mean(outer, axis=0), {"ic_en_iyi_tur": turns}


def start(tables):
    _TABLES.update(tables)
    torch.set_num_threads(1)


def job(model, level, outer, seeds):
    began = time.perf_counter()
    fixed = int(model.removeprefix("xgb") or 0) if model.startswith("xgb") else None
    learn = (lambda *a: learn_tree(level, *a, fixed)) if model.startswith("xgb") else (lambda *a: learn_mlp(level, seeds, *a))
    fold = nested_fold(_TABLES[level], outer, learn)
    return fold | {"sure_s": round(time.perf_counter() - began, 1)}


def as_pairs(fold):
    """Aynı katın çift birimindeki hali: eşik de çift biriminde, aynı bütçeyle yeniden seçilir."""
    table, s = to_pairs(fold["tablo"], fold["skor"])
    inner, si = to_pairs(fold["ic_tablo"], fold["ic_skor"])
    return table, s - pick_threshold(inner, si)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--deneme", action="store_true")
    parser.add_argument("--sabit-agac", type=int, nargs="+")
    parser.add_argument("--isci", type=int, default=6)
    args = parser.parse_args()
    target, scores_path = OUT / "p1_taban.json", OUT / "p1_skorlar.parquet"
    models = ("mlp", "xgb")
    if args.sabit_agac:
        target, scores_path = OUT / "p1_ek_sabit_agac.json", OUT / "p1_ek_sabit_agac_skorlar.parquet"
        models = tuple(f"xgb{n}" for n in args.sabit_agac)
    if not args.deneme and (target.exists() or scores_path.exists()):
        raise SystemExit(f"{target.parent}: P1 sonucu zaten var; üzerine yazılmaz.")
    clock, run_s = time.perf_counter(), read_manifest(POOL)["sure_s"]
    tables = dict(zip(LEVELS, load_dev(list(LEVELS.values()), workers=args.isci).values()))
    runs, seeds = (DEV_RUNS[:2], 1) if args.deneme else (DEV_RUNS, SEEDS)
    print(f"tablolar {time.perf_counter() - clock:.0f} sn; koşular: {sorted(set(tables['pair'].run))}", flush=True)
    with ProcessPoolExecutor(args.isci, mp_context=get_context("spawn"), initializer=start, initargs=(tables,)) as pool:
        futures = {(m, lv, r): pool.submit(job, m, lv, r, seeds) for m in models for lv in LEVELS for r in runs}
        folds = {k: f.result() for k, f in futures.items()}
    lognormal, results, saved = leak_schedule(runs), {}, []
    for model in models:
        for level in LEVELS:
            mine = [folds[model, level, r] for r in runs]
            result = summarize(mine, run_s, lognormal)
            if level == "session":
                pairs = [as_pairs(f) for f in mine]
                result["cift_birimi"] = evaluate(pd.concat([t for t, _ in pairs], ignore_index=True), np.concatenate([s for _, s in pairs]), 0.0, run_s)
            result["is_suresi_s"] = [f["sure_s"] for f in mine]
            results[f"{model}/{level}"] = result
            saved += [f["tablo"][["run", "w", "src_ip", "dst_ip", "key", "y", "label_raw"]].assign(model=model, duzey=level, skor=f["skor"], esik=f["esik"]) for f in mine]
            g, first = result["genel"], result["ilk_alarm"]
            print(f"{model}/{level:8} R {g['recall']:.3f} AP {g['ap']:.3f} (koşu ort. {result['kosu_ap_ortalama']:.3f}) FPR %{100 * g['fpr']:.3f} ({g['fp']}) "
                  f"olay {g['olay_yakalanan']}/{g['olay']} ilk pencere {({k[6:]: (v['ilk_pencerede'], v['olay']) for k, v in first.items()})} iş {max(result['is_suresi_s'])} sn", flush=True)
    print(f"toplam {time.perf_counter() - clock:.0f} sn")
    if args.deneme:
        return
    OUT.mkdir(parents=True, exist_ok=True)
    pd.concat(saved, ignore_index=True).to_parquet(scores_path, index=False)
    report = {"protokol": "docs/06_faz4_plani.md, bölüm 5", "kosular": list(runs), "tohum": seeds if "mlp" in models else None, "sure_s": round(time.perf_counter() - clock),
              "surumler": {p: version(p) for p in ("numpy", "pandas", "scikit-learn", "xgboost", "torch")}, "sonuclar": results}
    target.write_text(json.dumps(report, ensure_ascii=False, indent=1, default=float), encoding="utf-8")


if __name__ == "__main__":
    main()

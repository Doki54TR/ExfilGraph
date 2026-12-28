"""Faz 4 P4: GNN katkı testi, graf ve GRU ablasyonları (docs/06_faz4_plani.md, bölüm 10).

    python scripts/faz4_p4.py            # reports/faz4/p4_gnn.json ve p4_skorlar.parquet (uzun sürer)
    python scripts/faz4_p4.py --deneme   # 1 kat, 2 kol; dosya yazmaz

Yalnızca 10 geliştirme koşusu okunur; `v2_test_*` dosyaları açılmaz.
"""
import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from importlib.metadata import version
from multiprocessing import get_context
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")  # paralellik süreç düzeyinde
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import torch  # noqa: E402
from sklearn.metrics import average_precision_score  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
import faz4_p2 as p2  # noqa: E402
from exfilgraph.dataset import Encoder, read_manifest  # noqa: E402
from exfilgraph.faz4 import DEV_RUNS, OUT, POOL, leak_schedule, load_dev, nested_fold, summarize  # noqa: E402
from exfilgraph.history import HISTORY_FEATURES  # noqa: E402
from exfilgraph.model import TemporalGNN, score  # noqa: E402
from faz4_p1 import graphs_of  # noqa: E402
from faz4_p3 import P2_NAME, blended  # noqa: E402

PAST = (*HISTORY_FEATURES, "is_new_edge", "edge_age", "hist_bytes_up", "hist_presence", "up_vs_history", "new_dst", "dst_age")
ARMS = {"mlp": (False, False, True), "graf": (True, False, True), "gru": (False, True, True), "graf+gru": (True, True, True),  # graf, gru, geçmiş
        "mlp_gecmissiz": (False, False, False), "gru_gecmissiz": (False, True, False), "graf+gru_gecmissiz": (True, True, False)}
GRAPH_PAIRS = {"graf": "mlp", "graf+gru": "gru", "graf+gru_gecmissiz": "gru_gecmissiz"}
TIME_PAIRS = {"gru": "mlp", "graf+gru": "graf", "gru_gecmissiz": "mlp_gecmissiz"}
EPOCHS, SEEDS, MIN_RUNS = (30, 60, 120, 240), 3, 8


def train_at(graphs, dims, seed, marks, view, use_graph, use_time, lr=3e-3):
    """`faz4_p1.fit_fixed` ile aynı güncelleme; `marks` turlarındaki `view` skorlarını döndürür."""
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    model = TemporalGNN(dims, use_graph=use_graph, use_time=use_time)
    optimizer = torch.optim.AdamW(model.parameters(), lr, weight_decay=1e-3)
    y = torch.cat([g.y for g in graphs])
    loss_fn = torch.nn.BCEWithLogitsLoss(pos_weight=((y == 0).sum() / y.sum()).sqrt())
    seen = {}
    for epoch in range(1, max(marks) + 1):
        model.train()
        for i in rng.permutation(len(graphs)):
            optimizer.zero_grad()
            loss_fn(model(graphs[i]), graphs[i].y).backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
        if epoch in marks:
            seen[epoch] = score(model, view)
    return seen


def learn_net(arm, parts, full, held, marks=EPOCHS, seeds=SEEDS):
    use_graph, use_time, past = ARMS[arm]
    exclude = (*p2.EXCLUDE[P2_NAME], *(() if past else PAST))

    def ready(train, view):
        encoder = Encoder.fit(train, p2.SPEC[1], exclude)
        return graphs_of(train, encoder), graphs_of(view, encoder), {k: len(encoder.names(k)) for k in ("edge", "host", "dst")}

    def mean_scores(train, view, dims, at):
        runs = [train_at(train, dims, s, at, view, use_graph, use_time) for s in range(seeds)]
        return {e: np.mean([r[e] for r in runs], axis=0) for e in at}
    inner = [mean_scores(*ready(train, val), marks) for train, val in parts]
    aps = {e: float(np.mean([average_precision_score(v.y, s[e]) for (_, v), s in zip(parts, inner)])) for e in marks}
    best = max(marks, key=aps.get)  # eşitlikte az tur
    outer = mean_scores(*ready(full, held.assign(y=0)), (best,))[best]  # y yalnızca yer tutucu
    return [s[best] for s in inner], outer, {"tur": best, "tur_ic_ap": aps}


def start(table):
    torch.set_num_threads(1)
    p2.start(table)


def job(arm, outer):
    began, raw = time.perf_counter(), []

    def learn(parts, full, held):
        raw[:] = learn_net(arm, parts, full, held)
        return raw
    plain = nested_fold(p2._TABLE["t"], outer, learn)
    mixed = nested_fold(p2._TABLE["t"], outer, lambda parts, full, held: blended(parts, held, raw))
    return [{k: v for k, v in f.items() if k not in ("ic_tablo", "ic_skor")} for f in (plain, mixed)], round(time.perf_counter() - began)


def paired(result, twin):
    gains = {a["kosu"]: a["ap"] - b["ap"] for a, b in zip(result["kosular"], twin["kosular"], strict=True) if a["ap"] is not None}
    return {"ap_farki": result["genel"]["ap"] - twin["genel"]["ap"], "artan_kosu": sum(g > 0 for g in gains.values()), "sizintili_kosu": len(gains), "kosu_farklari": gains}


def judge(results, reference_aps):
    """results: kol -> birikimli özet. Graf kolu hem eşini ≥ 8 koşuda hem A'yı üç tohumda geçmelidir."""
    graph = {arm: paired(results[arm], results[twin]) | {"es": twin} for arm, twin in GRAPH_PAIRS.items()}
    beats = {arm: all(r["genel"]["ap"] > ap for ap in reference_aps) for arm, r in results.items()}
    passed = [arm for arm in GRAPH_PAIRS if graph[arm]["artan_kosu"] >= MIN_RUNS and beats[arm]]
    return {"graf_katkisi": graph, "gru_katkisi": {arm: paired(results[arm], results[twin]) | {"es": twin} for arm, twin in TIME_PAIRS.items()},
            "a_ap": list(reference_aps), "a_yi_gecer": beats, "gecen_graf_kollari": passed, "karar": "GNN sürer" if passed else "GNN kapanır"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--deneme", action="store_true")
    parser.add_argument("--isci", type=int, default=6)
    args = parser.parse_args()
    target, scores_path = OUT / "p4_gnn.json", OUT / "p4_skorlar.parquet"
    if not args.deneme and (target.exists() or scores_path.exists()):
        raise SystemExit(f"{target.parent}: P4 sonucu zaten var; üzerine yazılmaz.")
    clock, run_s = time.perf_counter(), read_manifest(POOL)["sure_s"]
    table = load_dev([p2.SPEC], workers=args.isci)[p2.SPEC]
    runs, arms = (DEV_RUNS[:1], ("mlp", "graf+gru")) if args.deneme else (DEV_RUNS, tuple(ARMS))
    order = sorted(((a, r) for a in arms for r in runs), key=lambda k: -sum(ARMS[k[0]][:2]))  # uzun işler önce
    done = {}
    with ProcessPoolExecutor(args.isci, mp_context=get_context("spawn"), initializer=start, initargs=(table,)) as pool:
        futures = {pool.submit(job, *k): k for k in order}
        for f in as_completed(futures):
            done[futures[f]], took = f.result()
            print(f"{len(done)}/{len(order)} {futures[f]} {took} sn [{time.perf_counter() - clock:.0f} sn]", flush=True)
    lognormal, results, saved = leak_schedule(runs), {"birikimsiz": {}, "birikimli": {}}, []
    for arm in arms:
        for i, mode in enumerate(results):
            folds = [done[arm, r][i] for r in runs]
            r = results[mode][arm] = summarize(folds, run_s, lognormal)
            saved += [f["tablo"][["run", "w", "src_ip", "dst_ip", "key", "y", "label_raw"]].assign(kol=arm, birikim=mode, skor=f["skor"], esik=f["esik"]) for f in folds]
            g = r["genel"]
            print(f"{arm:20} {mode:11} AP {g['ap']:.3f} R {g['recall']:.3f} FP {g['fp']} olay {g['olay_yakalanan']}/{g['olay']} "
                  f"{({k[6:]: v['yakalanan'] for k, v in g['turler'].items()})} tur {[f['bilgi']['tur'] for f in folds]}", flush=True)
    if args.deneme:
        return
    reference = json.loads((OUT / "p3_birikim.json").read_text(encoding="utf-8"))["sonuclar"]["A"]
    verdict = judge(results["birikimli"], [r["genel"]["ap"] for r in reference.values()])
    print(json.dumps(verdict, ensure_ascii=False, indent=1))
    pd.concat(saved, ignore_index=True).to_parquet(scores_path, index=False)
    report = {"protokol": "docs/06_faz4_plani.md, bölüm 10", "kosular": list(runs), "tohum": SEEDS, "sure_s": round(time.perf_counter() - clock),
              "surumler": {p: version(p) for p in ("numpy", "pandas", "scikit-learn", "torch", "torch-geometric")}, "karar": verdict, "sonuclar": results}
    target.write_text(json.dumps(report, ensure_ascii=False, indent=1, default=float), encoding="utf-8")


if __name__ == "__main__":
    main()

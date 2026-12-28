"""Faz 2 eğitimi: taban çizgiler, zamansal GNN, eşik taraması, düzey/pencere kıyası ve açıklamalar.

    python scripts/faz2_egit.py configs/havuz.json                # nihai: 6 train, 2 val, 2 test
    python scripts/faz2_egit.py configs/havuz.json --gelistirme   # yalnızca train koşularıyla boru hattı denemesi
    python scripts/faz2_egit.py configs/havuz_v2_2s.json          # Faz 3; çıktı reports/faz3/havuz_v2_2s/

Çıktı klasörü havuz adından gelir, `--cikti-dizini` ile değiştirilebilir. `reports/faz2` yalnızca havuz_v1'in
nihai çalıştırmasına, `reports/faz2_gelistirme` yalnızca havuz_v1'in `--gelistirme` çalıştırmasına açıktır.
Dolu klasöre yazılmaz. Bu betik `test`i de puanladığı için Faz 4'te kullanılmaz (docs/06_faz4_plani.md).

Seçim, ölçekleme `train`; erken durdurma, model ve eşik seçimi `val` üzerindedir. `test` yalnızca ölçülür.
`--gelistirme` hazır train koşularını sırayla sözde train/val/test yapar; sonuçları başarı kanıtı DEĞİLDİR.
"""
import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from multiprocessing import get_context
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")  # paralellik süreç düzeyinde
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import torch  # noqa: E402
import xgboost as xgb  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.metrics import average_precision_score  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from exfilgraph.dataset import DURATION, Encoder, load_tables, read_manifest  # noqa: E402
from exfilgraph.explain import gnn_contributions, tree_contributions  # noqa: E402
from exfilgraph.history import HISTORY_FEATURES  # noqa: E402
from exfilgraph.metrics import evaluate, pick_threshold, sweep, to_pairs  # noqa: E402
from exfilgraph.model import fit, run_graph, score  # noqa: E402

PAIR, SESSION = (300, "pair", 12), (300, "session", 12)
SPECS = [SESSION, PAIR, (300, "session", 3), (300, "pair", 3), (3600, "session", 12), (3600, "pair", 12)]
# (ad, tablo, çıkarılan özellikler); hepsi aynı XGBoost aramasıyla eğitilir
TREE_JOBS = {
    **{f"xgb/{lv}": (sp, ()) for lv, sp in (("pair", PAIR), ("session", SESSION))},
    **{f"xgb_gecmis3/{lv}": ((300, lv, 3), ()) for lv in ("pair", "session")},
    **{f"xgb_3600s/{lv}": ((3600, lv, 12), ()) for lv in ("pair", "session")},
    **{f"xgb_gecmissiz/{lv}": ((300, lv, 12), HISTORY_FEATURES) for lv in ("pair", "session")},
    **{f"xgb_suresiz/{lv}": ((300, lv, 12), DURATION) for lv in ("pair", "session")},
}
GNN = {"gnn": {}, "gnn_grusuz": {"use_time": False}, "gnn_grafsiz": {"use_graph": False}, "mlp": {"use_graph": False, "use_time": False}}


def output_dir(pool: str, development: bool, chosen: Path | None = None) -> Path:
    """Havuza özel çıktı klasörü. Faz 2 sonuçlarının üzerine yazacak seçimi, eğitim başlamadan reddeder."""
    reports = ROOT / "reports"
    owners = {reports / "faz2": ("havuz_v1", False), reports / "faz2_gelistirme": ("havuz_v1", True)}
    default = next((d for d, owner in owners.items() if owner == (pool, development)), None)
    default = default or reports / "faz3" / (pool + ("_gelistirme" if development else ""))
    out = (chosen or default).resolve()
    for folder, owner in owners.items():
        if out.is_relative_to(folder.resolve()) and owner != (pool, development):
            raise SystemExit(f"{out}: burası {owner[0]} sonuçlarına ayrılmış; {pool} için başka bir --cikti-dizini verin")
    return out


def refuse_overwrite(out: Path) -> Path:
    """Dolu klasöre yazılmaz: kapanmış bir çalıştırmanın sonuçları yanlışlıkla silinmesin."""
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out}: klasör dolu, sonuçların üzerine yazılmaz; yeni bir --cikti-dizini verin")
    return out


def split_of(table, name):
    return table[table["split"] == name].reset_index(drop=True)


def runs_of(table):
    return [g.reset_index(drop=True) for _, g in table.groupby("run")]


def tree_job(train, val, test, level, exclude):
    encoder = Encoder.fit(train, level, exclude)
    x, xv = encoder.transform(train), encoder.transform(val)
    weight = float(np.sqrt((train.y == 0).sum() / train.y.sum()))
    best = None
    for depth in (3, 5):
        for child in (1, 5):
            model = xgb.XGBClassifier(n_estimators=600, learning_rate=0.05, max_depth=depth, min_child_weight=child,
                                      subsample=0.8, colsample_bytree=0.8, scale_pos_weight=weight, eval_metric="aucpr",
                                      early_stopping_rounds=50, tree_method="hist", n_jobs=1, random_state=0)
            model.fit(x, train.y, eval_set=[(xv, val.y)], verbose=False)
            s = model.predict(xv, output_margin=True).astype(float)
            ap = average_precision_score(val.y, s)
            if best is None or ap > best[0]:
                best = ap, model, s, {"max_depth": depth, "min_child_weight": child, "agac": model.best_iteration + 1}
    _, model, s, params = best
    return {"val": s, "test": model.predict(encoder.transform(test), output_margin=True).astype(float),
            "bilgi": params, "model": model, "encoder": encoder}


def linear_job(train, val, test, level):
    encoder = Encoder.fit(train, level)
    xv, best = encoder.transform(val), None
    for c in (0.01, 0.1, 1.0):
        model = LogisticRegression(C=c, class_weight="balanced", max_iter=3000).fit(encoder.transform(train), train.y)
        s = model.decision_function(xv).astype(float)
        ap = average_precision_score(val.y, s)
        if best is None or ap > best[0]:
            best = ap, model, s, {"C": c}
    return {"val": best[2], "test": best[1].decision_function(encoder.transform(test)).astype(float), "bilgi": best[3]}


def gnn_job(train, val, test, level, seed, options):
    torch.set_num_threads(1)
    encoder = Encoder.fit(train, level)
    graphs = {n: [run_graph(r, encoder) for r in runs_of(t)] for n, t in (("train", train), ("val", val), ("test", test))}
    dims = {k: len(encoder.names(k)) for k in ("edge", "host", "dst")}
    began = time.perf_counter()
    model, info = fit(graphs["train"], graphs["val"], dims, seed, **options)
    return {"val": score(model, graphs["val"]), "test": score(model, graphs["test"]),
            "bilgi": info | {"egitim_s": round(time.perf_counter() - began, 1)}, "state": model.state_dict(), "encoder": encoder}


def measure(name, level, table_val, table_test, s_val, s_test, run_s):
    """Eşik `val`den; hem kendi biriminde hem ortak çift biriminde ölçer."""
    threshold = pick_threshold(table_val, s_val)
    out = {"esik": threshold, "val": evaluate(table_val, s_val, threshold, run_s), "test": evaluate(table_test, s_test, threshold, run_s)}
    if level == "session":
        pairs = {"val": to_pairs(table_val, s_val), "test": to_pairs(table_test, s_test)}
        # Oturum sayısı fazla olduğundan oturum eşiği çift biriminde daha çok yanlış alarma izin verir.
        # Düzey kıyası bu yüzden aynı bütçeyle, çift biriminde seçilen eşikle yapılır.
        common = pick_threshold(*pairs["val"])
        for n, (pt, ps) in pairs.items():
            out[f"{n}_cift_birimi"] = evaluate(pt, ps, threshold, run_s)
            out[f"{n}_cift_esigi"] = evaluate(pt, ps, common, run_s)
    return out


def timing(train, val, level):
    """Tek iş parçacığında, başka iş çalışmazken: eğitim turu ve pencere başına çıkarım süresi."""
    torch.set_num_threads(1)
    encoder = Encoder.fit(train, level)
    graphs = [run_graph(r, encoder) for r in runs_of(train)]
    probe = [run_graph(r, encoder) for r in runs_of(val)]
    dims = {k: len(encoder.names(k)) for k in ("edge", "host", "dst")}
    began = time.perf_counter()
    model, info = fit(graphs, probe, dims, 0, epochs=8, patience=99)
    epoch = (time.perf_counter() - began) / info["tur"]
    laps = []
    for _ in range(15):
        began = time.perf_counter()
        score(model, probe)
        laps.append(time.perf_counter() - began)
    windows = sum(g.size["host"][1] for g in probe)
    return {"kenar": len(train), "tur_s": round(epoch, 3), "cikarim_ms_pencere": round(1000 * float(np.median(laps)) / windows, 3)}


def explain(best_tree, gnn_result, test, tree_threshold, gnn_threshold, gnn_score, out, level):
    """Her iki modelin `test` alarmları için özellik ve kenar katkıları."""
    encoder = best_tree["encoder"]
    alarm = best_tree["test"] > tree_threshold
    names = encoder.names()
    ids = ["run", "w", "src_ip", "dst_ip", "y", "label_raw"]
    if alarm.any():
        contrib = tree_contributions(best_tree["model"], encoder.transform(test[alarm]), names)
        rows = test.loc[alarm, ids].reset_index(drop=True).assign(skor=best_tree["test"][alarm])
        rows["gerekce"] = ["; ".join(f"{k}={test.loc[i, k.removesuffix('__dolu')]:.3g} ({v:+.2f})" for k, v in
                           c.drop("taban").sort_values(key=abs, ascending=False).head(5).items())
                           for i, (_, c) in zip(np.flatnonzero(alarm), contrib.iterrows())]
        rows.to_csv(out / f"aciklama_xgb_{level}.csv", index=False)
        tree_top = contrib.drop(columns="taban").abs().mean().sort_values(ascending=False).head(12).round(3).to_dict()
    else:
        tree_top = {}
    from exfilgraph.model import TemporalGNN
    encoder = gnn_result["encoder"]
    dims = {k: len(encoder.names(k)) for k in ("edge", "host", "dst")}
    model = TemporalGNN(dims)
    model.load_state_dict(gnn_result["state"])
    parts = {k: encoder.names(k) for k in dims}
    rows, importance = [], []
    start = 0
    for table in runs_of(test):
        graph, mine = run_graph(table, encoder), gnn_score[start:start + len(table)]
        start += len(table)
        picked = np.flatnonzero(mine > gnn_threshold)
        # En çok 12 alarm/koşu: her türden örnek kalsın diye tür içinde skor sırasıyla dönüşümlü alınır.
        order = table.loc[picked].assign(s=mine[picked]).sort_values("s", ascending=False)
        order = order.assign(k=order.groupby("label_raw").cumcount()).sort_values(["k", "s"], ascending=[True, False]).index[:12]
        for i in order:
            c = gnn_contributions(model, graph, int(i), parts)
            importance.append(c["ozellik"])
            others = pd.Series(c["kenar"]).drop(i).sort_values(key=abs, ascending=False).head(3)
            rows.append(table.loc[i, ids].to_dict() | {
                "ortak_skor": float(mine[i]), "logit": c["logit"], "artik": c["artik"],
                "gerekce": "; ".join(f"{k}={table.loc[i, k.removesuffix('__dolu')]:.3g} ({v:+.2f})" for k, v in
                                     sorted(c["ozellik"].items(), key=lambda p: -abs(p[1]))[:5]),
                "kendi_kenar_payi": float(c["kenar"][i]), "diger_kenar_payi": float(c["kenar"].sum() - c["kenar"][i]),
                "etkili_kenarlar": "; ".join(f"{table.src_ip[j]}>{table.dst_ip[j]} {int(table.w[j] - table.w[i]):+d} pencere "
                                             f"{table.label_raw[j]} ({v:+.2f})" for j, v in others.items())})
    pd.DataFrame(rows).to_csv(out / f"aciklama_gnn_{level}.csv", index=False)
    gnn_top = pd.DataFrame(importance).abs().mean().sort_values(ascending=False).head(12).round(3).to_dict() if rows else {}
    return {"xgb": tree_top, "gnn": gnn_top, "gnn_en_buyuk_artik": max((abs(r["artik"]) for r in rows), default=None)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("liste", type=Path)
    parser.add_argument("--gelistirme", action="store_true")
    parser.add_argument("--cikti-dizini", type=Path, help="varsayılan: havuz_v1 için reports/faz2, diğerleri için reports/faz3/<havuz>")
    parser.add_argument("--isci", type=int, default=6)
    parser.add_argument("--tohum", type=int, default=5, help="GNN tohumu sayısı")
    args = parser.parse_args()
    manifest = read_manifest(args.liste)
    out = refuse_overwrite(output_dir(manifest["ad"], args.gelistirme, args.cikti_dizini))
    if args.gelistirme:
        ready = [r for r in manifest["kosular"] if r["bolme"] == "train" and
                 (ROOT / "data/synthetic" / manifest["ad"] / r["ad"] / "ozet.json").exists()][:3]
        manifest["kosular"] = [r | {"bolme": s} for r, s in zip(ready, ("train", "val", "test"), strict=True)]
    run_s, clock = manifest["sure_s"], time.perf_counter()
    tables = load_tables(manifest, SPECS, workers=args.isci)
    print(f"tablolar {time.perf_counter() - clock:.0f} sn", flush=True)
    parts = {spec: [split_of(t, s) for s in ("train", "val", "test")] for spec, t in tables.items()}

    raw, results = {}, {}
    with ProcessPoolExecutor(args.isci, mp_context=get_context("spawn")) as pool:
        jobs = {}
        for seed in range(args.tohum):
            for spec in (SESSION, PAIR):
                for name, options in GNN.items():
                    jobs[f"{name}/{spec[1]}/{seed}"] = pool.submit(gnn_job, *parts[spec], spec[1], seed, options)
        for name, (spec, exclude) in TREE_JOBS.items():
            jobs[name] = pool.submit(tree_job, *parts[spec], spec[1], tuple(exclude))
        for spec in (PAIR, SESSION):
            jobs[f"dogrusal/{spec[1]}"] = pool.submit(linear_job, *parts[spec], spec[1])
        for name, job in jobs.items():
            raw[name] = job.result()
    print(f"eğitim {time.perf_counter() - clock:.0f} sn", flush=True)

    for name in [n for n in jobs if n.count("/") == 1]:
        spec = TREE_JOBS[name][0] if name in TREE_JOBS else (300, name.split("/")[1], 12)
        _, val, test = parts[spec]
        results[name] = measure(name, spec[1], val, test, raw[name]["val"], raw[name]["test"], run_s) | {"bilgi": raw[name]["bilgi"]}
    for name in GNN:
        for spec in (PAIR, SESSION):
            _, val, test = parts[spec]
            members = [raw[f"{name}/{spec[1]}/{s}"] for s in range(args.tohum)]
            single = [measure(name, spec[1], val, test, m["val"], m["test"], run_s) for m in members]
            mean = {k: np.mean([m[k] for m in members], axis=0) for k in ("val", "test")}
            raw[f"{name}/{spec[1]}"] = mean
            results[f"{name}/{spec[1]}"] = measure(name, spec[1], val, test, mean["val"], mean["test"], run_s) | {
                "tohumlar": {k: [s["test"][k] for s in single] for k in ("recall", "fpr", "ap")},
                "bilgi": [m["bilgi"] for m in members]}
    # Model seçimi yalnızca val: en yüksek recall@bütçe, eşitlikte AP.
    main_models = [n for n in results if n.split("/")[0] in ("dogrusal", "xgb", "gnn", "mlp")]
    chosen = max(main_models, key=lambda n: (results[n]["val"]["recall"], results[n]["val"]["ap"]))

    out.mkdir(parents=True, exist_ok=True)
    selections, explanations = {}, {}
    for spec in (PAIR, SESSION):
        level = spec[1]
        selections[level] = asdict(raw[f"xgb/{level}"]["encoder"].selection)
        explanations[level] = explain(raw[f"xgb/{level}"], raw[f"gnn/{level}/0"], parts[spec][2], results[f"xgb/{level}"]["esik"],
                                      results[f"gnn/{level}"]["esik"], raw[f"gnn/{level}"]["test"], out, level)
        keep = [c for c in ("run", "split", "w", "src_ip", "dst_ip", "y", "label_raw")]
        pd.concat([p[keep].assign(**{n.split("/")[0]: raw[n][s] for n in main_models if n.endswith(level)})
                   for s, p in (("val", parts[spec][1]), ("test", parts[spec][2]))]).to_parquet(out / f"skorlar_{level}.parquet", index=False)
    report = {
        "uyari": "GELİŞTİRME: yalnızca train koşuları; başarı kanıtı değildir" if args.gelistirme else None,
        "bolme": {s: [r["ad"] for r in manifest["kosular"] if r["bolme"] == s] for s in ("train", "val", "test")},
        "secilen_model_val": chosen, "secim": selections, "sonuclar": results,
        "esik_taramasi_val": {n: sweep(parts[(300, n.split("/")[1], 12)][1], raw[n]["val"], run_s) for n in main_models},
        "sure": {spec[1]: timing(*parts[spec][:2], spec[1]) for spec in (PAIR, SESSION)}, "aciklama": explanations,
    }
    (out / "sonuclar.json").write_text(json.dumps(report, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    for name, r in results.items():
        t = r.get("test_cift_esigi", r["test"])
        print(f"{name:22} val R {r['val']['recall']:.3f} AP {r['val']['ap']:.3f} | test P {r['test']['precision']:.3f} R {r['test']['recall']:.3f} "
              f"FPR %{100 * r['test']['fpr']:.3f} AP {r['test']['ap']:.3f} | ortak birim ve bütçe R {t['recall']:.3f} FPR %{100 * t['fpr']:.3f} YA/cihaz-gün {t['cihaz_gun_yanlis_alarm']:.2f}")
    print("val ile seçilen:", chosen, "| süre", report["sure"], f"| toplam {time.perf_counter() - clock:.0f} sn")


if __name__ == "__main__":
    main()

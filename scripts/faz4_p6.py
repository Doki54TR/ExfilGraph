"""Faz 4 P6: A modelini 10 geliştirme koşusuyla eğitir ve dondurur (docs/06_faz4_plani.md, bölüm 11).

    python scripts/faz4_p6.py            # reports/faz4/p6_*
    python scripts/faz4_p6.py --deneme   # aynı hesap ve denetim; dosya yazmaz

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

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
import faz4_p2 as p2  # noqa: E402
from exfilgraph.dataset import CACHE, Encoder  # noqa: E402
from exfilgraph.donmus import CONFIG_FILE, TREES_FILE, FrozenModel  # noqa: E402
from exfilgraph.faz4 import DEV_RUNS, OUT, inner_groups, load_dev, take  # noqa: E402
from exfilgraph.metrics import TARGET_FPR, pick_threshold  # noqa: E402
from faz4_kilit import digest  # noqa: E402
from faz4_p1 import learn_tree, tree  # noqa: E402
from faz4_p3 import P2_NAME, blended  # noqa: E402

SEED = 0
SUMMARY, SCORES, HASHES = "p6_karar.json", "p6_skorlar.parquet", "p6_ozetler.json"
IDS = ["run", "w", "src_ip", "dst_ip", "key"]
CODE = (*(f"src/exfilgraph/{n}.py" for n in ("analysis", "birikim", "dataset", "donmus", "faz4", "history", "metrics")),
        *(f"scripts/faz4_{n}.py" for n in ("p1", "p2", "p3", "p6")))


def train(table, outer=None):
    """P3'ün A adayı, `outer` dışındaki koşularla. `outer=None`: 10 koşunun tamamı."""
    groups = inner_groups(table, outer)
    rest = [r for g in groups for r in g]
    parts = [(take(table, set(rest) - set(g), "train"), take(table, g, "val")) for g in groups]
    full, exclude = take(table, rest, "train"), p2.EXCLUDE[P2_NAME]
    raw = learn_tree(p2.SPEC[1], parts, full, full, fixed=p2.TREES, exclude=exclude, seed=SEED)
    inner, own, info = blended(parts, full, raw)
    pooled, scores = pd.concat([v for _, v in parts], ignore_index=True), np.concatenate(inner)
    encoder = Encoder.fit(full, p2.SPEC[1], exclude)
    trees = tree(info["max_depth"], info["min_child_weight"], full.y, p2.TREES).set_params(random_state=SEED).fit(encoder.transform(full), full.y)
    model = FrozenModel(encoder, trees, info["alfa"], pick_threshold(pooled, scores))
    if not np.array_equal(model.score(full), own):  # `learn_tree` modeli döndürmez; aynı model olduğu denetlenir
        raise RuntimeError("Son model yinelenemedi")
    return model, info | {"gruplar": groups, "ic_negatif": int((pooled.y == 0).sum()), "ic_yanlis_alarm": int(((pooled.y == 0) & (scores > model.threshold)).sum())}


def matches_p3(outer):
    """Aynı kod, `outer` dışarıdayken P3'te kaydedilen skorları ve eşiği birebir veriyor mu?"""
    model, _ = train(p2._TABLE["t"], outer)
    held = take(p2._TABLE["t"], [outer], "dis")
    old = pd.read_parquet(OUT / "p3_skorlar.parquet", filters=[("deney", "==", "A"), ("tohum", "==", SEED), ("run", "==", outer)])
    return np.array_equal(old["key"], held["key"]) and np.array_equal(old["skor"], model.score(held)) and bool((old["esik"] == model.threshold).all())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--deneme", action="store_true")
    parser.add_argument("--isci", type=int, default=6)
    args = parser.parse_args()
    names = (TREES_FILE, CONFIG_FILE, SUMMARY, SCORES, HASHES)
    if not args.deneme and any((OUT / n).exists() for n in names):
        raise SystemExit(f"{OUT}: donmuş model zaten var; üzerine yazılmaz.")
    clock = time.perf_counter()
    table = load_dev([p2.SPEC], workers=args.isci)[p2.SPEC]
    with ProcessPoolExecutor(args.isci, mp_context=get_context("spawn"), initializer=p2.start, initargs=(table,)) as pool:
        frozen, checks = pool.submit(train, table), {r: pool.submit(matches_p3, r) for r in DEV_RUNS}
        wrong = [r for r, f in checks.items() if not f.result()]
        model, info = frozen.result()
    if wrong:
        raise SystemExit(f"P3 skorları yinelenmedi: {wrong}; dosya yazılmadı.")
    print(f"P3 ile birebir aynı: {len(checks)}/10 koşu [{time.perf_counter() - clock:.0f} sn]")
    score = model.score(table)
    summary = {
        "protokol": "docs/06_faz4_plani.md, bölüm 11", "model": "A: XGBoost session, 200 ağaç, periyodiklik ve DoH süresi yok, skor birikimi",
        "kabul": "P3 ölçütü sağlanmadı; istisnayla kabul (bölüm 9)", "kosular": list(DEV_RUNS), "kenar": len(table), "pozitif": int(table.y.sum()),
        "tohum": SEED, "agac": p2.TREES, "fpr_butcesi": TARGET_FPR, "alfa": model.alpha, "esik": model.threshold, "ozellik": model.encoder.names(),
        "secim": info, "p3_yineleme": f"{len(checks)}/10 koşu birebir",
        "egitim_ici_alarm": {"sizinti": int(((score > model.threshold) & (table.y == 1)).sum()), "zararsiz": int(((score > model.threshold) & (table.y == 0)).sum()),
                             "uyari": "Model bu koşuları eğitimde gördü; başarı ölçüsü değildir."},
        "surumler": {p: version(p) for p in ("numpy", "pandas", "scikit-learn", "xgboost")}}
    print(json.dumps({k: v for k, v in summary.items() if k != "ozellik"}, ensure_ascii=False, indent=1))
    if args.deneme:
        return
    model.save(OUT)
    if not np.array_equal(FrozenModel.load(OUT).score(table), score):
        raise SystemExit("Kaydedilen model aynı skoru vermiyor; p6_* dosyaları geçersizdir.")
    table[[*IDS, "y", "label_raw"]].assign(ham_skor=model.raw(table), skor=score, alarm=score > model.threshold).to_parquet(OUT / SCORES, index=False)
    (OUT / SUMMARY).write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    level, window, back = p2.SPEC[1], p2.SPEC[0], p2.SPEC[2]
    inputs = sorted(p.relative_to(ROOT).as_posix() for r in DEV_RUNS for p in CACHE.glob(f"{r}_{level}_{window}_{back}_*.parquet"))
    if len(inputs) != len(DEV_RUNS):
        raise SystemExit(f"Beklenen 10 girdi tablosu, bulunan {len(inputs)}")
    hashes = {"model": {f"reports/faz4/{n}": digest(OUT / n) for n in names[:-1]}, "girdi": {n: digest(ROOT / n) for n in inputs},
              "kod": {n: digest(ROOT / n) for n in CODE}}
    (OUT / HASHES).write_text(json.dumps(hashes, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"yazıldı [{time.perf_counter() - clock:.0f} sn]")


if __name__ == "__main__":
    main()

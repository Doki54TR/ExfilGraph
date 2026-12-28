"""Faz 4 deney iskeleti: yalnızca geliştirme koşuları, koşu bazlı iç içe çapraz doğrulama (docs/06_faz4_plani.md).

`v2_test_*` koşuları buraya giremez: izin listesinde olmayan her koşu `LeakageError` verir.
"""
from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd

from .analysis import LeakageError
from .dataset import ROOT, load_tables, read_manifest
from .metrics import KINDS, evaluate, pick_threshold

POOL = ROOT / "configs/havuz_v2_2s.json"
OUT = ROOT / "reports/faz4"
DEV_RUNS = (*(f"v2_train_{i:02}" for i in range(1, 7)), *(f"v2_val_{i:02}" for i in range(1, 5)))
HARD_NEGATIVES = ("benign_cihaz_bulutu", "benign_kisisel_senkron")
INNER = 3


def require_dev(table: pd.DataFrame) -> pd.DataFrame:
    foreign = set(table["run"]) - set(DEV_RUNS)
    if foreign or "test" in set(table.get("split", ())):
        raise LeakageError(f"Faz 4 yalnızca geliştirme koşularını kullanır; yasak: {sorted(foreign) or 'test bölmesi'}")
    return table


def load_dev(specs: list[tuple[int, str, int]], manifest: Path = POOL, workers: int = 6) -> dict[tuple, pd.DataFrame]:
    """Geliştirme tabloları. `test` koşuları listeden okumadan önce çıkarılır, dosyaları hiç açılmaz."""
    conf = read_manifest(manifest)
    conf["kosular"] = [r for r in conf["kosular"] if r["ad"] in DEV_RUNS]
    if {r["ad"] for r in conf["kosular"]} != set(DEV_RUNS) or any(r["bolme"] == "test" for r in conf["kosular"]):
        raise LeakageError(f"{manifest}: geliştirme koşuları beklenen 10 koşu değil")
    return {spec: require_dev(t) for spec, t in load_tables(conf, specs, ("train", "val"), workers).items()}


def take(table: pd.DataFrame, runs, split: str) -> pd.DataFrame:
    """Seçilen koşular; `split`, o kattaki görevidir. Böylece `require_split` denetimleri katlarda da çalışır."""
    return require_dev(table)[table["run"].isin(list(runs))].assign(split=split).reset_index(drop=True)


def inner_groups(table: pd.DataFrame, outer: str) -> list[list[str]]:
    """Dışarıdaki koşu dışındakiler; sızıntısız koşu bir grubu pozitifsiz bırakmasın diye en sona konur."""
    leaks = table.groupby("run")["y"].sum()
    rest = sorted((r for r in leaks.index if r != outer), key=lambda r: (leaks[r] == 0, r))
    return [rest[i::INNER] for i in range(INNER)]


def nested_fold(table: pd.DataFrame, outer: str, learn: Callable) -> dict:
    """Bir dış kat. `learn(parçalar, tümü, dış)` -> (iç skorlar, dış skorlar, bilgi).

    `parçalar`: (train, val) çiftleri; `tümü`: 9 koşu. Dış koşunun etiketi `learn`e verilmez.
    """
    groups = inner_groups(table, outer)
    rest = [r for g in groups for r in g]
    parts = [(take(table, set(rest) - set(g), "train"), take(table, g, "val")) for g in groups]
    held = take(table, [outer], "dis")
    inner, score, info = learn(parts, take(table, rest, "train"), held.drop(columns=["y", "label_raw"]))
    pooled = pd.concat([v for _, v in parts], ignore_index=True)
    return {"kosu": outer, "tablo": held, "skor": score, "bilgi": info,
            "ic_tablo": pooled, "ic_skor": np.concatenate(inner),
            "esik": pick_threshold(pooled, np.concatenate(inner)),
            "grup_esikleri": [pick_threshold(v, s) for (_, v), s in zip(parts, inner)]}


def leak_schedule(runs=DEV_RUNS, pool: str = "havuz_v2_2s") -> dict[tuple[str, str, str], bool]:
    """(koşu, cihaz, hedef) -> zor negatifin aralığı log-normal mi. Yalnızca raporlama içindir, öznitelik yapılmaz."""
    found = {}
    for run in runs:
        if run not in DEV_RUNS:
            raise LeakageError(run)
        conf = json.loads((ROOT / "data/synthetic" / pool / run / "senaryo.json").read_text(encoding="utf-8"))
        for device in conf["cihazlar"].values():
            for act in device["etkinlik"]:
                if act["etiket"] in HARD_NEGATIVES:
                    found[run, device["ip"], act["hedefler"][0]] = "sigma" in act
    return found


def run_bootstrap(per_run: pd.DataFrame, draws: int = 5000, seed: int = 0) -> dict:
    """Koşuları yeniden örnekler: aynı koşunun kenarları bağımsız değildir. 10 koşuyla aralık kabadır."""
    rng = np.random.default_rng(seed)
    total = per_run[["tp", "poz", "fp", "neg"]].to_numpy()[rng.integers(0, len(per_run), (draws, len(per_run)))].sum(1)
    return {k: [float(q) for q in np.quantile(total[:, a] / total[:, b], (0.025, 0.975))]
            for k, a, b in (("recall_ga95", 0, 1), ("fpr_ga95", 2, 3))}


def summarize(folds: list[dict], run_s: int, lognormal: dict | None = None) -> dict:
    """Bütün dış koşular birlikte. Skor - eşik kullanılır; her koşu kendi katının eşiğiyle ölçülür."""
    table = pd.concat([f["tablo"] for f in folds], ignore_index=True)
    margin = np.concatenate([f["skor"] - f["esik"] for f in folds])
    overall = evaluate(table, margin, 0.0, run_s)
    rows = []
    for f in folds:
        y = f["tablo"]["y"].to_numpy() == 1
        alarm = f["skor"] > f["esik"]
        group_alarm = [f["skor"] > t for t in f["grup_esikleri"]]
        rows.append({"kosu": f["kosu"], "esik": f["esik"], "grup_esikleri": f["grup_esikleri"], "poz": int(y.sum()), "neg": int((~y).sum()),
                     "tp": int((alarm & y).sum()), "fp": int((alarm & ~y).sum()),
                     "grup_tp": [int((a & y).sum()) for a in group_alarm], "grup_fp": [int((a & ~y).sum()) for a in group_alarm],
                     "ap": float(evaluate(f["tablo"], f["skor"], f["esik"], run_s)["ap"]) if y.any() else None, "bilgi": f["bilgi"]})
    frame = pd.DataFrame(rows)
    events, first = overall["olaylar"], {}
    for kind in KINDS:
        waits = [e["ilk_alarm_pencere"] for n, e in events.items() if n.endswith(kind)]
        caught = [w for w in waits if w is not None]
        first[kind] = {"olay": len(waits), "yakalanan": len(caught), "ilk_pencerede": sum(w == 0 for w in caught),
                       "medyan": float(np.median(caught)) if caught else None, "en_gec": max(caught, default=None)}
    neg = frame["neg"].sum()
    out = {"genel": overall, "onyukleme": run_bootstrap(frame), "ilk_alarm": first, "kosular": rows,
           "kosu_ap_ortalama": float(frame["ap"].mean()),
           "esik_kararliligi": {
               "dokuz_kosu": {"en_az": float(frame.esik.min()), "medyan": float(frame.esik.median()), "en_cok": float(frame.esik.max()),
                              "std": float(frame.esik.std()), "fpr": float(frame.fp.sum() / neg)},
               "uc_kosu": {"en_az": float(min(map(min, frame.grup_esikleri))), "en_cok": float(max(map(max, frame.grup_esikleri))),
                           "std": float(np.std(np.concatenate(frame.grup_esikleri.to_list()), ddof=1)),
                           "fpr": float(np.sum(frame.grup_fp.to_list()) / (INNER * neg)),
                           "recall": float(np.sum(frame.grup_tp.to_list()) / (INNER * frame.poz.sum()))}}}
    if lognormal is not None:
        hard = table["label_raw"].isin(HARD_NEGATIVES).to_numpy()
        kind = np.array([lognormal.get(k, False) for k in zip(table.run, table.src_ip, table.dst_ip)])
        out["zor_negatif"] = {name: {"kenar": int(m.sum()), "yanlis_alarm": int((m & (margin > 0)).sum())}
                              for name, m in (("log_normal", hard & kind), ("duzenli", hard & ~kind), ("diger_zararsiz", ~hard & (table.y == 0).to_numpy()))}
    return out

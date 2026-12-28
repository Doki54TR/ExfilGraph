"""Faz 2 veri katmanı: önbellekli kenar tabloları, `train`'e dayalı öznitelik seçimi, model girdisi.

Seçim ve ölçekleme yalnızca `train` satırlarından yapılır; başka bölme gelirse `LeakageError` verilir.
"""
from __future__ import annotations

import hashlib
import json
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd

from .alt_edges import load_flows
from .analysis import (FEATURES, HIGH_CORRELATION, KEYS, Scaler, correlated_pairs, edge_table, feature_report,
                       require_split)
from .graph import DST_FEATURES, HOST_FEATURES
from .history import HISTORY_FEATURES, LOOKBACK, history_features

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "data/processed/faz2"
MASK_GAP = 0.10  # sınıflar arası eksik oranı farkı bunu aşarsa maske modele verilmez
# Yüksek korelasyonlu gruptan hangisinin kalacağı: yorumlanabilir ve sözlükte önceliği olan önce gelir.
KEEP_FIRST = ("bytes_up", "bytes_down", "uplink_ratio", "session_dur_mean", "edge_age", "iat_std",
              "long_periodicity", "long_interval")
DURATION = ("session_dur_mean", "active_span")
_CODE = ("flows.py", "graph.py", "alt_edges.py", "history.py", "analysis.py")


def cached_table(folder: Path, split: str, window_s: int, level: str, lookback: int = LOOKBACK) -> pd.DataFrame:
    """Bir koşunun kenar tablosu. Akış dosyası ya da çıkarım kodu değişirse yeniden hesaplanır."""
    digest = hashlib.sha256((folder / "akislar.parquet").read_bytes())
    for name in _CODE:
        digest.update((Path(__file__).parent / name).read_bytes())
    path = CACHE / f"{folder.name}_{level}_{window_s}_{lookback}_{digest.hexdigest()[:12]}.parquet"
    if path.exists():
        return pd.read_parquet(path).assign(split=split)
    if lookback == LOOKBACK:
        table = edge_table(load_flows(folder), window_s, level, folder.name, split, lookback)
        table["y"] = table["y"].astype(int)
    else:  # geçmiş uzunluğu yalnızca history sütunlarını etkiler; pahalı graf kurulumu yinelenmez
        base = cached_table(folder, split, window_s, level).drop(columns=list(HISTORY_FEATURES))
        table = base.merge(history_features(load_flows(folder), window_s, level, lookback).reset_index(),
                           on=KEYS, how="left", validate="one_to_one")
    CACHE.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(f".{os.getpid()}.kismi")
    table.to_parquet(partial, index=False)
    partial.rename(path)
    return table


def _job(args):
    return cached_table(*args)


def load_tables(manifest: dict, specs: list[tuple[int, str, int]], splits=("train", "val", "test"),
                workers: int = 6) -> dict[tuple[int, str, int], pd.DataFrame]:
    """specs: (pencere, düzey, geçmiş). Eksik koşu varsa hata verir; yarım havuzla sonuç üretilmez."""
    base = ROOT / "data/synthetic" / manifest["ad"]
    runs = [(base / r["ad"], r["bolme"]) for r in manifest["kosular"] if r["bolme"] in splits]
    missing = [p.name for p, _ in runs if not (p / "ozet.json").exists()]
    if missing:
        raise SystemExit(f"Havuz eksik: {missing}")
    # Uzun işler önce başlasın diye oturum düzeyi başa alınır.
    jobs = sorted(((s, r) for s, r in product(specs, runs)), key=lambda j: j[0][1] != "session")
    with ProcessPoolExecutor(workers) as pool:
        first = [j for j in jobs if j[0][2] == LOOKBACK]
        rest = [j for j in jobs if j[0][2] != LOOKBACK]  # bunlar ilk grubun önbelleğini kullanır
        done = [t for group in (first, rest) for t in pool.map(_job, [(r[0], r[1], *s) for s, r in group])]
        jobs = first + rest
    return {spec: pd.concat([t for (s, _), t in zip(jobs, done) if s == spec], ignore_index=True)
            .sort_values(["run", "w", "src_ip", "dst_ip", "key"], ignore_index=True) for spec in specs}


@dataclass(frozen=True)
class Selection:
    """Modele giren özellikler ve maskeler; `dropped` her elemenin nedenini tutar."""
    level: str
    features: list[str]
    masks: list[str]
    dropped: dict[str, str]
    risky_masks: dict[str, float]


def select_features(train: pd.DataFrame, level: str, exclude: tuple[str, ...] = ()) -> Selection:
    require_split(train, "train")
    report = feature_report(train)
    linked: dict[str, dict[str, float]] = {}
    for p in correlated_pairs(train, threshold=HIGH_CORRELATION):
        linked.setdefault(p["a"], {})[p["b"]] = p["rho"]
        linked.setdefault(p["b"], {})[p["a"]] = p["rho"]
    kept, dropped = [], {}
    for name in dict.fromkeys((*KEEP_FIRST, *FEATURES)):
        rival = next((k for k in kept if k in linked.get(name, {})), None)
        if name in exclude:
            dropped[name] = "deney dışı bırakıldı"
        elif report.loc[name, "sabit"]:
            dropped[name] = "sabit"
        elif name == "long_trend" and level != "pair":
            dropped[name] = "yalnızca çift düzeyinde anlamlı"
        elif rival:
            dropped[name] = f"{rival} ile rho={linked[name][rival]}"
        else:
            kept.append(name)
    kept.sort(key=FEATURES.index)
    gap = (report["eksik_sizinti"] - report["eksik_diger"]).astype(float)
    empty = [n for n in kept if report.loc[n, "eksik"] > 0]
    risky = {n: round(float(gap[n]), 3) for n in empty if abs(gap[n]) >= MASK_GAP}
    return Selection(level, kept, [n for n in empty if n not in risky], dropped, risky)


@dataclass(frozen=True)
class Encoder:
    """`train` ile fit edilen dönüşüm: ölçekle, [-8, 8] aralığına kırp, boşları medyana (0) koy, maskeleri ekle."""
    selection: Selection
    scaler: Scaler

    @classmethod
    def fit(cls, train: pd.DataFrame, level: str, exclude: tuple[str, ...] = ()) -> Encoder:
        return cls(select_features(train, level, exclude), Scaler.fit(train))

    def names(self, part: str = "all") -> list[str]:
        groups = {"host": HOST_FEATURES, "dst": DST_FEATURES}
        if part == "all":
            mine = self.selection.features
        elif part == "edge":
            mine = [f for f in self.selection.features if f not in HOST_FEATURES + DST_FEATURES]
        else:
            mine = [f for f in self.selection.features if f in groups[part]]
        return [*mine, *(f"{f}__dolu" for f in mine if f in self.selection.masks)]

    def transform(self, table: pd.DataFrame, part: str = "all") -> np.ndarray:
        scaled = self.scaler.transform(table).clip(-8, 8)
        columns = [table[n.removesuffix("__dolu")].notna().astype(float) if n.endswith("__dolu") else scaled[n].fillna(0)
                   for n in self.names(part)]
        return np.column_stack(columns).astype(np.float32)


def read_manifest(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))

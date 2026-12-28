"""Dondurulmuş model A: XGBoost `session` + skor birikimi (docs/06_faz4_plani.md, bölüm 11).

Yüklenen model yeniden eğitim gerektirmez; ölçek, özellik listesi, α ve eşik dosyadan gelir.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb

from .analysis import Scaler
from .birikim import PAIR, accumulate
from .dataset import Encoder, Selection
from .history import LOOKBACK

TREES_FILE, CONFIG_FILE = "p6_agaclar.ubj", "p6_model.json"


@dataclass(frozen=True)
class FrozenModel:
    encoder: Encoder
    trees: xgb.XGBClassifier
    alpha: float
    threshold: float
    lookback: int = LOOKBACK

    def margin(self, x: np.ndarray) -> np.ndarray:
        return self.trees.predict(x, output_margin=True).astype(float)

    def raw(self, table: pd.DataFrame) -> np.ndarray:
        """Birikimsiz ham skor (log-odds)."""
        return self.margin(self.encoder.transform(table))

    def score(self, table: pd.DataFrame) -> np.ndarray:
        """Karar skoru; alarm: skor > `threshold`. Tablo, çiftin önceki pencerelerini de içermelidir."""
        return accumulate(table, self.raw(table), self.alpha, self.lookback)

    def save(self, folder: Path) -> None:
        self.trees.save_model(folder / TREES_FILE)
        conf = {"alfa": self.alpha, "esik": self.threshold, "geriye_bakis": self.lookback, "ozellikler": self.encoder.names(),
                "secim": asdict(self.encoder.selection), "olcek": self.encoder.scaler.to_dict()}
        (folder / CONFIG_FILE).write_text(json.dumps(conf, ensure_ascii=False, indent=1), encoding="utf-8")

    @classmethod
    def load(cls, folder: Path) -> FrozenModel:
        conf = json.loads((folder / CONFIG_FILE).read_text(encoding="utf-8"))
        trees = xgb.XGBClassifier()
        trees.load_model(folder / TREES_FILE)
        encoder = Encoder(Selection(**conf["secim"]), Scaler(**conf["olcek"]))
        if encoder.names() != conf["ozellikler"]:
            raise ValueError("Özellik sırası kayıtla uyuşmuyor")
        return cls(encoder, trees, conf["alfa"], conf["esik"], conf["geriye_bakis"])


def evidence(table: pd.DataFrame, raw: np.ndarray, rows, alpha: float, lookback: int = LOOKBACK) -> dict[int, tuple[np.ndarray, np.ndarray]]:
    """Satır -> (skora giren satırlar, ağırlıkları). `raw[satırlar] @ ağırlık`, `accumulate` sonucuna eşittir.

    İlk satır kenarın kendisidir; kalanı çiftin önceki etkin pencerelerindeki en yüksek skorlu kenarlardır.
    """
    frame = table[[*PAIR, "w", "ch_doh"]].reset_index(drop=True).assign(s=raw)
    direct = frame[frame["ch_doh"] == 0].sort_values("s", ascending=False, kind="stable")
    best = direct.drop_duplicates([*PAIR, "w"])
    pairs = {k: g for k, g in best.groupby(PAIR)}
    found = {}
    for i in rows:
        me, past = frame.loc[i], []
        if me["ch_doh"] == 0:
            g = pairs[tuple(me[PAIR])]
            past = g.index[(g["w"] < me["w"]) & (g["w"] > me["w"] - lookback)].tolist()
        n = len(past)
        weight = alpha * n / (n + 1)
        found[int(i)] = np.array([i, *past], dtype=int), np.array([1 - weight, *[weight / max(n, 1)] * n])
    return found

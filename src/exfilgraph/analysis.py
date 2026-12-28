"""Öznitelik analizi: dağılım, eksik oranı, sınıf ayrılabilirliği, korelasyon ve ölçekleme.

Sızıntı (leakage) kuralı: her istatistik tek bir bölmeden, asıl kullanımda `train`'den hesaplanır.
Başka bölmeden tek satır bile gelirse `LeakageError` verilir.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd
from scipy.stats import rankdata

from .alt_edges import build_level_graphs, edge_key
from .graph import DST_FEATURES, EDGE_FEATURES, HOST_FEATURES
from .history import HISTORY_FEATURES, LOOKBACK, history_features

FEATURES = (*EDGE_FEATURES, *HISTORY_FEATURES, *HOST_FEATURES, *DST_FEATURES)
KEYS = ["w", "src_ip", "dst_ip", "key"]
HIGH_CORRELATION = 0.9
MIN_PER_CLASS = 5  # daha az örnekle AUC yorumlanamaz


class LeakageError(ValueError):
    """İstatistik, izin verilmeyen bir bölmeden hesaplanmak istendi."""


def edge_table(flows: pd.DataFrame, window_s: int, level: str, run: str, split: str,
               lookback: int = LOOKBACK) -> pd.DataFrame:
    """Kenar başına bir satır: kimlik sütunları, `y`, ham etiketler ve bütün öznitelikler."""
    rows = [{"w": g.graph["window"], "src_ip": u[1], "dst_ip": v[1], "key": key, **d,
             **{f: g.nodes[u][f] for f in HOST_FEATURES}, **{f: g.nodes[v][f] for f in DST_FEATURES}}
            for g in build_level_graphs(flows, window_s, level)
            for u, v, key, d in g.edges(keys=True, data=True)]
    raw = (flows.assign(w=(flows["ts_start"] // window_s).astype(int), key=edge_key(flows, level))
           .groupby(KEYS)["label_raw"].agg(lambda s: "+".join(sorted(set(s)))).rename("label_raw"))
    table = (pd.DataFrame(rows).set_index(KEYS).join(raw, validate="one_to_one")
             .join(history_features(flows, window_s, level, lookback), validate="one_to_one"))
    return table.reset_index().assign(run=run, split=split)


def require_split(table: pd.DataFrame, split: str) -> None:
    other = set(table["split"]) - {split}
    if other:
        raise LeakageError(f"Yalnızca '{split}' kullanılabilir, tabloda {sorted(other)} da var")


@dataclass(frozen=True)
class Scaler:
    """Yönü koruyan log sıkıştırma, ardından medyan/IQR ölçekleme. Boş değerler boş kalır."""
    split: str
    center: dict[str, float]
    scale: dict[str, float]

    @staticmethod
    def _squash(x: pd.DataFrame) -> pd.DataFrame:
        return np.sign(x) * np.log1p(x.abs())

    @classmethod
    def fit(cls, table: pd.DataFrame, split: str = "train") -> Scaler:
        require_split(table, split)
        x = cls._squash(table[list(FEATURES)].astype(float))
        iqr = x.quantile(0.75) - x.quantile(0.25)
        # Dar dağılımda IQR sıfır olabilir: önce standart sapma, o da sıfırsa 1.
        scale = iqr.where(iqr > 1e-9, x.std(ddof=0)).fillna(0)
        return cls(split, x.median().fillna(0).to_dict(), scale.where(scale > 1e-9, 1.0).to_dict())

    def transform(self, table: pd.DataFrame) -> pd.DataFrame:
        x = self._squash(table[list(FEATURES)].astype(float))
        return (x - pd.Series(self.center)) / pd.Series(self.scale)

    def to_dict(self) -> dict:
        return asdict(self)


def auc(values: pd.Series, y: pd.Series) -> float:
    """P(sızıntı > diğer); 0,5 ayrım yok. Boş değerler dışarıda kalır, örnek azsa NaN döner."""
    known = values.notna() & y.notna()
    v, positive = values[known].to_numpy(float), y[known].to_numpy(int) == 1
    n_pos, n_neg = int(positive.sum()), int((~positive).sum())
    if min(n_pos, n_neg) < MIN_PER_CLASS:
        return np.nan
    return float((rankdata(v)[positive].sum() - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg))


def feature_report(table: pd.DataFrame, split: str = "train") -> pd.DataFrame:
    """Öznitelik başına eksik oranı, çeyrekler ve tek başına ayırma gücü."""
    require_split(table, split)
    y, leak = table["y"], table["y"] == 1
    kinds = sorted({part for raw in table.loc[leak, "label_raw"] for part in raw.split("+") if part.startswith("exfil")})
    rows = {}
    for name in FEATURES:
        x = table[name].astype(float)
        row = {"eksik": x.isna().mean(), "eksik_sizinti": x[leak].isna().mean(), "eksik_diger": x[~leak].isna().mean(),
               "sabit": x.nunique() <= 1}
        for side, mask in (("sizinti", leak), ("diger", ~leak)):
            row |= {f"{side}_q{int(q * 100)}": x[mask].quantile(q) for q in (0.25, 0.5, 0.75)}
        row["auc"] = auc(x, y)
        row["ayirma"] = max(row["auc"], 1 - row["auc"])
        for kind in kinds:  # sızıntı türüne göre: o türün kenarları ile bütün sızıntısız kenarlar
            subset = ~leak | table["label_raw"].str.contains(kind, regex=False)
            row[f"auc_{kind}"] = auc(x[subset], y[subset])
        rows[name] = row
    return pd.DataFrame(rows).T.rename_axis("oznitelik")


def correlated_pairs(table: pd.DataFrame, split: str = "train", threshold: float = HIGH_CORRELATION) -> list[dict]:
    """|Spearman| eşiği aşan öznitelik çiftleri, güçlüden zayıfa."""
    require_split(table, split)
    x = table[list(FEATURES)].astype(float)
    x = x.loc[:, x.nunique() > 1]
    rho = x.corr("spearman", min_periods=30).to_numpy()
    i, j = np.where(np.triu(np.abs(np.nan_to_num(rho)) >= threshold, k=1))
    pairs = [{"a": x.columns[a], "b": x.columns[b], "rho": round(float(rho[a, b]), 3)} for a, b in zip(i, j)]
    return sorted(pairs, key=lambda p: -abs(p["rho"]))

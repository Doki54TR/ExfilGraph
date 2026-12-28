"""Pencereler arası kanıt biriktirme (docs/06_faz4_plani.md, bölüm 8).

Bütün değerler nedenseldir: t penceresi yalnızca t ve öncesini görür. DoH kenarlarında birikim yapılmaz;
çözümleyici meşru trafikle ortak olduğundan çift geçmişi sızıntıya ait değildir.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .history import LOOKBACK

PAIR = ["run", "src_ip", "dst_ip"]
POOLED = ("cum_size_up_mean", "cum_size_up_std", "cum_size_down_mean", "cum_size_down_std", "cum_uplink_ratio")
PER_BURST = ("burst_bytes_up", "burst_bytes_down", "burst_pkts_up", "size_up_cv")


def _window_sums(rows: pd.DataFrame, columns: list[str], lookback: int, include_now: bool) -> pd.DataFrame:
    """Çift ve pencere başına, son `lookback` penceredeki toplamlar. `rows` çift-pencere başına tek satırdır."""
    rows = rows.sort_values([*PAIR, "w"], ignore_index=True)
    out = np.zeros((len(rows), len(columns)))
    for idx in rows.groupby(PAIR).indices.values():
        w = rows["w"].to_numpy()[idx]
        values = rows[columns].to_numpy(float)[idx]
        for i in range(len(idx)):
            inside = slice(np.searchsorted(w, w[i] - lookback + 1), i + include_now)
            out[idx[i]] = values[inside].sum(0)
    return pd.concat([rows[[*PAIR, "w"]], pd.DataFrame(out, columns=columns)], axis=1)


def add_features(table: pd.DataFrame, lookback: int = LOOKBACK) -> pd.DataFrame:
    """`POOLED` ve `PER_BURST` sütunlarını ekler; satır sırası değişmez."""
    direct = table["ch_doh"] == 0
    sums = table.loc[direct, [*PAIR, "w", "bytes_up", "bytes_down"]].astype({"bytes_up": float, "bytes_down": float})
    for side in ("up", "down"):
        n, mean, std = (table.loc[direct, c].fillna(0) for c in (f"pkts_{side}", f"size_{side}_mean", f"size_{side}_std"))
        sums = sums.assign(**{f"n_{side}": n, f"s_{side}": n * mean, f"q_{side}": n * (std ** 2 + mean ** 2)})
    columns = [c for c in sums if c not in (*PAIR, "w")]
    total = _window_sums(sums.groupby([*PAIR, "w"], as_index=False)[columns].sum(), columns, lookback, True)
    pooled = total[[*PAIR, "w"]].copy()
    for side in ("up", "down"):
        n = total[f"n_{side}"].where(total[f"n_{side}"] > 0)
        mean = total[f"s_{side}"] / n
        pooled[f"cum_size_{side}_mean"] = mean
        pooled[f"cum_size_{side}_std"] = np.sqrt((total[f"q_{side}"] / n - mean ** 2).clip(lower=0))
    volume = total["bytes_up"] + total["bytes_down"]
    pooled["cum_uplink_ratio"] = total["bytes_up"] / volume.where(volume > 0)
    merged = table.merge(pooled, on=[*PAIR, "w"], how="left", validate="many_to_one")
    merged.loc[~direct.to_numpy(), list(POOLED)] = np.nan
    bursts = table["n_bursts"].where(table["n_bursts"] > 0).to_numpy()
    return merged.assign(burst_bytes_up=table["bytes_up"].to_numpy() / bursts, burst_bytes_down=table["bytes_down"].to_numpy() / bursts,
                         burst_pkts_up=table["pkts_up"].to_numpy() / bursts, size_up_cv=(table["size_up_std"] / table["size_up_mean"]).to_numpy())


def accumulate(table: pd.DataFrame, score: np.ndarray, alpha: float, lookback: int = LOOKBACK) -> np.ndarray:
    """Skoru çiftin önceki pencerelerdeki ortalama skoruyla harmanlar; geçmişi olmayan kenarın skoru değişmez."""
    direct = (table["ch_doh"] == 0).to_numpy()
    rows = table[[*PAIR, "w"]].assign(s=score, n=1.0)
    best = rows[direct].groupby([*PAIR, "w"], as_index=False).agg(s=("s", "max"), n=("n", "max"))
    past = rows[[*PAIR, "w"]].merge(_window_sums(best, ["s", "n"], lookback, False), on=[*PAIR, "w"], how="left", validate="many_to_one")
    n = np.where(direct, past["n"].fillna(0), 0.0)
    weight = alpha * n / (n + 1)
    return (1 - weight) * score + weight * past["s"].fillna(0).to_numpy() / np.maximum(n, 1)

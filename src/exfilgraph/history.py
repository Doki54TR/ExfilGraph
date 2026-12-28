"""Uzun geçmişli periyodiklik ve eğilim (docs/04_faz2_on_hazirlik.md).

t penceresinin değeri yalnızca (t - lookback, t] aralığındaki pencerelerden hesaplanır; gelecek görülmez.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .alt_edges import edge_key
from .flows import BURST_GAP_S
from .graph import periodicity

LOOKBACK = 12  # 300 sn'lik pencerelerle 1 saat
HISTORY_FEATURES = ("long_n_bursts", "long_periodicity", "long_interval", "long_bytes_up",
                    "long_presence", "long_trend")
MIN_TREND_WINDOWS = 3


def _merge_boundary_bursts(flows: pd.DataFrame) -> pd.Series:
    """Pencere sınırı süren bir patlamayı ikiye böler; devam eden parçanın başını siler."""
    ordered = flows.sort_values("ts_start")
    previous_end = ordered.groupby("session")["ts_end"].shift()
    continues = (ordered["ts_start"] - previous_end) < BURST_GAP_S
    bursts = [list(b)[1:] if c and len(b) and b[0] - start < BURST_GAP_S else list(b)
              for b, c, start in zip(ordered["bursts"], continues, ordered["ts_start"])]
    return pd.Series(bursts, index=ordered.index).reindex(flows.index)


def _trend(values: np.ndarray) -> float:
    """log2(1 + bayt) değerinin pencere başına değişimi; +1, her pencerede ikiye katlanma demektir."""
    if len(values) < MIN_TREND_WINDOWS:
        return np.nan
    return float(np.polyfit(np.arange(len(values)), np.log2(1 + values), 1)[0])


def history_features(flows: pd.DataFrame, window_s: int, level: str = "pair",
                     lookback: int = LOOKBACK) -> pd.DataFrame:
    """Kenarın etkin olduğu her pencere için bir satır; dizin: (w, src_ip, dst_ip, key)."""
    flows = flows.assign(w=(flows["ts_start"] // window_s).astype(int), key=edge_key(flows, level),
                         bursts=_merge_boundary_bursts(flows))
    rows = {}
    for edge, g in flows.groupby(["src_ip", "dst_ip", "key"]):
        up = g.groupby("w")["bytes_up"].sum()
        bursts = {w: [t for b in part for t in b] for w, part in g.groupby("w")["bursts"]}
        first = int(up.index[0])
        for w in map(int, up.index):
            start = max(first, w - lookback + 1)  # kenarın doğumundan öncesi "sessizlik" sayılmaz
            span = range(start, w + 1)
            times = sorted(t for k in span for t in bursts.get(k, ()))
            volume = up.reindex(span, fill_value=0).to_numpy(float)
            rows[(w, *edge)] = (
                len(times), periodicity(times), float(np.median(np.diff(times))) if len(times) > 1 else np.nan,
                float(volume.sum()), float((volume > 0).mean()), _trend(volume))
    index = pd.MultiIndex.from_tuples(rows, names=["w", "src_ip", "dst_ip", "key"])
    return pd.DataFrame(list(rows.values()), index=index, columns=list(HISTORY_FEATURES)).sort_index()

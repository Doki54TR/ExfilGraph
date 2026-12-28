"""Sızıntı kenarlarının ne kadarı zararsız trafikle karışık? Ortak DoH bağlantısını da sayar.

`alt_edges.dilution` bir oturumun tek etiketli olduğunu varsayar; v2'de bu doğru değildir, çünkü aynı
oturumda hem meşru hem tünel sorgusu bulunur. v1 verisinde iki işlev aynı sonucu verir.
"""
from __future__ import annotations

import pandas as pd

LEVEL_KEYS = {"pair": [], "channel": ["channel"], "session": ["session"]}


def dilution(flows: pd.DataFrame, window_s: int) -> dict[str, dict]:
    """Düzey başına kenar, pozitif ve karışık pozitif sayısı; sorgu kaydı varsa sızıntının medyan sorgu payı."""
    leak = flows["target"] == 1
    counted = "sizinti_sorgu" in flows
    frame = flows[["src_ip", "dst_ip", "channel", "session"]].assign(
        w=(flows["ts_start"] // window_s).astype(int), leak=leak,
        benign=~leak | (flows["zararsiz_sorgu"] > 0) if counted else ~leak,
        q_leak=flows["sizinti_sorgu"] if counted else 0, q_benign=flows["zararsiz_sorgu"] if counted else 0)
    report = {}
    for level, extra in LEVEL_KEYS.items():
        edges = frame.groupby(["w", "src_ip", "dst_ip", *extra]).agg(
            leak=("leak", "any"), benign=("benign", "any"), q_leak=("q_leak", "sum"), q_benign=("q_benign", "sum"))
        pos = edges[edges.leak]
        report[level] = {"kenar": len(edges), "pozitif": len(pos), "karisik": int(pos.benign.sum())}
        asked = pos[pos.q_leak > 0]
        if len(asked):
            report[level]["sizinti_sorgu_payi_medyan"] = round(float((asked.q_leak / (asked.q_leak + asked.q_benign)).median()), 3)
    return report

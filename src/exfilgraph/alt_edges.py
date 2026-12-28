"""Alternatif kenar düzeyleri: cihaz-hedef çifti yerine kanal ya da oturum (docs/04_faz2_on_hazirlik.md).

Düğümler ve düğüm özellikleri her düzeyde aynıdır. Kanal ve oturum düzeyinde aynı iki düğüm
arasında birden çok paralel kenar bulunur. `to_heterodata` bu grafları değişmeden kabul eder.
"""
from __future__ import annotations

import json
from pathlib import Path

import networkx as nx
import pandas as pd

from .flows import BASE_WINDOW_S, read_flows
from .graph import build_graphs
from .labels import label_sim_flows
from .verify import INTERNAL

LEVELS = {"pair": None, "channel": "channel", "session": "session"}
_SEP = "|"


def load_flows(run_dir: str | Path, slice_s: int = BASE_WINDOW_S) -> pd.DataFrame:
    """Etiketli akış dilimleri. Taban dilim Parquet'ten okunur; başka uzunluk PCAP'ten yeniden çıkarılır."""
    run_dir = Path(run_dir)
    parquet = run_dir / "akislar.parquet"
    conf = json.loads((run_dir / "senaryo.json").read_text(encoding="utf-8"))
    stored_s = BASE_WINDOW_S if conf["sure_s"] >= 600 else 15  # sim/havuz_uret.py kısa koşularda 15 sn kullanır
    if slice_s == stored_s and parquet.exists():
        return pd.read_parquet(parquet)
    flows = read_flows(run_dir / "trafik.pcap.gz", INTERNAL, slice_s, frozenset(conf["cozumleyiciler"]))
    return label_sim_flows(flows, run_dir)


def edge_key(flows: pd.DataFrame, level: str) -> pd.Series:
    """Her dilimin ait olduğu paralel kenarın anahtarı; çift düzeyinde boştur."""
    column = LEVELS[level]
    return flows[column].astype(str) if column else pd.Series("", index=flows.index)


def build_level_graphs(flows: pd.DataFrame, window_s: int, level: str = "pair") -> list[nx.MultiDiGraph]:
    """`build_graphs` ile aynı özellikleri seçilen düzeyde üretir.

    Kenar geçmişi (`is_new_edge`, `edge_age`, `hist_*`) o düzeyin anahtarına aittir: oturum düzeyinde
    "bu oturum daha önce görüldü mü" demektir. Anahtar yalnızca kimliktir, öznitelik değildir.
    """
    bases = build_graphs(flows, window_s)
    fines = bases
    if LEVELS[level]:
        fines = build_graphs(flows.assign(dst_ip=flows["dst_ip"] + _SEP + edge_key(flows, level)), window_s)
    result = []
    for base, fine in zip(bases, fines, strict=True):
        graph = nx.MultiDiGraph(**base.graph, level=level)
        graph.add_nodes_from(base.nodes(data=True))
        for host, (kind, name), attrs in fine.edges(data=True):
            dst_ip, _, key = name.partition(_SEP)
            graph.add_edge(host, (kind, dst_ip), key=key, **attrs)
        result.append(graph)
    return result


def dilution(flows: pd.DataFrame, window_s: int) -> dict[str, dict]:
    """Her düzeyde sızıntı kenarlarının kaçı zararsız trafikle karışık?"""
    w = (flows["ts_start"] // window_s).astype(int)
    report = {}
    for level in LEVELS:
        groups = flows.assign(w=w, key=edge_key(flows, level)).groupby(["w", "src_ip", "dst_ip", "key"])
        stats = groups["target"].agg(["min", "max"])
        leak = stats[stats["max"] == 1]
        report[level] = {"kenar": len(stats), "pozitif": len(leak), "karisik": int((leak["min"] == 0).sum())}
    return report

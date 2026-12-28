"""Akış dilimleri -> pencere başına iç cihaz / dış hedef grafı (docs/02_graf_ozellik_sozlugu.md).

Geçmişe dayalı tüm özellikler nedenseldir: t penceresi yalnızca t'den önceki pencereleri görür.
"""
from __future__ import annotations

from collections import defaultdict

import networkx as nx
import numpy as np
import pandas as pd

CHANNELS = ("tls", "doh", "quic", "other")
EDGE_FEATURES = (
    "n_sessions", "bytes_up", "bytes_down", "uplink_ratio", "pkts_up", "pkts_down",
    "size_up_mean", "size_up_std", "size_down_mean", "size_down_std",
    "iat_mean", "iat_std", "session_dur_mean", "active_span", "rate_up",
    "n_bursts", "periodicity", "is_new_edge", "edge_age", "hist_bytes_up", "hist_presence",
    "ch_tls", "ch_doh", "ch_quic", "ch_other",
)
HOST_FEATURES = ("out_degree", "new_dst", "dst_entropy", "host_bytes_up", "host_uplink_ratio",
                 "host_sessions", "up_vs_history")
DST_FEATURES = ("in_degree", "dst_bytes_up", "dst_uplink_ratio", "top_host_share", "dst_age")
MIN_BURSTS = 4


def periodicity(times: list[float]) -> float:
    """1 = sabit aralık, 0 = Poisson kadar ya da daha düzensiz (1 - varyasyon katsayısı)."""
    if len(times) < MIN_BURSTS:
        return np.nan
    gaps = np.diff(np.sort(times))
    return float(max(0.0, 1.0 - gaps.std() / gaps.mean())) if gaps.mean() > 0 else np.nan


def _pooled(group: pd.DataFrame, side: str) -> tuple[float, float]:
    """Dilim ortalama/standart sapmalarını paket sayısıyla birleştirir."""
    part = group[group[f"pkts_{side}"] > 0]
    if part.empty:
        return np.nan, np.nan
    n = part[f"pkts_{side}"]
    mean = np.average(part[f"size_{side}_mean"], weights=n)
    second = np.average(part[f"size_{side}_std"] ** 2 + part[f"size_{side}_mean"] ** 2, weights=n)
    return float(mean), float(np.sqrt(max(0.0, second - mean ** 2)))


def _ratio(up: float, down: float) -> float:
    return float(up / (up + down)) if up + down > 0 else np.nan


def build_graphs(flows: pd.DataFrame, window_s: int) -> list[nx.DiGraph]:
    """Kronolojik graf dizisi. `window_s`, akış dilimi uzunluğunun tam katı olmalıdır.

    `target` sütunu varsa kenar etiketi: herhangi bir dilim 1 ise 1; yoksa tümü 0 ise 0; aksi halde None.
    """
    flows = flows.assign(w=(flows["ts_start"] // window_s).astype(int))
    first = int(flows["w"].min())
    edge_seen: dict[tuple, int] = {}
    edge_windows: dict[tuple, int] = defaultdict(int)
    edge_bytes: dict[tuple, float] = defaultdict(float)
    dst_seen: dict[str, int] = {}
    host_hist: dict[str, list[float]] = defaultdict(list)
    graphs = []

    for w, in_window in flows.groupby("w"):
        graph = nx.DiGraph(window=int(w), t_start=int(w) * window_s, window_s=window_s)
        for (src, dst), g in in_window.groupby(["src_ip", "dst_ip"]):
            key = (src, dst)
            up, down = int(g["bytes_up"].sum()), int(g["bytes_down"].sum())
            bursts = sorted(t for times in g["bursts"] for t in times)
            size_up, size_down = _pooled(g, "up"), _pooled(g, "down")
            pkts = g["pkts_up"] + g["pkts_down"]
            has_iat = g["iat_mean"].notna()
            iat = (tuple(np.average(g.loc[has_iat, c], weights=pkts[has_iat]) for c in ("iat_mean", "iat_std"))
                   if has_iat.any() else (np.nan, np.nan))
            sessions = g.groupby("session").agg(a=("ts_start", "min"), b=("ts_end", "max"))
            age = w - edge_seen.get(key, w)
            attrs = {
                "n_sessions": len(sessions), "bytes_up": up, "bytes_down": down,
                "uplink_ratio": _ratio(up, down),
                "pkts_up": int(g["pkts_up"].sum()), "pkts_down": int(g["pkts_down"].sum()),
                "size_up_mean": size_up[0], "size_up_std": size_up[1],
                "size_down_mean": size_down[0], "size_down_std": size_down[1],
                "iat_mean": float(iat[0]), "iat_std": float(iat[1]),
                "session_dur_mean": float((sessions["b"] - sessions["a"]).mean()),
                "active_span": float(g["ts_end"].max() - g["ts_start"].min()),
                "rate_up": up / window_s, "n_bursts": len(bursts), "periodicity": periodicity(bursts),
                "is_new_edge": int(key not in edge_seen), "edge_age": int(age),
                "hist_bytes_up": edge_bytes[key],
                "hist_presence": edge_windows[key] / (w - first) if w > first else np.nan,
            }
            for channel in CHANNELS:
                attrs[f"ch_{channel}"] = float(g.loc[g["channel"] == channel, "bytes_up"].sum() / up) if up else 0.0
            if "target" in g:
                known = g["target"].dropna()
                attrs["y"] = 1 if (known == 1).any() else 0 if len(known) == len(g) else None
            graph.add_edge(("host", src), ("dst", dst), **attrs)

        for node in list(graph):
            kind, ip = node
            edges = [d for *_, d in (graph.out_edges if kind == "host" else graph.in_edges)(node, data=True)]
            ups = np.array([e["bytes_up"] for e in edges], float)
            up, down = float(ups.sum()), float(sum(e["bytes_down"] for e in edges))
            share = ups[ups > 0] / up if up else np.array([])
            if kind == "host":
                hist = host_hist[ip]
                graph.nodes[node].update(
                    kind=kind, out_degree=len(edges), new_dst=sum(e["is_new_edge"] for e in edges),
                    dst_entropy=abs(float(-(share * np.log2(share)).sum())),
                    host_bytes_up=up, host_uplink_ratio=_ratio(up, down),
                    host_sessions=sum(e["n_sessions"] for e in edges),
                    up_vs_history=float(np.log2((up + 1) / (np.median(hist) + 1))) if hist else np.nan)
            else:
                graph.nodes[node].update(
                    kind=kind, in_degree=len(edges), dst_bytes_up=up, dst_uplink_ratio=_ratio(up, down),
                    top_host_share=float(share.max()) if len(share) else np.nan,
                    dst_age=int(w - dst_seen.get(ip, w)))

        # Geçmiş durumu ancak pencere tamamlandıktan sonra güncellenir.
        for (_, src), (_, dst), d in graph.edges(data=True):
            edge_seen.setdefault((src, dst), w)
            dst_seen.setdefault(dst, w)
            edge_windows[(src, dst)] += 1
            edge_bytes[(src, dst)] += d["bytes_up"]
        for (kind, ip), d in graph.nodes(data=True):
            if kind == "host":
                host_hist[ip].append(d["host_bytes_up"])
        graphs.append(graph)
    return graphs


def to_heterodata(graph: nx.DiGraph):
    """PyTorch Geometric HeteroData'ya çevirir. NaN -> 0 ve ayrı geçerlilik maskesi."""
    import torch
    from torch_geometric.data import HeteroData

    def tensor(rows, names):
        x = torch.tensor([[float(r[n]) for n in names] for r in rows], dtype=torch.float)
        return torch.cat([torch.nan_to_num(x), (~torch.isnan(x)).float()], dim=1)

    data = HeteroData()
    index: dict[tuple, int] = {}
    for kind, names in (("host", HOST_FEATURES), ("dst", DST_FEATURES)):
        nodes = [n for n in graph if n[0] == kind]
        index.update({n: i for i, n in enumerate(nodes)})
        data[kind].x = tensor([graph.nodes[n] for n in nodes], names)
        data[kind].ip = [n[1] for n in nodes]  # kimlik yalnızca takip içindir, öznitelik değildir
    edges = list(graph.edges(data=True))
    pairs = torch.tensor([[index[u], index[v]] for u, v, _ in edges], dtype=torch.long).t()
    attr = tensor([d for *_, d in edges], EDGE_FEATURES)
    data["host", "sends_to", "dst"].edge_index = pairs
    data["host", "sends_to", "dst"].edge_attr = attr
    data["dst", "rev_sends_to", "host"].edge_index = pairs.flip(0)
    data["dst", "rev_sends_to", "host"].edge_attr = attr
    y = [d.get("y") for *_, d in edges]
    data["host", "sends_to", "dst"].y = torch.tensor([-1 if v is None else v for v in y])
    return data

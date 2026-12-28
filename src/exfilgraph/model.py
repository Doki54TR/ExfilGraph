"""Zamansal GNN: pencere içinde GATv2 mesajlaşması, pencereler arasında düğüm başına nedensel GRU, kenar sınıflandırma."""
from __future__ import annotations

import copy
from dataclasses import dataclass

import numpy as np
import pandas as pd
import torch
from sklearn.metrics import average_precision_score
from torch import nn
from torch_geometric.nn import GATv2Conv

from .dataset import Encoder


@dataclass
class RunGraph:
    """Bir koşunun bütün pencereleri. Farklı pencerelerin düğümleri ayrıdır, zamanı yalnızca GRU taşır."""
    edge_x: torch.Tensor
    edge_index: torch.Tensor  # (cihaz düğümü, hedef düğümü)
    x: dict[str, torch.Tensor]
    slot: dict[str, tuple[torch.Tensor, torch.Tensor]]  # düğüm -> (varlık, pencere)
    size: dict[str, tuple[int, int]]
    y: torch.Tensor


def run_graph(table: pd.DataFrame, encoder: Encoder) -> RunGraph:
    """`table` tek koşuya aittir; IP yalnızca düğümleri pencereler arasında eşlemek için kullanılır."""
    if table["run"].nunique() != 1:
        raise ValueError("Tek koşu bekleniyor")
    w = (table["w"] - table["w"].min()).to_numpy()
    ends, x, slot, size = [], {}, {}, {}
    for kind, column in (("host", "src_ip"), ("dst", "dst_ip")):
        entity = pd.factorize(table[column], sort=True)[0]
        steps = int(w.max()) + 1
        unique, first, inverse = np.unique(entity * steps + w, return_index=True, return_inverse=True)
        ends.append(inverse)
        x[kind] = torch.from_numpy(encoder.transform(table.iloc[first], kind))
        slot[kind] = (torch.from_numpy(unique // steps), torch.from_numpy(unique % steps))
        size[kind] = (int(entity.max()) + 1, steps)
    return RunGraph(torch.from_numpy(encoder.transform(table, "edge")), torch.from_numpy(np.stack(ends)).long(),
                    x, slot, size, torch.tensor(table["y"].to_numpy(), dtype=torch.float))


class TemporalGNN(nn.Module):
    """use_graph=False ve use_time=False iken aynı girdiyi gören sıradan bir MLP'dir (karşılaştırma için)."""

    def __init__(self, dims: dict[str, int], hidden: int = 32, heads: int = 2, dropout: float = 0.2,
                 use_graph: bool = True, use_time: bool = True):
        super().__init__()
        self.use_graph, self.use_time = use_graph, use_time
        self.encode = nn.ModuleDict({k: nn.Sequential(nn.Linear(d, hidden), nn.LayerNorm(hidden), nn.ReLU()) for k, d in dims.items()})
        if use_graph:
            self.conv = nn.ModuleDict({k: GATv2Conv((hidden, hidden), hidden // heads, heads, edge_dim=hidden,
                                                    add_self_loops=False) for k in ("host", "dst")})
        if use_time:
            self.gru = nn.ModuleDict({k: nn.GRU(hidden, hidden, batch_first=True) for k in ("host", "dst")})
        self.head = nn.Sequential(nn.Dropout(dropout), nn.Linear(3 * hidden, hidden), nn.ReLU(), nn.Dropout(dropout), nn.Linear(hidden, 1))

    def forward(self, g: RunGraph, edge_x=None, host_x=None, dst_x=None) -> torch.Tensor:
        e = self.encode["edge"](g.edge_x if edge_x is None else edge_x)
        n = {"host": self.encode["host"](g.x["host"] if host_x is None else host_x),
             "dst": self.encode["dst"](g.x["dst"] if dst_x is None else dst_x)}
        if self.use_graph:
            n = {"dst": n["dst"] + self.conv["dst"]((n["host"], n["dst"]), g.edge_index, e),
                 "host": n["host"] + self.conv["host"]((n["dst"], n["host"]), g.edge_index.flip(0), e)}
        if self.use_time:
            for kind in ("host", "dst"):
                grid = n[kind].new_zeros(*g.size[kind], n[kind].shape[1]).index_put(g.slot[kind], n[kind])
                n[kind] = n[kind] + self.gru[kind](grid)[0][g.slot[kind]]
        return self.head(torch.cat([e, n["host"][g.edge_index[0]], n["dst"][g.edge_index[1]]], 1)).squeeze(1)


def score(model: TemporalGNN, graphs: list[RunGraph]) -> np.ndarray:
    """Logit; eşik taramasında sigmoid doygunluğu olmasın diye olasılığa çevrilmez."""
    model.eval()
    with torch.no_grad():
        return np.concatenate([model(g).numpy() for g in graphs]).astype(float)


def fit(train: list[RunGraph], val: list[RunGraph], dims: dict[str, int], seed: int, epochs: int = 120,
        patience: int = 25, lr: float = 3e-3, **options) -> tuple[TemporalGNN, dict]:
    """Koşu başına bir güncelleme; `val` ortalama kesinliği (AP) ile erken durdurma."""
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    model = TemporalGNN(dims, **options)
    optimizer = torch.optim.AdamW(model.parameters(), lr, weight_decay=1e-3)
    y = torch.cat([g.y for g in train])
    loss_fn = nn.BCEWithLogitsLoss(pos_weight=((y == 0).sum() / y.sum()).sqrt())
    y_val = np.concatenate([g.y.numpy() for g in val])
    best, state, best_epoch, epoch = -1.0, None, 0, 0
    for epoch in range(1, epochs + 1):
        model.train()
        for i in rng.permutation(len(train)):
            optimizer.zero_grad()
            loss_fn(model(train[i]), train[i].y).backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
        ap = average_precision_score(y_val, score(model, val))
        if ap > best:
            best, state, best_epoch = ap, copy.deepcopy(model.state_dict()), epoch
        elif epoch - best_epoch >= patience:
            break
    model.load_state_dict(state)
    return model, {"val_ap": float(best), "en_iyi_tur": best_epoch, "tur": epoch}

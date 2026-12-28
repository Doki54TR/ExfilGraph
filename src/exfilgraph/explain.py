"""Alarm açıklamaları: ağaç modelinde SHAP katkıları, GNN'de Integrated Gradients ile özellik ve kenar katkısı."""
from __future__ import annotations

import numpy as np
import pandas as pd
import torch

from .model import RunGraph, TemporalGNN


def tree_contributions(model, x: np.ndarray, names: list[str]) -> pd.DataFrame:
    """XGBoost'un kesin TreeSHAP değerleri (log-odds); satır toplamı + `taban` = modelin ham skoru."""
    import xgboost as xgb

    raw = model.get_booster().predict(xgb.DMatrix(x), pred_contribs=True)
    return pd.DataFrame(raw, columns=[*names, "taban"])


def gnn_contributions(model: TemporalGNN, graph: RunGraph, edge: int, names: dict[str, list[str]], steps: int = 64) -> dict:
    """Bir kenarın logitini girdilere dağıtır. Taban çizgi: bütün özellikler `train` medyanında (0).

    `kenar`: mesajlaşma ve GRU üzerinden katkı veren her kenarın payı (kendisi dahil); `artik`: tamlık hatası.
    """
    model.eval()
    inputs = (graph.edge_x, graph.x["host"], graph.x["dst"])
    total = [torch.zeros_like(x) for x in inputs]
    for a in (np.arange(steps) + 0.5) / steps:
        scaled = [(x * float(a)).requires_grad_() for x in inputs]
        for t, g in zip(total, torch.autograd.grad(model(graph, *scaled)[edge], scaled, allow_unused=True)):
            if g is not None:
                t += g / steps
    parts = [(x * t).detach().numpy() for x, t in zip(inputs, total)]
    with torch.no_grad():
        logit = float(model(graph)[edge])
        base = float(model(graph, *(torch.zeros_like(x) for x in inputs))[edge])
    own = {**dict(zip(names["edge"], parts[0][edge])),
           **{n: v for kind, p, row in (("host", parts[1], 0), ("dst", parts[2], 1))
              for n, v in zip(names[kind], p[graph.edge_index[row, edge]])}}
    explained = sum(float(p.sum()) for p in parts)
    return {"logit": logit, "taban": base, "artik": logit - base - explained,
            "ozellik": {k: float(v) for k, v in own.items()}, "kenar": parts[0].sum(1)}

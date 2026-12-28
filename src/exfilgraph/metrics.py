"""Eşik seçimi ve başarı ölçüleri. Eşik yalnızca `val` üzerinde seçilir."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import beta
from sklearn.metrics import average_precision_score, roc_auc_score

from .analysis import require_split

TARGET_FPR, TARGET_RECALL = 0.0005, 0.95
KINDS = ("exfil_tls", "exfil_quic", "exfil_doh")


def interval(k: int, n: int, level: float = 0.95) -> list[float]:
    """Clopper-Pearson kesin güven aralığı (örnekler bağımsız varsayılır; gerçekte iyimserdir)."""
    if n == 0:
        return [0.0, 1.0]
    a = (1 - level) / 2
    return [float(beta.ppf(a, k, n - k + 1)) if k else 0.0, float(beta.ppf(1 - a, k + 1, n - k)) if k < n else 1.0]


def pick_threshold(val: pd.DataFrame, score: np.ndarray, max_fpr: float = TARGET_FPR) -> float:
    """FPR <= max_fpr koşulunu sağlayan en düşük eşik (alarm: skor > eşik); böylece recall en yüksektir."""
    require_split(val, "val")
    negative = np.sort(score[val["y"].to_numpy() == 0])[::-1]
    return float(negative[int(np.floor(max_fpr * len(negative)))])  # izin verilen yanlış alarmdan sonraki ilk skor


def evaluate(table: pd.DataFrame, score: np.ndarray, threshold: float, run_s: int) -> dict:
    y, alarm = table["y"].to_numpy() == 1, score > threshold
    tp, fp, pos, neg = int((alarm & y).sum()), int((alarm & ~y).sum()), int(y.sum()), int((~y).sum())
    precision, recall = tp / (tp + fp) if tp + fp else 0.0, tp / pos
    device_days = sum(g["src_ip"].nunique() for _, g in table.groupby("run")) * run_s / 86400
    kinds, events = {}, {}
    for kind in KINDS:
        mine = table["label_raw"].str.contains(kind, regex=False).to_numpy()
        kinds[kind] = {"kenar": int(mine.sum()), "yakalanan": int((mine & alarm).sum())}
        for run in sorted(table.loc[mine, "run"].unique()):
            part = mine & (table["run"] == run).to_numpy()
            hit = table["w"].to_numpy()[part & alarm]
            events[f"{run}/{kind}"] = {"kenar": int(part.sum()), "yakalanan": int((part & alarm).sum()),
                                       "ilk_alarm_pencere": int(hit.min() - table["w"].to_numpy()[part].min()) if len(hit) else None}
    return {
        "esik": threshold, "kenar": len(table), "pozitif": pos, "tp": tp, "fp": fp,
        "precision": precision, "recall": recall, "recall_ga95": interval(tp, pos),
        "f1": 2 * precision * recall / (precision + recall) if tp else 0.0,
        "auc": float(roc_auc_score(y, score)), "ap": float(average_precision_score(y, score)),
        "fpr": fp / neg, "fpr_ga95": interval(fp, neg), "cihaz_gun_yanlis_alarm": fp / device_days,
        "turler": kinds, "olaylar": events, "olay_yakalanan": sum(e["yakalanan"] > 0 for e in events.values()),
        "olay": len(events), "yanlis_alarm_siniflari": table.loc[alarm & ~y, "label_raw"].value_counts().to_dict(),
    }


def to_pairs(table: pd.DataFrame, score: np.ndarray) -> tuple[pd.DataFrame, np.ndarray]:
    """Oturum kararlarını çift birimine indirir (en yüksek skor): iki düzey aynı birimde karşılaştırılır."""
    merged = table.assign(score=score).groupby(["run", "split", "w", "src_ip", "dst_ip"], as_index=False).agg(
        y=("y", "max"), score=("score", "max"), label_raw=("label_raw", lambda s: "+".join(sorted(set(s)))))
    return merged, merged["score"].to_numpy()


def sweep(table: pd.DataFrame, score: np.ndarray, run_s: int,
          budgets=(0.0001, 0.00025, 0.0005, 0.001, 0.0025, 0.005, 0.01)) -> list[dict]:
    """`val` üzerinde FPR bütçesine göre eşik taraması."""
    rows = []
    for budget in budgets:
        r = evaluate(table, score, pick_threshold(table, score, budget), run_s)
        rows.append({"butce": budget, **{k: r[k] for k in ("esik", "precision", "recall", "f1", "fpr", "fp", "cihaz_gun_yanlis_alarm")}})
    return rows

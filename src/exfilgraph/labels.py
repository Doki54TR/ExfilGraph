"""Ham veri seti etiketlerini makalenin Seviye 1 amaçlarına eşler."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import jsonschema
import numpy as np
import yaml

CONFIGS = Path(__file__).resolve().parents[2] / "configs"


class UnknownLabelError(ValueError):
    """Eşleme dosyasında karşılığı olmayan etiket."""


@dataclass(frozen=True)
class Label:
    level1: tuple[str, ...]
    confidence: str
    target: int | None  # 1 sızıntı, 0 sızıntı değil, None ana görevden dışla


@lru_cache(maxsize=1)
def load_mapping() -> dict:
    mapping = yaml.safe_load((CONFIGS / "etiket_esleme.yaml").read_text(encoding="utf-8"))
    schema = json.loads((CONFIGS / "etiket_esleme.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(mapping, schema)
    return mapping


@lru_cache(maxsize=None)
def normalize(dataset: str, raw: str) -> Label:
    """İlk eşleşen kuralı uygular; bilinmeyen etikette hata verir."""
    for rule in load_mapping()["veri_setleri"][dataset]["kurallar"]:
        if re.search(rule["desen"], raw.strip()):
            return Label(tuple(rule["seviye1"]), rule["guven"], rule["hedef"])
    raise UnknownLabelError(f"{dataset}: eşlenmemiş etiket {raw!r}")


def _shared_queries(flows, by_session: dict[str, dict]):
    """Ortak DoH oturumlarında her sorguyu gönderildiği dilime sayar (istemci kaydındaki `sorgular`).

    Yanıt sorgudan en az birkaç ms sonra geldiği için sorgu, bitişi kendisinden önce olmayan ilk dilime aittir.
    """
    leak, benign = np.zeros(len(flows), int), np.zeros(len(flows), int)
    first = np.full(len(flows), np.nan)
    order = flows.reset_index(drop=True).sort_values("ts_start")
    for session, part in order.groupby("session"):
        for t, label in by_session[session].get("sorgular", ()):
            i = int(np.searchsorted(part["ts_end"].to_numpy(), t))
            if i == len(part):
                raise ValueError(f"{session}: {t:.3f} anındaki sorgu yakalamada yok")
            row = part.index[i]
            if normalize("sim", label).target == 1:
                leak[row] += 1
                first[row] = np.fmin(first[row], t)
            else:
                benign[row] += 1
    return flows.assign(sizinti_sorgu=leak, zararsiz_sorgu=benign, ilk_sizinti=first)


def label_sim_flows(flows, run_dir: str | Path, slack_s: float = 5.0):
    """Her akış dilimini istemci kaydındaki tek oturuma bağlar (5'li + açılış sırası + zaman).

    Oturumlar ile kayıtlar birebir değilse hata verir; tahmini etiket atanmaz. Ortak DoH oturumunda
    etiket dilim başınadır: dilimde en az bir tünel sorgusu varsa sızıntıdır.
    """
    records = [json.loads(line) for path in sorted(Path(run_dir).glob("etiket_*.jsonl"))
               for line in path.read_text(encoding="utf-8").splitlines()]
    by_session, count = {}, {}
    for rec in sorted(records, key=lambda r: r["t0"]):
        five = f"{rec['src_ip']}:{rec['src_port']}>{rec['dst_ip']}:{rec['dst_port']}/{rec['proto']}"
        by_session[f"{five}#{count.get(five, 0)}"] = rec
        count[five] = count.get(five, 0) + 1
    seen = set(flows["session"])
    if seen != set(by_session):
        raise ValueError(f"Oturum uyuşmazlığı: kayıtsız {sorted(seen - set(by_session))[:3]}, "
                         f"PCAP'te olmayan {sorted(set(by_session) - seen)[:3]}")
    for s in flows.groupby("session").agg(a=("ts_start", "min"), b=("ts_end", "max"), up=("bytes_up", "sum"),
                                          channel=("channel", "first")).itertuples():
        rec = by_session[s.Index]
        if s.a < rec["t0"] - slack_s or s.b > rec["t1"] + slack_s:
            raise ValueError(f"{s.Index}: zaman aralığı kayıtla uyuşmuyor")
        if s.up <= rec["uygulama_up"]:
            raise ValueError(f"{s.Index}: yakalama eksik ({s.up} <= {rec['uygulama_up']} bayt)")
        if s.channel != rec["kanal"]:
            raise ValueError(f"{s.Index}: kanal {s.channel}, kayıtta {rec['kanal']}")
    raw = [by_session[s]["etiket"] for s in flows["session"]]
    if any("sorgular" in rec for rec in records):
        flows = _shared_queries(flows, by_session)
        raw = ["exfil_doh" if n else label for n, label in zip(flows["sizinti_sorgu"], raw)]
    return flows.assign(label_raw=raw, target=[normalize("sim", r).target for r in raw])

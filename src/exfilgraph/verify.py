"""Bir simülasyon koşusunun otomatik bütünlük denetimi. Herhangi bir kural bozulursa hata verir."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

from .flows import BASE_WINDOW_S, read_flows
from .graph import build_graphs, to_heterodata
from .labels import label_sim_flows
from .mixing import dilution

INTERNAL = "10.10.0.0/24"
MAX_SILENCE_S = 60  # telemetri sürekli aktığı için daha uzun boşluk uyku/donma demektir


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def graph_summary(flows: pd.DataFrame, window_s: int) -> dict:
    graphs = build_graphs(flows, window_s)
    require(all(to_heterodata(g).validate() for g in graphs), "PyG dönüşümü geçersiz")
    y = [d["y"] for g in graphs for *_, d in g.edges(data=True)]
    require(None not in y, "etiketsiz kenar var")
    return {"graf": len(graphs), "kenar": len(y), "pozitif_kenar": sum(y),
            "pozitif_oran": round(sum(y) / len(y), 5)}


def verify_run(run_dir: str | Path, windows: tuple[int, ...] = (BASE_WINDOW_S, 3600)) -> tuple[pd.DataFrame, dict]:
    """(etiketli akış dilimleri, özet) döndürür."""
    run_dir = Path(run_dir)
    conf = json.loads((run_dir / "senaryo.json").read_text(encoding="utf-8"))
    captured, dropped = map(int, re.findall(r"=(\d+)", (run_dir / "yakalama.txt").read_text()))
    require(dropped == 0, f"çekirdek {dropped} paket düşürdü")

    pcap = next(p for p in (run_dir / "trafik.pcap", run_dir / "trafik.pcap.gz") if p.exists())
    flows = read_flows(pcap, INTERNAL, windows[0], frozenset(conf["cozumleyiciler"]))
    info = dict(flows.attrs)
    in_slices = int((flows.pkts_up + flows.pkts_down).sum())
    require(info["packets"] == captured, f"PCAP {info['packets']} paket, yakalayıcı {captured}")
    require(in_slices + info["skipped"] == captured, "akış dilimleri paket kaybetti")
    require(info["max_gap_s"] < MAX_SILENCE_S, f"{info['max_gap_s']:.0f} sn kesinti (bilgisayar uyumuş olabilir)")
    require(info["backwards"] == 0, f"{info['backwards']} zaman damgası geri gidiyor")
    require(flows.enc_version.isin(["TLS1.3", "QUICv1"]).all(), "şifreleme sürümü okunamayan oturum var")

    flows = label_sim_flows(flows, run_dir)
    expected = {a["etiket"] for d in conf["cihazlar"].values() for a in d["etkinlik"]}
    require(set(flows.label_raw) == expected, f"eksik etkinlik: {expected - set(flows.label_raw)}")
    for ip, act in ((d["ip"], a) for d in conf["cihazlar"].values() for a in d["etkinlik"]):
        if act["etiket"].startswith("exfil"):
            sent = flows[(flows.src_ip == ip) & (flows.label_raw == act["etiket"])]
            # Ortak bağlantı sızıntıdan önce açılmış olabilir; orada ilk tünel sorgusuna bakılır.
            begin = sent["ilk_sizinti" if act.get("ortak") else "ts_start"].min() - flows.ts_start.min()
            require(abs(begin - act["gecikme_s"]) < 30, f"{act['etiket']} planlanan anda başlamadı")

    by_label = flows.groupby("label_raw").agg(oturum=("session", "nunique"), dilim=("session", "size"),
                                              bytes_up=("bytes_up", "sum"), bytes_down=("bytes_down", "sum"))
    doh = dilution(flows[flows.channel == "doh"], windows[0])
    duration = float(flows.ts_end.max() - flows.ts_start.min())
    summary = {
        "paket": captured, "dusen": dropped, "kapsam_disi_paket": info["skipped"],
        "geri_giden_damga": info["backwards"],
        "sure_s": round(duration, 1), "en_uzun_sessizlik_s": round(info["max_gap_s"], 2),
        "cihaz": len(conf["cihazlar"]), "oturum": int(flows.session.nunique()), "akis_dilimi": len(flows),
        "port_yeniden_kullanimi": int((~flows.drop_duplicates("session").session.str.endswith("#0")).sum()),
        "etiketler": by_label.astype(int).to_dict("index"),
        "seyrelen_doh_kenari": doh["pair"]["karisik"], "doh_seyrelme": doh,
        "graflar": {f"{w}s": graph_summary(flows, w) for w in windows},
    }
    return flows, summary

"""v2 pilotunun ölçümleri: bütünlük, ortak DoH seyrelmesi, zor negatiflerin ve sızıntı aralıklarının dağılımı.

    python scripts/faz3_pilot.py [data/synthetic/pilot_v2b/pilot_v2b_01] [--v1 data/synthetic/pilot/pilot_01]

Tek koşu ve 3 sızıntı olayı: tasarımı sınar, model ya da öznitelik seçimi için kullanılamaz.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from exfilgraph.mixing import dilution  # noqa: E402

SINGLE = ("exfil_tls", "exfil_quic", "exfil_doh", "benign_kisisel_senkron", "benign_cihaz_bulutu", "benign_telemetri")


def send_times(folder: Path, flows: pd.DataFrame) -> dict[tuple, list[float]]:
    """(etiket, cihaz, hedef) -> gönderim anları. Ortak DoH'ta tünel sorguları istemci kaydından gelir."""
    times: dict[tuple, list[float]] = {}
    shared = [json.loads(line) for p in folder.glob("etiket_*.jsonl") for line in p.read_text(encoding="utf-8").splitlines()]
    shared = [r for r in shared if "sorgular" in r]
    for rec in shared:
        for t, label in rec["sorgular"]:
            times.setdefault((label, rec["src_ip"], rec["dst_ip"]), []).append(t)
    skip = "doh" if shared else None
    for f in flows[flows.channel != skip].itertuples():
        times.setdefault((f.label_raw, f.src_ip, f.dst_ip), []).extend(f.bursts)
    return {k: sorted(v) for k, v in times.items()}


def describe(folder: Path) -> dict:
    flows = pd.read_parquet(folder / "akislar.parquet")
    summary = json.loads((folder / "ozet.json").read_text(encoding="utf-8"))
    keys = ("paket", "dusen", "geri_giden_damga", "en_uzun_sessizlik_s", "sure_s", "oturum", "uyku_denetimi", "pcap_bayt",
            "pcap_gz_bayt", "laboratuvar_s", "denetim_s", "en_cok_bellek_artisi_mib", "graflar", "etiketler")
    streams = []
    for (label, src, dst), t in send_times(folder, flows).items():
        if label not in SINGLE or len(t) < 3:
            continue
        gaps = np.diff(t)
        part = flows[(flows.src_ip == src) & (flows.dst_ip == dst)]
        if label != "exfil_doh":
            part = part[part.label_raw == label]
        length = part.groupby("session").agg(a=("ts_start", "min"), b=("ts_end", "max"))
        streams.append({"etiket": label, "cihaz": src, "hedef": dst, "kanal": part.channel.iloc[0], "gonderim": len(t),
                        "oturum": len(length), "en_uzun_oturum_s": round(float((length.b - length.a).max())),
                        "aralik_medyan_s": round(float(np.median(gaps)), 1), "aralik_en_cok_s": round(float(gaps.max()), 1),
                        "degisim_katsayisi": round(float(gaps.std() / gaps.mean()), 2),
                        "giden_kb": None if label == "exfil_doh" else round(part.bytes_up.sum() / 1024, 1)})
    doh = flows[flows.channel == "doh"]
    length = doh.groupby(["src_ip", "session"]).agg(a=("ts_start", "min"), b=("ts_end", "max"), leak=("target", "max"))
    span = length.b - length.a
    users = flows.groupby("dst_ip").src_ip.nunique()
    return {"kosu": folder.name, **{k: summary.get(k) for k in keys},
            "doh_seyrelme": {f"{w}s": dilution(doh, w) for w in (300, 3600)},
            "doh_oturum_medyan_s": {"tunel_tasiyan": round(float(span[length.leak == 1].median()), 1),
                                    "yalniz_mesru": round(float(span[length.leak == 0].median()), 1)},
            "tek_cihazli_hedef": int((users == 1).sum()), "hedef": len(users),
            "akislar": sorted(streams, key=lambda s: (SINGLE.index(s["etiket"]), s["cihaz"]))}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("kosu", type=Path, nargs="?", default=ROOT / "data/synthetic/pilot_v2b/pilot_v2b_01")
    parser.add_argument("--v1", type=Path, default=ROOT / "data/synthetic/pilot/pilot_01")
    parser.add_argument("--cikti", type=Path, default=ROOT / "reports/faz3/pilot_v2b.json")
    args = parser.parse_args()
    report = {"v2": describe(args.kosu), "v1": describe(args.v1)}
    args.cikti.parent.mkdir(parents=True, exist_ok=True)
    args.cikti.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    for name, r in report.items():
        print(f"== {name}", {k: v for k, v in r.items() if k not in ("akislar", "etiketler", "graflar")})
        print({k: v["pozitif_kenar"] / v["kenar"] for k, v in r["graflar"].items()}, r["graflar"])
        print(pd.DataFrame(r["akislar"]).to_string(index=False))


if __name__ == "__main__":
    main()

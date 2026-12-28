"""Faz 1 doğrulaması: gerçek etiketler + simülasyon PCAP'i. Çıktı: reports/faz1_dogrulama.json

Kullanım: python scripts/faz1_dogrula.py [--sim koşu_dizini] [--ufu-csv açılmış_UFU_DoH.csv]
"""
import argparse
import json
import platform
import sys
from collections import Counter
from importlib.metadata import version
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from exfilgraph.graph import EDGE_FEATURES, build_graphs  # noqa: E402
from exfilgraph.labels import normalize  # noqa: E402
from exfilgraph.verify import verify_run  # noqa: E402


def label_report(dataset: str, raw: pd.Series) -> dict:
    counts = Counter()
    for value, n in raw.value_counts().items():
        label = normalize(dataset, value)
        counts[f"{'+'.join(label.level1)} / hedef={label.target}"] += int(n)
    return {"satir": len(raw), "benzersiz_etiket": raw.nunique(), "dagilim": dict(counts.most_common())}


def sim_report(run_dir: Path) -> dict:
    """Diskteki koşuyu baştan denetler ve üretim anındaki özetle karşılaştırır."""
    saved = json.loads((run_dir / "ozet.json").read_text(encoding="utf-8"))
    flows, fresh = verify_run(run_dir, tuple(int(w[:-1]) for w in saved["graflar"]))
    changed = [k for k in fresh if k in saved and fresh[k] != saved[k]]
    if changed:
        raise ValueError(f"{run_dir.name}: yeniden denetim özetle uyuşmuyor: {changed}")
    window_s = int(next(iter(saved["graflar"]))[:-1])
    edges = pd.DataFrame([{**d, "etiket": "+".join(sorted(set(labels)))}
                          for g in build_graphs(flows, window_s)
                          for (_, u), (_, v), d in g.edges(data=True)
                          for labels in [flows.label_raw[(flows.src_ip == u) & (flows.dst_ip == v)
                                                         & (flows.window == g.graph["window"])]]])
    return {**saved, "bos_oranlari": {k: round(float(edges[k].isna().mean()), 3)
                                      for k in EDGE_FEATURES if edges[k].isna().any()},
            "kenar_medyanlari": edges.groupby("etiket")[
                ["uplink_ratio", "rate_up", "periodicity", "session_dur_mean"]].median().round(3)
            .astype(object).where(lambda m: m.notna(), None).to_dict("index")}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ufu-csv", type=Path)
    parser.add_argument("--sim", type=Path, default=ROOT / "data/synthetic/pilot/pilot_01")
    args = parser.parse_args()
    ctu = pd.read_csv(ROOT / "data/raw/ctu13_s11/capture20110818-2.binetflow", usecols=["Label"])["Label"]
    report = {
        "ortam": {"python": platform.python_version(),
                  **{p: version(p) for p in ("torch", "torch-geometric", "pandas", "networkx", "dpkt")}},
        "ctu13_s11": label_report("ctu13", ctu),
        "simulasyon": sim_report(args.sim),
    }
    if args.ufu_csv:
        ufu = pd.read_csv(args.ufu_csv)
        report["ufu_doh_exf"] = {**label_report("ufu_doh_exf", ufu["label"]), "kopya_satir": int(ufu.duplicated().sum()),
                                 "ip_veya_zaman_damgasi_sutunu": [c for c in ufu if "ip" in c.split("_") or "timestamp" in c],
                                 "deger_araligi": [float(ufu.drop(columns="label").min().min()),
                                                   float(ufu.drop(columns="label").max().max())],
                                 "etiket_blok_degisimi": int((ufu.label != ufu.label.shift()).sum() - 1)}
    out = ROOT / "reports/faz1_dogrulama.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    print(out.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()

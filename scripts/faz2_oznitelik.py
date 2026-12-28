"""Öznitelik ve korelasyon analizi. Model eğitmez, eşik aramaz.

    python scripts/faz2_oznitelik.py configs/havuz.json [--duzey pair|channel|session]
    python scripts/faz2_oznitelik.py configs/pilot.json --onizleme

Yalnızca `train` koşuları okunur; val ve test dosyaları açılmaz. `--onizleme` pilot/deneme verisiyle
betiği sınar: çıktısı öznitelik seçimi için kullanılamaz ve ölçekleyici yazmaz.
"""
import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from exfilgraph.alt_edges import LEVELS, load_flows  # noqa: E402
from exfilgraph.analysis import Scaler, correlated_pairs, edge_table, feature_report  # noqa: E402
from exfilgraph.history import LOOKBACK  # noqa: E402
from exfilgraph.mixing import dilution  # noqa: E402


def select_runs(manifest: dict, data: Path, preview: bool) -> tuple[str, list[str], list[str]]:
    """(bölme, okunacak koşular, henüz üretilmemiş koşular)"""
    splits = {r["bolme"] for r in manifest["kosular"]}
    if preview and splits & {"train", "val", "test"}:
        raise SystemExit("--onizleme yalnızca pilot/deneme listeleri içindir")
    if preview and len(splits) != 1:
        raise SystemExit("Önizleme listesinde tek bölme olmalı")
    split = splits.pop() if preview else "train"
    names = [r["ad"] for r in manifest["kosular"] if r["bolme"] == split]
    ready = [n for n in names if (data / manifest["ad"] / n / "ozet.json").exists()]
    return split, ready, [n for n in names if n not in ready]


def analyse_run(name: str, folder: Path, window_s: int, level: str, split: str, lookback: int):
    flows = load_flows(folder / name)
    return edge_table(flows, window_s, level, name, split, lookback), dilution(flows, window_s)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("liste", type=Path)
    parser.add_argument("--duzey", choices=LEVELS, default="pair")
    parser.add_argument("--pencere", type=int, default=300)
    parser.add_argument("--gecmis", type=int, default=LOOKBACK, help="uzun geçmişin pencere sayısı")
    parser.add_argument("--paralel", type=int, default=3, help="aynı anda işlenen koşu")
    parser.add_argument("--onizleme", action="store_true")
    parser.add_argument("--cikti", type=Path, default=ROOT / "reports/faz2_on_hazirlik")
    args = parser.parse_args()

    manifest = json.loads(args.liste.read_text(encoding="utf-8"))
    data = ROOT / "data/synthetic"
    split, ready, missing = select_runs(manifest, data, args.onizleme)
    if not ready:
        raise SystemExit(f"Tamamlanmış '{split}' koşusu yok")

    work = partial(analyse_run, folder=data / manifest["ad"], window_s=args.pencere, level=args.duzey,
                   split=split, lookback=args.gecmis)
    with ProcessPoolExecutor(min(args.paralel, len(ready))) as pool:
        tables, mixes = zip(*pool.map(work, ready))
    table, mixing = pd.concat(tables, ignore_index=True), dict(zip(ready, mixes))
    features = feature_report(table, split)
    report = {
        "uyari": "ÖNİZLEME: öznitelik seçimi için kullanılamaz" if args.onizleme else None,
        "bolme": split, "kosular": ready, "eksik_kosular": missing,
        "duzey": args.duzey, "pencere_s": args.pencere, "gecmis_pencere": args.gecmis,
        "kenar": len(table), "pozitif": int((table.y == 1).sum()),
        "etiketler": table.label_raw.value_counts().to_dict(),
        "seyrelme": mixing,
        "sabit_oznitelikler": features.index[features["sabit"].astype(bool)].tolist(),
        "yuksek_korelasyon": correlated_pairs(table, split),
        "olcekleyici": None if args.onizleme else Scaler.fit(table, split).to_dict(),
    }
    args.cikti.mkdir(parents=True, exist_ok=True)
    stem = args.cikti / f"{manifest['ad']}_{args.duzey}_{args.pencere}s"
    stem.with_suffix(".json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1, allow_nan=False), encoding="utf-8")
    features.astype(float).round(4).to_csv(stem.with_suffix(".csv"), encoding="utf-8")
    print(f"{stem}.json / .csv: {report['kenar']} kenar, {report['pozitif']} pozitif, eksik koşu {len(missing)}")
    print("Seyrelme:", json.dumps(mixing, ensure_ascii=False))
    print(features.astype(float).sort_values("ayirma", ascending=False)[["eksik_sizinti", "eksik_diger", "auc"]]
          .head(12).round(3).to_string())


if __name__ == "__main__":
    main()

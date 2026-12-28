"""Faz 4 P7: donmuş A modelinin yeni 24 koşuda tek seferlik doğrulaması (docs/06_faz4_plani.md, bölüm 13).

    python scripts/faz4_p7.py            # reports/faz4/p7/; 24 koşu tamamlanmadan çalışmaz
    python scripts/faz4_p7.py --sinama   # aynı yol iki geliştirme koşusunda P6 skorlarını veriyor mu; dosya yazmaz

Eğitim ve eşik ayarı yoktur. Kilitli önbellek kullanılmaz, `v2_test_*` dosyaları açılmaz.
"""
import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from importlib.metadata import version
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
from exfilgraph.alt_edges import load_flows  # noqa: E402
from exfilgraph.analysis import edge_table  # noqa: E402
from exfilgraph.dataset import read_manifest  # noqa: E402
from exfilgraph.donmus import FrozenModel  # noqa: E402
from exfilgraph.faz4 import DEV_RUNS, HARD_NEGATIVES, run_bootstrap  # noqa: E402
from exfilgraph.metrics import KINDS, TARGET_FPR, TARGET_RECALL, evaluate, interval  # noqa: E402
from faz4_kilit import digest  # noqa: E402
from faz4_p5 import SPEC  # noqa: E402

POOL = ROOT / "configs/havuz_v2_p7_dogrulama.json"
FROZEN = ROOT / "reports/faz4"
OUT = FROZEN / "p7"
RESULT, SCORES, HASHES = "p7_sonuc.json", "p7_skorlar.parquet", "p7_ozetler.json"
IDS = ["run", "w", "src_ip", "dst_ip", "key"]
ROUNDED = 0.818


def check_frozen():
    """Model, eğitim girdileri ve özellik kodu P6'dan beri değişmemiş olmalı."""
    recorded = json.loads((FROZEN / "p6_ozetler.json").read_text(encoding="utf-8"))
    wrong = [n for part in recorded.values() for n, h in part.items() if digest(ROOT / n) != h]
    if wrong:
        raise SystemExit(f"P6'dan sonra değişmiş: {wrong}")


def finished(conf, base):
    """Koşu -> özet. Eksik, uykuya girmiş, paket düşürmüş ya da başka tohumlu koşu varsa durur."""
    missing = [r["ad"] for r in conf["kosular"] if not (base / r["ad"] / "ozet.json").exists()]
    if missing:
        raise SystemExit(f"Havuz eksik, sonuç üretilmez: {missing}")
    summaries = {r["ad"]: json.loads((base / r["ad"] / "ozet.json").read_text(encoding="utf-8")) for r in conf["kosular"]}
    bad = [r["ad"] for r in conf["kosular"] if (s := summaries[r["ad"]])["tohum"] != r["tohum"] or s["dusen"] or s["uyku_denetimi"]["uyku_kaydi"]
           or s["pcap_gz_sha256"] != digest(base / r["ad"] / "trafik.pcap.gz")]
    if bad:
        raise SystemExit(f"Bütünlük denetiminden geçmeyen koşu: {bad}")
    return summaries


def build(folder):
    """Kenar tablosu, önbelleğe yazmadan."""
    table = edge_table(load_flows(folder), SPEC[0], SPEC[1], folder.name, "dogrulama", SPEC[2])
    return table.assign(y=table["y"].astype(int))


def tables(folders, workers):
    with ProcessPoolExecutor(workers) as pool:
        return pd.concat(pool.map(build, folders), ignore_index=True).sort_values(IDS, ignore_index=True)


def targets(caught, events, fp, neg):
    def state(proven, met):
        return "kanıtlandı" if proven else "nokta tahmini hedefte, kanıtlanmadı" if met else "tutmadı"
    return {"olay_recall": state(interval(caught, events)[0] >= TARGET_RECALL, caught / events >= TARGET_RECALL),
            "fpr": state(interval(fp, neg)[1] <= TARGET_FPR, fp / neg <= TARGET_FPR)}


def lognormal_pairs(folders):
    """(koşu, cihaz, hedef) -> zor negatifin aralığı log-normal mi; yalnızca raporlama."""
    return {(f.name, d["ip"], a["hedefler"][0]): "sigma" in a for f in folders
            for d in json.loads((f / "senaryo.json").read_text(encoding="utf-8"))["cihazlar"].values()
            for a in d["etkinlik"] if a["etiket"] in HARD_NEGATIVES}


def report(table, score, threshold, run_s, lognormal):
    y, alarm = table["y"].to_numpy() == 1, score > threshold
    overall = evaluate(table, score, threshold, run_s)
    rows = pd.DataFrame({"kosu": table["run"], "poz": y, "neg": ~y, "tp": alarm & y, "fp": alarm & ~y}).groupby("kosu").sum().astype(int)
    first = {}
    for kind in KINDS:
        waits = [e["ilk_alarm_pencere"] for n, e in overall["olaylar"].items() if n.endswith(kind)]
        caught = [w for w in waits if w is not None]
        first[kind] = {"olay": len(waits), "yakalanan": len(caught), "ilk_pencerede": sum(w == 0 for w in caught),
                       "medyan": float(np.median(caught)) if caught else None, "en_gec": max(caught, default=None)}
    hard = table["label_raw"].isin(HARD_NEGATIVES).to_numpy()
    kind = np.array([lognormal.get(k, False) for k in zip(table.run, table.src_ip, table.dst_ip)])
    groups = (("log_normal", hard & kind), ("duzenli", hard & ~kind), ("diger_zararsiz", ~hard & ~y))
    return {"hedefler": targets(overall["olay_yakalanan"], overall["olay"], overall["fp"], overall["kenar"] - overall["pozitif"]),
            "genel": overall, "olay_recall_ga95": interval(overall["olay_yakalanan"], overall["olay"]), "onyukleme": run_bootstrap(rows),
            "ilk_alarm": first, "zor_negatif": {n: {"kenar": int(m.sum()), "yanlis_alarm": int((m & alarm).sum())} for n, m in groups},
            "yuvarlak_esikte_degisen_karar": int((alarm != (score > ROUNDED)).sum()), "kosular": rows.reset_index().to_dict("records")}


def self_test(workers):
    model, runs = FrozenModel.load(FROZEN), (DEV_RUNS[0], DEV_RUNS[-1])
    table = tables([ROOT / "data/synthetic/havuz_v2_2s" / r for r in runs], workers)
    saved = pd.read_parquet(FROZEN / "p6_skorlar.parquet").query("run in @runs").reset_index(drop=True)
    if not (saved[IDS].equals(table[IDS]) and np.array_equal(saved["skor"], model.score(table))):
        raise SystemExit("Önbelleksiz yol P6 skorlarını vermiyor.")
    r = report(table, model.score(table), model.threshold, 7200, {})
    print(f"sınama TAMAM: {len(table)} kenar, skorlar P6 ile birebir; rapor yolu çalışıyor ({r['genel']['olay']} olay)")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sinama", action="store_true")
    parser.add_argument("--isci", type=int, default=6)
    args = parser.parse_args()
    check_frozen()
    if args.sinama:
        self_test(args.isci)
        return
    if OUT.exists() and any((OUT / n).exists() for n in (RESULT, SCORES, HASHES)):
        raise SystemExit(f"{OUT}: P7 sonucu zaten var; değerlendirme tek seferliktir.")
    clock, conf = time.perf_counter(), read_manifest(POOL)
    base = ROOT / "data/synthetic" / conf["ad"]
    summaries, folders = finished(conf, base), [base / r["ad"] for r in conf["kosular"]]
    model, table = FrozenModel.load(FROZEN), tables(folders, args.isci)
    raw = model.raw(table)
    score = model.score(table)
    result = {"protokol": "docs/06_faz4_plani.md, bölüm 13", "model": "reports/faz4/p6_model.json, p6_agaclar.ubj", "esik": model.threshold,
              "veri": {"kosu": len(folders), "sure_s": conf["sure_s"], "paket": sum(s["paket"] for s in summaries.values()), "dusen": sum(s["dusen"] for s in summaries.values())},
              "surumler": {p: version(p) for p in ("numpy", "pandas", "scikit-learn", "xgboost")},
              **report(table, score, model.threshold, conf["sure_s"], lognormal_pairs(folders))}
    OUT.mkdir(parents=True, exist_ok=True)
    table[[*IDS, "y", "label_raw"]].assign(ham_skor=raw, skor=score, alarm=score > model.threshold).to_parquet(OUT / SCORES, index=False)
    (OUT / RESULT).write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    files = [POOL, OUT / SCORES, OUT / RESULT, *sorted(p for f in folders for p in f.iterdir())]
    (OUT / HASHES).write_text(json.dumps({p.relative_to(ROOT).as_posix(): digest(p) for p in files}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "genel"} | {"genel": {k: v for k, v in result["genel"].items() if k != "olaylar"}}, ensure_ascii=False, indent=1))
    print("kaçan olaylar:", [n for n, e in result["genel"]["olaylar"].items() if not e["yakalanan"]], f"[{time.perf_counter() - clock:.0f} sn]")


if __name__ == "__main__":
    main()

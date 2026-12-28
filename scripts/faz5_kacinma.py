"""Faz 5: donmuş modelin yapay dolgu ve titreşime yaklaşık duyarlılığı (reports/faz5_raporu.md).

    python scripts/faz5_kacinma.py            # reports/faz5/kacinma.json; varsa üzerine yazmaz
    python scripts/faz5_kacinma.py --deneme   # 2 koşu, 1 tohum; dosya yazmaz

Yalnızca P7'nin kayıtlı akış tabloları bozulur; PCAP okunmaz ve üretilmez, model ve eşik değişmez.
Paket düzeyi tabloda olmadığından bozma yaklaşıktır: sonuç duyarlılık ölçüsüdür, kanıt değildir.
"""
import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # süreçler iş parçacığı için çekişmesin
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
from exfilgraph.alt_edges import load_flows  # noqa: E402
from exfilgraph.analysis import edge_table  # noqa: E402
from exfilgraph.donmus import FrozenModel  # noqa: E402
from exfilgraph.flows import BASE_WINDOW_S  # noqa: E402
from exfilgraph.graph import DST_FEATURES, HOST_FEATURES  # noqa: E402
from exfilgraph.metrics import KINDS, evaluate  # noqa: E402
from faz4_p5 import SPEC  # noqa: E402
from faz4_p7 import FROZEN, IDS, check_frozen  # noqa: E402

BASE = ROOT / "data/synthetic/havuz_v2_p7"
SAVED = FROZEN / "p7/p7_skorlar.parquet"
OUT = ROOT / "reports/faz5/kacinma.json"
MTU, SMALL = 1500, 52  # en büyük IP paketi; veri taşımayan ACK
SEEDS = (0, 1, 2)
MAX_LOSS = 0.05
# ad -> (giden dolgu, gelen dolgu, titreşim sn); None: titreşim adımı hiç uygulanmaz
ARMS = {"bozmasiz": (0, 0, None), "kontrol_yeniden_kurma": (0, 0, 0),
        **{f"dolgu_giden_{p}": (p, 0, None) for p in (100, 300, 600)},
        **{f"dolgu_gelen_{p}": (0, p, None) for p in (100, 300, 600)},
        **{f"dolgu_iki_yon_{p}": (p, p, None) for p in (100, 300, 600)},
        **{f"titresim_{j}": (0, 0, j) for j in (30, 120, 300)},
        "birlikte_300_120": (300, 300, 120)}


def leak_share(row) -> float:
    """Dilimdeki paketlerin sızıntıya ait payı; DoH tüneli meşru sorgularla aynı bağlantıdadır."""
    if row["target"] != 1:
        return 0.0
    total = row["sizinti_sorgu"] + row["zararsiz_sorgu"]
    return row["sizinti_sorgu"] / total if row["channel"] == "doh" and total else 1.0


def pad_side(row, side: str, limit: int, rng) -> dict:
    """Sızıntının veri paketlerine U(0, limit) bayt ekler; paket MTU'yu aşamaz.

    Dilimin boyutları iki noktalı varsayılır: 52 baytlık ACK'ler ve ortalama ile sapmayı aynen veren tek bir veri paketi boyu.
    """
    n, mean, std = int(row[f"pkts_{side}"]), row[f"size_{side}_mean"], row[f"size_{side}_std"]
    if not limit or not n:
        return {}
    data, share = (mean + std ** 2 / (mean - SMALL), (mean - SMALL) ** 2 / ((mean - SMALL) ** 2 + std ** 2)) if mean > SMALL else (mean, 1.0)
    count = round(n * share * leak_share(row))
    extra = np.minimum(rng.uniform(0, limit, count), max(0.0, MTU - data)).round()
    total = mean * n + extra.sum()
    second = (std ** 2 + mean ** 2) * n + (2 * data * extra + extra ** 2).sum()
    return {f"bytes_{side}": int(row[f"bytes_{side}"] + extra.sum()), f"size_{side}_mean": total / n,
            f"size_{side}_std": float(np.sqrt(max(0.0, second / n - (total / n) ** 2)))}


def pad(flows: pd.DataFrame, up: int, down: int, rng) -> pd.DataFrame:
    rows = flows.to_dict("records")
    for row in rows:
        if row["target"] == 1:
            row |= pad_side(row, "up", up, rng) | pad_side(row, "down", down, rng)
    return pd.DataFrame(rows, columns=flows.columns)


def rebuild(parts: list[tuple], window: int, clean_label: str) -> dict:
    """Gönderimlerden tek dilim. Her gönderim, geldiği dilimin hacminden eşit pay taşır; gönderim içi aralık 0 sayılır."""
    parts = sorted(parts, key=lambda p: p[0])
    times = np.array([p[0] for p in parts])
    row = dict(parts[0][1])
    leak = any(p[2] for p in parts)
    for side in ("up", "down"):
        n = np.array([p[1][f"pkts_{side}"] / len(p[1]["bursts"]) for p in parts])
        mean, std = (np.nan_to_num(np.array([p[1][f"size_{side}_{s}"] for p in parts], float)) for s in ("mean", "std"))
        total = n.sum()
        m = (n * mean).sum() / total if total else np.nan
        row |= {f"pkts_{side}": max(1, round(total)) if total else 0, f"bytes_{side}": round((n * mean).sum()), f"size_{side}_mean": m,
                f"size_{side}_std": float(np.sqrt(max(0.0, (n * (std ** 2 + mean ** 2)).sum() / total - m ** 2))) if total else np.nan}
    gaps, count = np.diff(times), max(row["pkts_up"] + row["pkts_down"] - 1, len(times) - 1)
    mean = gaps.sum() / count if count else np.nan
    leaked = [p[1]["label_raw"] for p in parts if p[2]]
    return row | {"window": window, "ts_start": times[0], "ts_end": times[-1], "bursts": times.tolist(), "iat_mean": mean,
                  "iat_std": float(np.sqrt(max(0.0, (gaps ** 2).sum() / count - mean ** 2))) if count else np.nan,
                  "target": int(leak), "label_raw": leaked[0] if leak else clean_label}


def jitter(flows: pd.DataFrame, limit: float, rng) -> pd.DataFrame:
    """Her sızıntı gönderimini U(0, limit) sn geciktirir ve sızıntılı oturumların dilimlerini yeniden kurar.

    `limit=0`: yalnızca yeniden kurma; yaklaşıklığın kendi hatasını ölçer. Yakalama sonunu aşan gönderim sona çekilir.
    """
    mine = flows["session"].isin(flows.loc[flows["target"] == 1, "session"]) & (flows["bursts"].map(len) > 0)
    end, rows = flows["ts_end"].max(), []
    for _, session in flows[mine].groupby("session", sort=False):
        clean = session.loc[session["target"] == 0, "label_raw"]
        label = clean.mode().iloc[0] if len(clean) else "benign_web"
        slices: dict[int, list] = {}
        for row in session.to_dict("records"):
            times = np.array(row["bursts"], float)
            share, leak = leak_share(row), np.zeros(len(times), bool)
            if share:
                leak[rng.choice(len(times), max(1, round(share * len(times))), replace=False)] = True
            moved = np.minimum(times + leak * rng.uniform(0, 1, len(times)) * limit, np.maximum(times, end))
            for t, flag in zip(moved, leak):
                slices.setdefault(int(t // BASE_WINDOW_S), []).append((float(t), row, bool(flag)))
        rows += [rebuild(parts, w, label) for w, parts in slices.items()]
    return pd.concat([flows[~mine], pd.DataFrame(rows, columns=flows.columns)]).sort_values("ts_start", ignore_index=True)


def node_features(table: pd.DataFrame) -> pd.DataFrame:
    """Cihaz ve hedef özelliklerini oturum satırlarından yeniden hesaplar; `graph.build_graphs` ile aynı tanımlar."""
    pair = table.groupby(["w", "src_ip", "dst_ip"], as_index=False)[["bytes_up", "bytes_down", "n_sessions"]].sum()
    pair["new"] = (pair["w"] == pair.groupby(["src_ip", "dst_ip"])["w"].transform("min")).astype(int)

    def ratio(f):
        return f["up"] / (f["up"] + f["down"]).where(f["up"] + f["down"] > 0)

    sums = {"n": ("w", "size"), "up": ("bytes_up", "sum"), "down": ("bytes_down", "sum")}
    host = pair.groupby(["src_ip", "w"], as_index=False).agg(**sums, new_dst=("new", "sum"), host_sessions=("n_sessions", "sum"))
    share = pair["bytes_up"] / pair.groupby(["src_ip", "w"])["bytes_up"].transform("sum").replace(0, np.nan)
    bits = (share * np.log2(share.where(share > 0))).fillna(0)
    entropy = bits.groupby([pair["src_ip"], pair["w"]]).sum().abs().rename("dst_entropy").reset_index()
    past = [np.median(g["up"].to_numpy()[:i]) if i else np.nan for _, g in host.groupby("src_ip", sort=False) for i in range(len(g))]
    host = host.assign(out_degree=host["n"], host_bytes_up=host["up"], host_uplink_ratio=ratio(host),
                       up_vs_history=np.log2((host["up"] + 1) / (np.array(past) + 1))).merge(entropy, on=["src_ip", "w"])
    dst = pair.groupby(["dst_ip", "w"], as_index=False).agg(**sums, top=("bytes_up", "max"))
    dst = dst.assign(in_degree=dst["n"], dst_bytes_up=dst["up"], dst_uplink_ratio=ratio(dst), top_host_share=dst["top"] / dst["up"].replace(0, np.nan),
                     dst_age=dst["w"] - dst.groupby("dst_ip")["w"].transform("min"))
    return (table.drop(columns=[*HOST_FEATURES, *DST_FEATURES]).merge(host[["src_ip", "w", *HOST_FEATURES]], on=["src_ip", "w"], validate="many_to_one")
            .merge(dst[["dst_ip", "w", *DST_FEATURES]], on=["dst_ip", "w"], validate="many_to_one"))


def features(flows: pd.DataFrame, run: str) -> pd.DataFrame:
    return edge_table(flows, SPEC[0], SPEC[1], run, "kacinma", SPEC[2])


def replace_sessions(base: pd.DataFrame, flows: pd.DataFrame, sessions, run: str) -> pd.DataFrame:
    """Oturum kenarının özellikleri yalnızca kendi akışlarına bağlıdır: değişen oturumlar asıl kodla, düğümler `node_features` ile yenilenir.

    Tek istisna `hist_presence` (koşunun ilk penceresine bağlı); donmuş model onu kullanmaz.
    """
    changed = features(flows[flows["session"].isin(sessions)], run)
    return node_features(pd.concat([base[~base["key"].isin(sessions)], changed], ignore_index=True))


def build(task) -> pd.DataFrame:
    """Bir koşunun bütün kolları ve tohumları. Asıl özellik kodu koşu başına bir kez tam çalışır."""
    run, seeds = task
    flows = load_flows(BASE / run)
    base, sessions = features(flows, run), flows.loc[flows["target"] == 1, "session"].unique()
    again = node_features(base)[[*IDS, *HOST_FEATURES, *DST_FEATURES]].sort_values(IDS, ignore_index=True)
    pd.testing.assert_frame_equal(again, base[list(again)].sort_values(IDS, ignore_index=True), check_dtype=False, rtol=1e-9)
    tables = [base.assign(kol="bozmasiz", tohum=seeds[0])]
    for number, (name, (up, down, delay)) in enumerate(ARMS.items()):
        for seed in () if name == "bozmasiz" else seeds:
            rng = np.random.default_rng([seed, number, int(run[-2:])])
            bent = pad(flows, up, down, rng) if up or down else flows
            bent = bent if delay is None else jitter(bent, delay, rng)
            tables.append(replace_sessions(base, bent, sessions, run).assign(kol=name, tohum=seed))
    result = pd.concat(tables, ignore_index=True)
    return result.assign(y=result["y"].astype(int))


def summary(results: list[dict], base: float) -> dict:
    """Tohum ortalamaları; kayıp, olay recall'unun bozmasız duruma göre bağıl düşüşüdür."""
    events = [r["olay_yakalanan"] for r in results]
    loss = 1 - np.mean(events) / base
    return {"olay": results[0]["olay"], "olay_yakalanan": events, "olay_kaybi": float(loss), "kayip_5_altinda": bool(loss < MAX_LOSS),
            **{k: float(np.mean([r[k] for r in results])) for k in ("recall", "ap", "fpr")}, "yanlis_alarm": [r["fp"] for r in results],
            "tur_olay": {k: [sum(e["yakalanan"] > 0 for n, e in r["olaylar"].items() if n.endswith(k)) for r in results] for k in KINDS},
            "kenar": [r["pozitif"] for r in results]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--deneme", action="store_true")
    parser.add_argument("--isci", type=int, default=6)
    args = parser.parse_args()
    check_frozen()
    if OUT.exists() and not args.deneme:
        raise SystemExit(f"{OUT} zaten var; üzerine yazılmaz.")
    clock, model = time.perf_counter(), FrozenModel.load(FROZEN)
    runs = [f"p7_{i:02d}" for i in range(1, 3 if args.deneme else 25)]
    seeds = SEEDS[:1] if args.deneme else SEEDS
    with ProcessPoolExecutor(args.isci) as pool:
        everything = pd.concat(pool.map(build, [(r, seeds) for r in runs]), ignore_index=True)
    results: dict[str, list] = {}
    for (name, _), table in everything.groupby(["kol", "tohum"], sort=False):
        table = table.sort_values(IDS, ignore_index=True)
        score = model.score(table)
        if name == "bozmasiz":
            saved = pd.read_parquet(SAVED).query("run in @runs").reset_index(drop=True)
            if not (saved[IDS].equals(table[IDS]) and np.array_equal(saved["skor"], score)):
                raise SystemExit("Bozmasız tablo P7 skorlarını vermiyor.")
        results.setdefault(name, []).append(evaluate(table, score, model.threshold, 3600))
    base = results["bozmasiz"][0]["olay_yakalanan"]
    report = {"uyari": "Kayıtlı akış tablolarında yaklaşık duyarlılık testi; kesin kanıt değildir. P7 görülmüş veridir.",
              "protokol": "reports/faz5_raporu.md, bölüm 1", "esik": model.threshold, "kosu": len(runs), "tohumlar": list(seeds),
              "kollar": {n: {"dolgu_giden": ARMS[n][0], "dolgu_gelen": ARMS[n][1], "titresim_sn": ARMS[n][2], **summary(r, base)} for n, r in results.items()}}
    if not args.deneme:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    for n, r in report["kollar"].items():
        print(f"{n:24} olay {r['olay_yakalanan']} kayıp {r['olay_kaybi']:+.3f} recall {r['recall']:.3f} AP {r['ap']:.3f} YA {r['yanlis_alarm']} {r['tur_olay']}")
    print(f"[{time.perf_counter() - clock:.0f} sn]")


if __name__ == "__main__":
    main()

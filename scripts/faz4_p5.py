"""Faz 4 P5: donmuş modelin alarmları için fidelity ölçümü ve Türkçe SOC özetleri (docs/06_faz4_plani.md, bölüm 12).

    python scripts/faz4_p5.py            # reports/faz4/p5_*
    python scripts/faz4_p5.py --deneme   # 10 çekiliş; dosya yazmaz

Model eğitilmez; `reports/faz4/p6_*` dosyaları özetleriyle denetlenip yüklenir. `v2_test_*` dosyaları açılmaz.
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
from exfilgraph.donmus import FrozenModel, evidence  # noqa: E402
from exfilgraph.explain import tree_contributions  # noqa: E402
from exfilgraph.faz4 import DEV_RUNS, OUT, load_dev  # noqa: E402
from exfilgraph.metrics import KINDS  # noqa: E402
from exfilgraph.soc import CHANNEL_NAMES, channel, summary, typical  # noqa: E402
from faz4_kilit import digest  # noqa: E402

SPEC = (300, "session", 12)
DRAWS, TOP, SIZES = 100, 5, (1, 3, 5, 10)
REPORT, ALARMS, NOTES = "p5_fidelity.json", "p5_fidelity_alarmlar.parquet", "p5_soc_ozetleri.csv"


def check_hashes(root=ROOT):
    recorded = json.loads((root / "reports/faz4/p6_ozetler.json").read_text(encoding="utf-8"))
    wrong = [n for part in ("model", "girdi") for n, h in recorded[part].items() if digest(root / n) != h]
    if wrong:
        raise SystemExit(f"Donmuş model ya da girdisi değişmiş: {wrong}")


def units_of(names: list[str]) -> dict[str, list[int]]:
    """Özellik ve maskesi tek birimdir: biri silinirken öteki bilgiyi taşımasın."""
    units = {}
    for i, n in enumerate(names):
        units.setdefault(n.removesuffix("__dolu"), []).append(i)
    return units


def explain(model, x, parts, units):
    """Alarm başına birim katkıları: skora giren satırların SHAP değerleri, skordaki ağırlıklarıyla toplanır."""
    rows = np.unique(np.concatenate([r for r, _ in parts.values()]))
    shap = tree_contributions(model.trees, x[rows], model.encoder.names()).to_numpy(float)
    place = {r: i for i, r in enumerate(rows)}
    total = np.array([w @ shap[[place[r] for r in rs]] for rs, w in parts.values()])
    return pd.DataFrame({u: total[:, cols].sum(1) for u, cols in units.items()}, index=list(parts)), total[:, -1]


def fidelity(model, x, parts, push, units, draws, seed=0):
    """Alarm başına skor düşüşleri. Rastgele değerler `draws` çekilişin ortalamasıdır."""
    rng, names = np.random.default_rng(seed), list(units)
    columns = np.zeros((len(names), x.shape[1]), bool)
    for i, cols in enumerate(units.values()):
        columns[i, cols] = True
    median = np.median(x, axis=0)
    overall = np.argsort(-push.to_numpy().mean(0), kind="stable")[:TOP]

    def picks(allowed, k):
        return np.array([columns[rng.choice(allowed, k, replace=False)].any(0) for _ in range(draws)])
    rows = []
    for i, part in parts.items():
        order = np.argsort(-push.loc[i].to_numpy(), kind="stable")
        everything, background = np.arange(len(names)), x[rng.integers(0, len(x), draws)]
        single = [columns[order[:k]].any(0) for k in SIZES] + [~columns[order[:TOP]].any(0), columns[overall].any(0), np.zeros(x.shape[1], bool)]
        randoms = [picks(everything, k) for k in SIZES] + [picks(order[TOP:], TOP)]
        top = np.repeat(columns[order[:TOP]].any(0)[None], draws, 0)
        masks = np.concatenate([np.array(single), *randoms, top, randoms[SIZES.index(TOP)]])
        plain = len(single) + draws * len(randoms)
        fill = np.concatenate([np.repeat(median[None], plain, 0), background, background])
        used, weight = part
        variants = np.where(masks[:, None], fill[:, None], x[used][None])  # (varyant, pencere, sütun)
        score = model.margin(variants.reshape(-1, x.shape[1])).reshape(len(masks), -1) @ weight
        base = score[len(single) - 1]
        drop, many = base - score, (base - score[len(single):]).reshape(-1, draws)
        alarm = score > model.threshold
        lost = (~alarm[len(single):]).reshape(-1, draws)
        t = SIZES.index(TOP)
        rows.append({"satir": i, "skor": base, **{f"ilk{k}": drop[j] for j, k in enumerate(SIZES)}, **{f"rastgele{k}": many[j].mean() for j, k in enumerate(SIZES)},
                     "yalniz_ilk5_skor": score[len(SIZES)], "genel_ilk5": drop[len(SIZES) + 1], "rastgele_kalanlardan": many[len(SIZES)].mean(),
                     "degistirme_ilk5": many[-2].mean(), "degistirme_rastgele5": many[-1].mean(),
                     "sondu_ilk5": float(not alarm[t]), "sondu_rastgele5": lost[t].mean(), "sondu_genel_ilk5": float(not alarm[len(SIZES) + 1]),
                     "yalniz_ilk5_alarm": float(alarm[len(SIZES)]), "ustun_cekilis": float((drop[t] > many[t]).mean())})
    return pd.DataFrame(rows), [names[j] for j in overall]


def bootstrap_low_high(values: pd.Series, runs: pd.Series, draws=5000, seed=0):
    """Koşular yeniden örneklenir; ağırlık, koşudaki alarm sayısıdır."""
    g = values.groupby(runs.to_numpy()).agg(["sum", "count"]).to_numpy(float)
    total = g[np.random.default_rng(seed).integers(0, len(g), (draws, len(g)))].sum(1)
    return [float(q) for q in np.quantile(total[:, 0] / total[:, 1], (0.025, 0.975))]


def judge(frame: pd.DataFrame) -> dict:
    """Plan, bölüm 12. frame: ilk5, rastgele5, run ve label_raw sütunları."""
    gap = frame["ilk5"] - frame["rastgele5"]
    band = bootstrap_low_high(gap, frame["run"])
    kinds = {k: float(gap[frame["label_raw"].str.contains(k, regex=False)].mean()) for k in KINDS}  # alarm yoksa NaN: ölçüt sağlanmaz
    return {"fark_ortalama": float(gap.mean()), "fark_ga95": band, "fark_turler": kinds, "pozitif_farkli_alarm": float((gap > 0).mean()),
            "olcut_saglandi": bool(band[0] > 0 and all(v > 0 for v in kinds.values()))}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--deneme", action="store_true")
    args = parser.parse_args()
    if not args.deneme and any((OUT / n).exists() for n in (REPORT, ALARMS, NOTES)):
        raise SystemExit(f"{OUT}: P5 sonucu zaten var; üzerine yazılmaz.")
    clock, draws = time.perf_counter(), 10 if args.deneme else DRAWS
    check_hashes()
    model, table = FrozenModel.load(OUT), load_dev([SPEC])[SPEC]
    raw, score = model.raw(table), model.score(table)
    if not np.array_equal(score, pd.read_parquet(OUT / "p6_skorlar.parquet")["skor"]):
        raise SystemExit("Donmuş model P6 skorlarını vermiyor.")
    alarms, x = np.flatnonzero(score > model.threshold), model.encoder.transform(table)
    parts, units = evidence(table, raw, alarms, model.alpha, model.lookback), units_of(model.encoder.names())
    rebuilt = np.array([raw[r] @ w for r, w in parts.values()])
    push, base = explain(model, x, parts, units)
    errors = {"kanit_toplami": float(np.abs(rebuilt - score[alarms]).max()), "shap_toplami": float(np.abs(push.sum(1).to_numpy() + base - score[alarms]).max())}
    if errors["kanit_toplami"] > 1e-9 or errors["shap_toplami"] > 1e-3:
        raise SystemExit(f"Açıklama skoru tam dağıtmıyor: {errors}")
    result, overall = fidelity(model, x, parts, push, units, draws)
    ids = table.loc[alarms, ["run", "w", "src_ip", "dst_ip", "key", "y", "label_raw"]].reset_index(drop=True)
    frame = pd.concat([ids, result.drop(columns="satir")], axis=1)
    if np.abs(frame["skor"] - score[alarms]).max() > 1e-9:
        raise SystemExit("Silme hesabındaki temel skor karar skoruyla uyuşmuyor.")
    verdict, measures = judge(frame), [c for c in result if c != "satir"]
    groups = {"hepsi": frame, **{k: frame[frame.label_raw.str.contains(k, regex=False)] for k in KINDS}, "zararsiz": frame[frame.y == 0]}
    report = {"protokol": "docs/06_faz4_plani.md, bölüm 12", "kosular": list(DEV_RUNS), "alarm": len(frame), "cekilis": draws, "birim": len(units),
              "uyari": "Alarmlar modelin eğitimde gördüğü koşulardandır; sayıları başarı ölçüsü değildir.", "denetim": errors, "karar": verdict,
              "ortalamalar": {n: {"alarm": len(g)} | {c: float(g[c].mean()) for c in measures} for n, g in groups.items() if len(g)},
              "genel_ilk5": overall, "katki_ortalama": push.mean().sort_values(ascending=False).to_dict()}
    usual, window = typical(table), SPEC[0]
    notes = []
    for i, (rows, weight) in parts.items():
        best = push.loc[i].sort_values(ascending=False, kind="stable").head(TOP)
        best, row = best[best > 0], table.loc[i]
        notes.append({"kosu": row["run"], "baslangic_utc": pd.Timestamp(int(row["w"]) * window, unit="s").strftime("%Y-%m-%d %H:%M"), "cihaz": row["src_ip"],
                      "hedef": row["dst_ip"], "oturum": row["key"], "kanal": CHANNEL_NAMES[channel(row)], "skor": round(score[i], 3), "esik": round(model.threshold, 3),
                      "etkenler": ";".join(best.index), "ozet": summary(row, best, usual, score[i], model.threshold, window, len(rows) - 1, float(weight[1:].sum()))})
    notes = pd.DataFrame(notes)
    print(json.dumps({k: v for k, v in report.items() if k != "kosular"}, ensure_ascii=False, indent=1))
    for kind in ("TLS", "QUIC", "DoH"):
        print(kind, notes[notes.kanal == kind].ozet.iloc[0], "\n")
    print(f"[{time.perf_counter() - clock:.0f} sn]")
    if args.deneme:
        return
    frame.to_parquet(OUT / ALARMS, index=False)
    notes.to_csv(OUT / NOTES, index=False, encoding="utf-8-sig")
    (OUT / REPORT).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()

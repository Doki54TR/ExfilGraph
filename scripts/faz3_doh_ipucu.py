"""Ortak DoH oturumunun yaşı tüneli ele veriyor mu? (reports/faz3_hazirlik_raporu.md)

    python scripts/faz3_doh_ipucu.py              # benzetim: eski ve yeni boşta kapanma sınırı
    python scripts/faz3_doh_ipucu.py --pilot KOŞU...   # yakalanmış koşuların ölçümü

Benzetim, senaryonun sorgu zamanlarını paket üretmeden kurar. AUC 0,5: özellik sızıntıyı ele vermez.
"""
import argparse
import random
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import rankdata

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "sim")]
from istemci import gap, pick  # noqa: E402
from senaryo_v2 import scenario_v2  # noqa: E402

POOL_SEEDS = (*range(1101, 1106), *range(1201, 1205), *range(1301, 1325))  # sızıntılı 33 koşu


def auc(p, n):
    r = rankdata(np.r_[p, n])
    return (r[:len(p)].sum() - len(p) * (len(p) + 1) / 2) / len(p) / len(n)


def query_times(act, duration, seed):
    rng = random.Random(seed)
    t, end, out = pick(rng, act["gecikme_s"]), min(duration, act.get("bitis_s", duration)), []
    while t < end:
        for _ in range(int(pick(rng, act["istek_sayisi"]))):
            out.append(t)
            wait = gap(rng, act)
            if t + wait >= end:
                return out
            t += wait
        t += pick(rng, act.get("oturum_arasi_s", 1))
    return out


def simulate(seed, duration, idle=None):
    """(tünel dilimleri, meşru dilimler, tünelli oturum süreleri, meşru oturum süreleri); dilim = (süre, yaş)"""
    slices, lengths = {True: [], False: []}, {True: [], False: []}
    for name, device in scenario_v2(seed, duration, 15)["cihazlar"].items():
        rng = random.Random(f"{seed}{name}")
        asked = sorted((t, a["etiket"] == "exfil_doh") for i, a in enumerate(device["etkinlik"]) if a.get("ortak")
                       for t in query_times(a, duration, f"{seed}-{name}-{i}"))
        limit = rng.uniform(*idle) if idle else device["ortak_doh"]["bosta_kapat_s"]
        sessions, expires = [], 0
        for t, leak in asked:
            if not sessions or t - sessions[-1][-1][0] >= limit or sessions[-1][-1][0] >= expires:
                sessions.append([])
                expires = t + rng.uniform(600, 2400)
            sessions[-1].append((t, leak))
        for s in sessions:
            lengths[any(x for _, x in s)].append(s[-1][0] - s[0][0])
            windows = {}
            for t, leak in s:
                windows.setdefault(int(t // 300), []).append((t, leak))
            for w in windows.values():
                slices[any(x for _, x in w)].append((w[-1][0] - w[0][0], w[-1][0] - s[0][0]))
    return slices[True], slices[False], lengths[True], lengths[False]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pilot", type=Path, nargs="+")
    args = parser.parse_args()
    for folder in args.pilot or ():
        d = pd.read_parquet(folder / "akislar.parquet").query("channel == 'doh'")
        age, span = d.ts_end - d.groupby("session").ts_start.transform("min"), d.ts_end - d.ts_start
        leak = d.target == 1
        n = d[leak].groupby("session").ngroups
        print(f"{folder.name}: oturum yaşı AUC {auc(age[leak], age[~leak]):.3f}, dilim süresi AUC {auc(span[leak], span[~leak]):.3f}; "
              f"pozitif dilim {leak.sum()} ({n} oturum), diğer {(~leak).sum()}; yaş medyanı {age[leak].median():.0f} / {age[~leak].median():.0f} sn")
    if args.pilot:
        return
    for name, idle in (("eski 60-180 sn", (60, 180)), ("senaryodaki sınır", None)):
        pos, neg, long_leak, long_ok = (sum(x, []) for x in zip(*(simulate(s, 21600, idle) for s in POOL_SEEDS)))
        pos, neg = np.array(pos), np.array(neg)
        print(f"{name}, 6 saatlik 33 koşu: oturum medyanı {np.median(long_leak):.0f} / {np.median(long_ok):.0f} sn, "
              f"yaş AUC {auc(pos[:, 1], neg[:, 1]):.3f}, dilim süresi AUC {auc(pos[:, 0], neg[:, 0]):.3f}")
        hour = [auc(np.array(p)[:, 1], np.array(n)[:, 1]) for p, n, *_ in (simulate(s, 3600, idle) for s in range(5000, 5300)) if p]
        print(f"   tek 1 saatlik koşuda yaş AUC: medyan {np.median(hour):.2f}, %95 aralık {np.quantile(hour, .025):.2f}-{np.quantile(hour, .975):.2f}")


if __name__ == "__main__":
    main()

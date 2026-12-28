"""Tohumdan senaryo üretir: aynı tohum aynı senaryoyu, farklı tohum farklı rolleri verir.

Cihaz IP'leri, hedef IP'leri, roller, sızdıran cihazlar, saldırı pencereleri ve hızlar rastgeledir.
Kullanım: python sim/senaryo_uret.py --tohum 1 --sure 3600 --yavaslik 15 > senaryo.json
"""
import argparse
import json
import random

HOSTS = 12
LEAK_KINDS = ("sizinti_tls", "sizinti_doh", "sizinti_quic")
SITES_PER_HOST = 4
FOREVER = 10**6


def _window(rng, duration_s):
    """Koşu içinde rastgele başlangıç ve bitiş. Sızıntı ve meşru tekil hedef aynı dağılımı kullanır."""
    start = rng.uniform(0.10, 0.55) * duration_s
    return {"gecikme_s": round(start, 1), "bitis_s": round(start + rng.uniform(0.20, 0.40) * duration_s, 1)}


def scenario(seed: int, duration_s: int, slow: float, leak: bool = True) -> dict:
    """slow: yavaş etkinliklerin aralık çarpanı. Zaman damgaları asla ölçeklenmez."""
    rng = random.Random(f"exfilgraph-{seed}")
    names = [f"h{i}" for i in range(1, HOSTS + 1)]
    host_ips = dict(zip(names, (f"10.10.0.{n}" for n in rng.sample(range(10, 251), HOSTS))))
    # Roller IP sırasından anlaşılmasın diye tüm hedefler aynı havuzdan çekilir.
    pool = iter([f"203.0.113.{n}" for n in rng.sample(range(10, 251), 17)])
    web, backup, telemetry, resolver, video = ([next(pool) for _ in range(n)] for n in (8, 2, 1, 2, 2))
    unique = list(pool)  # tekil hedefler: 2 adet

    video_hosts = set(rng.sample(names, rng.randint(4, 8)))
    backup_hosts = set(rng.sample(names, rng.randint(3, 5)))
    leakers = dict(zip(rng.sample(names, len(LEAK_KINDS)), LEAK_KINDS)) if leak else {}
    sync_hosts = rng.sample(names, 2)

    def span(lo, hi):
        """[lo, hi] içinden rastgele ama etkinlik boyunca sabit bir değer."""
        return round(rng.uniform(lo, hi), 2)

    servers = [*web, *backup, *telemetry, *resolver, *video, *unique]
    extra = [f"203.0.113.{n}" for n in range(10, 251) if f"203.0.113.{n}" not in servers]
    devices = {}
    for name in names:
        early = {"gecikme_s": [0, 3 * slow]}
        own_resolver = rng.choice(resolver)
        acts = [
            dict(kanal="tls", etiket="benign_web", hedefler=rng.sample(web, SITES_PER_HOST), istek_sayisi=[2, 8],
                 up=[300, 1500], down=[5000, 120000], aralik_s=2, jitter=0.9, oturum_arasi_s=[1, 8 * slow], **early),
            dict(kanal="doh", etiket="benign_doh", hedefler=[own_resolver], istek_sayisi=[3, 12], up=0, down=0,
                 aralik_s=1.5, jitter=0.9, oturum_arasi_s=[2, 10 * slow], **early),
            dict(kanal="tls", etiket="benign_telemetri", hedefler=telemetry, istek_sayisi=FOREVER, up=[400, 900],
                 down=[50, 120], aralik_s=span(2 * slow, 8 * slow), jitter=0.05, **early),
        ]
        if name in video_hosts:
            acts.append(dict(kanal="quic", etiket="benign_video", hedefler=video, istek_sayisi=[4, 10], up=[200, 600],
                             down=[100000, 400000], aralik_s=3, jitter=0.3, oturum_arasi_s=[5, 20 * slow], **early))
        if name in backup_hosts:
            acts.append(dict(kanal="tls", etiket="benign_yedekleme", hedefler=[rng.choice(backup)],
                             istek_sayisi=[5, 15], up=[50000, 300000], down=[100, 400], aralik_s=1, jitter=0.5,
                             oturum_arasi_s=[10, 60 * slow], **early))
        if name in sync_hosts:
            acts.append(dict(kanal=rng.choice(["tls", "quic"]), etiket="benign_kisisel_senkron",
                             hedefler=[unique[sync_hosts.index(name)]], istek_sayisi=[4, 12], up=[500, 8000],
                             down=[60, 600], aralik_s=span(2 * slow, 5 * slow), jitter=0.8,
                             oturum_arasi_s=[2, 10 * slow], **_window(rng, duration_s)))
        kind = leakers.get(name)
        if kind == "sizinti_doh":
            # Cihazın zaten kullandığı meşru çözümleyici: yeni hedef sinyali yoktur.
            acts.append(dict(kanal="doh", etiket="exfil_doh", hedefler=[own_resolver], istek_sayisi=[20, 60],
                             up=[60, 140], down=0, aralik_s=span(slow, 3 * slow), jitter=span(0.3, 0.8),
                             oturum_arasi_s=[1, 5 * slow], **_window(rng, duration_s)))
        elif kind:
            servers.append(extra.pop(rng.randrange(len(extra))))
            channel = kind.removeprefix("sizinti_")
            acts.append(dict(kanal=channel, etiket=f"exfil_{channel}", hedefler=[servers[-1]], istek_sayisi=FOREVER,
                             up=[700, 2500], down=[40, 120], aralik_s=span(2 * slow, 8 * slow), jitter=span(0.2, 0.8),
                             dolgu=rng.randint(0, 800), **_window(rng, duration_s)))
        devices[name] = {"ip": host_ips[name], "etkinlik": acts}
    return {
        "aciklama": "Yalıtılmış laboratuvar; içerik rastgele bayttır.", "tohum": seed, "sure_s": duration_s,
        "yavaslik": slow, "cozumleyiciler": sorted(resolver), "cihazlar": devices,
        "sunucular": {f"s{i}": {"ip": ip, "gecikme_ms": rng.randint(5, 60)}
                      for i, ip in enumerate(sorted(servers))},
    }


def to_json(conf: dict) -> str:
    return json.dumps(conf, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--tohum", type=int, required=True)
    parser.add_argument("--sure", type=int, required=True)
    parser.add_argument("--yavaslik", type=float, default=15)
    parser.add_argument("--sizintisiz", action="store_true")
    a = parser.parse_args()
    print(to_json(scenario(a.tohum, a.sure, a.yavaslik, not a.sizintisiz)))

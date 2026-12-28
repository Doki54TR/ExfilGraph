"""Zorlaştırılmış senaryo v2. v1 senaryosunun üstüne kurulur; v1 üreticisi değişmez.

1. Her cihazın tek bir ortak DoH bağlantısı vardır; tünel sorguları meşru sorgularla aynı oturumdan geçer.
2. Tekil hedefli zararsız etkinlik 2'den 10'a çıkar; çoğu uzun oturumludur.
3. Sızıntı aralıkları log-normaldir (sigma 0,8-1,3). Zararsız tekil hedeflerin yarısı da aynı dağılımı
   kullanır; düzensizlik tek başına sızıntıyı ele vermez.
"""
import random

from senaryo_uret import FOREVER, _window, scenario

EXTRA_SYNC, CLOUD_DEVICES = 4, 4
HARD_NEGATIVES = ("benign_kisisel_senkron", "benign_cihaz_bulutu")


def scenario_v2(seed: int, duration_s: int, slow: float, leak: bool = True) -> dict:
    conf = scenario(seed, duration_s, slow, leak)
    rng = random.Random(f"exfilgraph-v2-{seed}")
    devices = conf["cihazlar"]
    delays = {s["ip"]: s["gecikme_ms"] for s in conf["sunucular"].values()}
    free = [ip for ip in (f"203.0.113.{n}" for n in range(10, 251)) if ip not in delays]
    rng.shuffle(free)

    def span(lo, hi):
        return round(rng.uniform(lo, hi), 2)

    for i, name in enumerate(rng.sample(sorted(devices), EXTRA_SYNC + CLOUD_DEVICES)):
        target = free.pop()
        delays[target] = rng.randint(5, 60)
        act = dict(kanal=rng.choice(["tls", "quic"]), hedefler=[target], aralik_s=span(slow, 8 * slow),
                   jitter=span(0.2, 0.8), **_window(rng, duration_s))
        if i < EXTRA_SYNC:
            act |= dict(etiket="benign_kisisel_senkron", istek_sayisi=[20, 80], up=[400, 4000], down=[40, 300],
                        oturum_arasi_s=[2, 10 * slow])
        else:  # tek uzun oturum: biçimce TLS/QUIC sızıntısına en yakın zararsız etkinlik
            act |= dict(etiket="benign_cihaz_bulutu", istek_sayisi=FOREVER, up=[300, 2500], down=[40, 200])
        devices[name]["etkinlik"].append(act)

    for device in devices.values():
        # Bağlantı boşta kalınca ya da ömrü dolunca kapanır, sonraki sorguda yeniden açılır. Sınır meşru sorguların
        # en uzun arasından (10 * slow) büyüktür; yoksa oturumun yaşı tüneli ele verir. Yavaşlık 15'te 160-300 sn.
        device["ortak_doh"] = {"bosta_kapat_s": span(32 * slow / 3, 20 * slow), "en_uzun_s": [40 * slow, 160 * slow]}
        for act in device["etkinlik"]:
            leaking = act["etiket"].startswith("exfil")
            if act["kanal"] == "doh":
                act["ortak"] = True
            if leaking:
                act["istek_sayisi"] = FOREVER
                act["aralik_s"] = span(slow, (4 if act["kanal"] == "doh" else 8) * slow)
            if leaking or act["etiket"] in HARD_NEGATIVES and rng.random() < 0.5:
                act["sigma"] = span(0.8, 1.3)  # istemci bunu görünce jitter'ı kullanmaz
                del act["jitter"]
    conf["surum"] = "v2"
    conf["sunucular"] = {f"s{i}": {"ip": ip, "gecikme_ms": delays[ip]} for i, ip in enumerate(sorted(delays))}
    return conf

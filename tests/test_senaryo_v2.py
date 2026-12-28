import ipaddress
import json
import random
from pathlib import Path

import numpy as np
import pytest
from havuz_uret import Pool
from istemci import gap
from ortak import LAB_NETS
from senaryo_uret import scenario, to_json
from senaryo_v2 import HARD_NEGATIVES, scenario_v2

ROOT = Path(__file__).resolve().parents[1]
SEEDS = range(60)
LEAKS = ("exfil_tls", "exfil_doh", "exfil_quic")


def acts(conf, *labels):
    return [(d, a) for d in conf["cihazlar"].values() for a in d["etkinlik"] if not labels or a["etiket"] in labels]


def test_same_seed_is_identical():
    assert all(to_json(scenario_v2(s, 21600, 15)) == to_json(scenario_v2(s, 21600, 15)) for s in SEEDS)


def test_v1_pool_still_matches_its_stored_scenarios():
    """v1 üreticisi değişseydi `finished` hata verirdi."""
    pool = Pool(ROOT / "configs/havuz.json")
    if not pool.out.exists():
        pytest.skip("v1 havuzu bu makinede yok")
    assert all(pool.finished(r) for r in pool.runs)


def test_every_tunnel_shares_the_resolver_connection():
    for seed in SEEDS:
        conf = scenario_v2(seed, 21600, 15)
        for device, act in acts(conf):
            assert act.get("ortak", False) == (act["kanal"] == "doh")
            if act["etiket"] == "exfil_doh":
                benign = next(a for a in device["etkinlik"] if a["etiket"] == "benign_doh")
                assert act["hedefler"] == benign["hedefler"] and len(act["hedefler"]) == 1
        for device in conf["cihazlar"].values():  # yalnızca sızdıranda değil
            benign = next(a for a in device["etkinlik"] if a["etiket"] == "benign_doh")
            # Meşru sorgular bağlantıyı kendi başlarına açık tutar; oturum yaşı tüneli ele vermez.
            assert max(150, benign["oturum_arasi_s"][1]) < 160 <= device["ortak_doh"]["bosta_kapat_s"] <= 300


def test_ten_hard_negatives_with_private_targets():
    for seed in SEEDS:
        conf = scenario_v2(seed, 21600, 15)
        targets = [a["hedefler"] for _, a in acts(conf, *HARD_NEGATIVES)]
        assert len(targets) == 10 and all(len(t) == 1 for t in targets)
        flat = [t[0] for t in targets]
        others = {t for _, a in acts(conf) if a["etiket"] not in HARD_NEGATIVES for t in a["hedefler"]}
        assert len(set(flat)) == 10 and not set(flat) & others
        assert len(acts(conf, "benign_cihaz_bulutu")) == 4


def test_leak_gaps_are_irregular_but_not_a_marker():
    benign = []
    for seed in SEEDS:
        conf = scenario_v2(seed, 21600, 15)
        assert all("sigma" in a and "jitter" not in a for _, a in acts(conf, *LEAKS))
        benign += ["sigma" in a for _, a in acts(conf, *HARD_NEGATIVES)]
    assert 0.4 < np.mean(benign) < 0.6


def test_lognormal_gap_is_more_irregular_than_v1():
    def cv(act):
        rng = random.Random(1)
        x = np.array([gap(rng, act) for _ in range(20000)])
        return x.std() / x.mean(), x
    worst_v1, _ = cv({"aralik_s": 60, "jitter": 0.8})
    for sigma in (0.8, 1.3):
        spread, x = cv({"aralik_s": 60, "sigma": sigma})
        assert spread > 1.6 * worst_v1 and x.min() > 0 and x.max() <= 300
        assert 45 < x.mean() < 65  # üst sınır ortalamayı biraz düşürür


def test_invariants_and_no_address_tied_to_one_class():
    leak, clean = set(), set()
    for seed in range(300):
        conf = scenario_v2(seed, 21600, 15)
        ips = [d["ip"] for d in conf["cihazlar"].values()] + [s["ip"] for s in conf["sunucular"].values()]
        assert len(ips) == len(set(ips)) and all(any(ipaddress.ip_address(i) in n for n in LAB_NETS) for i in ips)
        for device, act in acts(conf):
            assert set(act["hedefler"]) <= set(ips)
            (leak if act["etiket"] in LEAKS else clean).update([device["ip"], *act["hedefler"]])
            if "bitis_s" in act:
                assert 0 < act["gecikme_s"] < act["bitis_s"] < conf["sure_s"]
    assert leak <= clean


def test_clean_run_has_no_leak():
    assert not acts(scenario_v2(1, 21600, 15, leak=False), *LEAKS)


def test_pool_manifest():
    conf = json.loads((ROOT / "configs/havuz_v2.json").read_text(encoding="utf-8"))
    runs = conf["kosular"]
    count = {s: sum(r["bolme"] == s for r in runs) for s in ("train", "val", "test")}
    assert count == {"train": 6, "val": 4, "test": 24} and len(runs) == 34
    events = sum(len(acts(scenario_v2(r["tohum"], conf["sure_s"], conf["yavaslik"], r["sizinti"]), *LEAKS))
                 for r in runs if r["bolme"] == "test")
    assert events == 72
    seeds = [r["tohum"] for name in ("havuz", "havuz_v2", "pilot", "pilot_v2", "duman", "duman_v2")
             for r in json.loads((ROOT / f"configs/{name}.json").read_text(encoding="utf-8"))["kosular"]]
    assert len(seeds) == len(set(seeds))
    assert conf["ad"] != "havuz_v1" and scenario(1101, 21600, 15) != scenario_v2(1101, 21600, 15)

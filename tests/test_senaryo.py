import ipaddress

import pytest
from ortak import LAB_NETS
from senaryo_uret import scenario, to_json

SEEDS = range(40)


def roles(conf):
    """{etiket: (cihaz IP'leri, hedef IP'leri)}"""
    out = {}
    for device in conf["cihazlar"].values():
        for act in device["etkinlik"]:
            hosts, dests = out.setdefault(act["etiket"], (set(), set()))
            hosts.add(device["ip"])
            dests.update(act["hedefler"])
    return out


def test_same_seed_is_identical():
    for seed in SEEDS:
        assert to_json(scenario(seed, 3600, 15)) == to_json(scenario(seed, 3600, 15))


@pytest.mark.parametrize("label", ["exfil_tls", "exfil_doh", "exfil_quic", "benign_kisisel_senkron"])
def test_roles_targets_and_windows_change_with_seed(label):
    confs = [scenario(s, 3600, 15) for s in SEEDS]
    hosts = {frozenset(roles(c)[label][0]) for c in confs}
    dests = {frozenset(roles(c)[label][1]) for c in confs}
    names = {n for c in confs for n, d in c["cihazlar"].items() if any(a["etiket"] == label for a in d["etkinlik"])}
    starts = {a["gecikme_s"] for c in confs for d in c["cihazlar"].values() for a in d["etkinlik"] if a["etiket"] == label}
    assert len(hosts) > 30 and len(dests) > 30 and len(starts) > 30
    assert len(names) >= 10  # 12 cihaz adının neredeyse hepsi bu rolü üstlenmiş


def test_no_address_is_tied_to_one_class():
    """Koşular birleşince ne cihaz ne hedef IP'si sızıntıyı ele vermemeli."""
    leak, clean = (set(), set()), (set(), set())
    for seed in range(300):
        for label, (hosts, dests) in roles(scenario(seed, 3600, 15)).items():
            side = leak if label.startswith("exfil") else clean
            side[0].update(hosts)
            side[1].update(dests)
    assert leak[0] <= clean[0] and leak[1] <= clean[1]


def test_scenario_invariants():
    for seed in SEEDS:
        conf = scenario(seed, 3600, 15)
        r = roles(conf)
        all_ips = [d["ip"] for d in conf["cihazlar"].values()] + [s["ip"] for s in conf["sunucular"].values()]
        assert len(all_ips) == len(set(all_ips))
        assert all(any(ipaddress.ip_address(ip) in net for net in LAB_NETS) for ip in all_ips)
        assert set().union(*(d for _, d in r.values())) <= set(all_ips)
        # Tünel, meşru DoH ile aynı çözümleyiciyi kullanır; TLS/QUIC sızıntı hedefi başkasına ait değildir.
        assert r["exfil_doh"][1] <= r["benign_doh"][1] <= set(conf["cozumleyiciler"])
        benign = set().union(*(d for label, (_, d) in r.items() if label.startswith("benign")))
        assert not (r["exfil_tls"][1] | r["exfil_quic"][1]) & benign
        leakers = [r[k][0] for k in ("exfil_tls", "exfil_doh", "exfil_quic")]
        assert all(len(h) == 1 for h in leakers) and len(set().union(*leakers)) == 3
        for act in (a for d in conf["cihazlar"].values() for a in d["etkinlik"] if "bitis_s" in a):
            assert 0 < act["gecikme_s"] < act["bitis_s"] < conf["sure_s"]


def test_clean_run_has_no_leak():
    assert not any(label.startswith("exfil") for label in roles(scenario(1, 3600, 15, leak=False)))

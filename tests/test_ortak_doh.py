"""Ortak DoH oturumu: istemci davranışı, dilim başına etiket ve seyrelme ölçümü."""
import asyncio
import io
import json
import struct

import istemci
import pytest
from exfilgraph.alt_edges import dilution as old_dilution
from exfilgraph.flows import read_flows
from exfilgraph.labels import label_sim_flows
from exfilgraph.mixing import dilution
from exfilgraph.verify import verify_run
from test_oturum import HOST, RESOLVER, T0, packet, run, tls  # noqa: F401

ASK = [(1, "benign_doh"), (100, "benign_doh"), (130, "exfil_doh"), (310, "benign_doh"), (620, "exfil_doh")]


@pytest.fixture
def shared(tmp_path):
    """Tek oturum, üç pencere: karışık, yalnızca meşru, yalnızca tünel."""
    packets = []
    for t, data in tls(T0, RESOLVER, 5001, [(d, 150) for d, _ in ASK]):
        packets.append((t, data))
    packets += [packet(T0 + d + .02, RESOLVER, HOST, 443, 5001, 90, 0x18) for d, _ in ASK]
    packets.sort()
    with open(tmp_path / "trafik.pcap", "wb") as out:
        out.write(struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1) + b"".join(p for _, p in packets))
    record = {"src_ip": HOST, "src_port": 5001, "dst_ip": RESOLVER, "dst_port": 443, "proto": 6, "kanal": "doh",
              "etiket": "benign_doh", "t0": T0, "t1": T0 + 621, "uygulama_up": 200,
              "sorgular": [[T0 + d - .001, label] for d, label in ASK]}
    (tmp_path / "etiket_h1.jsonl").write_text(json.dumps(record) + "\n")
    (tmp_path / "yakalama.txt").write_text(f"yakalanan={len(packets)} cekirdek_dusen=0\n")
    (tmp_path / "senaryo.json").write_text(json.dumps({"cozumleyiciler": [RESOLVER], "cihazlar": {"h1": {
        "ip": HOST, "etkinlik": [{"etiket": "benign_doh", "gecikme_s": 0, "ortak": True},
                                 {"etiket": "exfil_doh", "gecikme_s": 130, "ortak": True}]}}}))
    return tmp_path


def labelled(path):
    return label_sim_flows(read_flows(path / "trafik.pcap", "10.10.0.0/24", 300, frozenset({RESOLVER})), path)


def test_label_follows_queries_not_session(shared):
    flows = labelled(shared)
    assert flows.session.nunique() == 1
    assert flows.target.tolist() == [1, 0, 1]
    assert flows.label_raw.tolist() == ["exfil_doh", "benign_doh", "exfil_doh"]
    assert flows.sizinti_sorgu.tolist() == [1, 0, 1] and flows.zararsiz_sorgu.tolist() == [2, 1, 0]


def test_session_level_dilution_is_visible(shared):
    flows = labelled(shared)
    report = dilution(flows, 300)
    assert report["session"]["pozitif"] == 2 and report["session"]["karisik"] == 1 == report["pair"]["karisik"]
    assert old_dilution(flows, 300)["session"]["karisik"] == 0  # eski ölçü ortak bağlantıyı göremez


def test_v1_dilution_is_unchanged(run):  # noqa: F811
    path, flows, _ = run
    flows = label_sim_flows(flows, path)
    assert "sizinti_sorgu" not in flows and dilution(flows, 300) == old_dilution(flows, 300)


def test_query_missing_from_capture_is_an_error(shared):
    log = shared / "etiket_h1.jsonl"
    rec = json.loads(log.read_text())
    rec["sorgular"].append([T0 + 700, "exfil_doh"])
    log.write_text(json.dumps(rec))
    with pytest.raises(ValueError, match="yakalamada yok"):
        labelled(shared)


def test_verify_uses_first_tunnel_query_as_leak_start(shared, monkeypatch):
    monkeypatch.setattr("exfilgraph.verify.MAX_SILENCE_S", 600)
    _, summary = verify_run(shared)
    assert summary["doh_seyrelme"]["session"]["karisik"] == 1
    conf = (shared / "senaryo.json").read_text()
    (shared / "senaryo.json").write_text(conf.replace('"gecikme_s": 130', '"gecikme_s": 200'))
    with pytest.raises(ValueError, match="başlamadı"):
        verify_run(shared)


class FakeChannel:
    opened = busy = 0

    def __init__(self, *_):
        pass

    async def open(self, host):
        FakeChannel.opened += 1
        return 40000 + FakeChannel.opened

    async def exchange(self, up, down, tunnel):
        assert FakeChannel.busy == 0  # HTTP/1.1 bağlantısında istekler üst üste binmemeli
        FakeChannel.busy = 1
        await asyncio.sleep(0.01)
        FakeChannel.busy = 0

    async def close(self):
        pass


def test_tunnel_and_benign_queries_use_one_connection(monkeypatch):
    monkeypatch.setenv("EG_SAAT", "0")
    monkeypatch.setattr(istemci, "TlsChannel", FakeChannel)
    FakeChannel.opened = 0
    log = io.StringIO()

    async def scenario():
        hub = istemci.SharedDoh(HOST, {"bosta_kapat_s": 0.3, "en_uzun_s": [60, 60]}, log, "x")
        closer = asyncio.create_task(hub.close_when_idle())
        await asyncio.gather(*(hub.query(RESOLVER, u, lab) for u, lab in [(0, "benign_doh"), (90, "exfil_doh")] * 3))
        await asyncio.sleep(1.2)  # boşta kaldı: kapanmalı
        assert hub.channel is None
        await hub.query(RESOLVER, 0, "benign_doh")
        await hub.finish()
        closer.cancel()
    asyncio.run(scenario())
    first, second = map(json.loads, log.getvalue().splitlines())
    assert FakeChannel.opened == 2 and first["src_port"] != second["src_port"]
    assert [q[1] for q in first["sorgular"]].count("exfil_doh") == 3 and first["uygulama_up"] == 270
    assert first["istek"] == 6 and [q[1] for q in second["sorgular"]] == ["benign_doh"]

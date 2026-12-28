"""Oturum bilgisinin PCAP -> dilim -> etiket zincirinde kaybolmadığını kilitler."""
import gzip
import json
import socket
import struct

import pytest
from exfilgraph.flows import read_flows
from exfilgraph.graph import build_graphs
from exfilgraph.labels import label_sim_flows

HOST, RESOLVER, OTHER = "10.10.0.20", "203.0.113.30", "203.0.113.40"
T0 = 1_800_000_000  # 300 sn'nin tam katı
SERVER_HELLO = (b"\x16\x03\x03\x00\x38\x02\x00\x00\x34\x03\x03" + b"r" * 32 + b"\x00\x13\x01\x00"
                + b"\x00\x06\x00\x2b\x00\x02\x03\x04")
INITIAL, SHORT = b"\xc3\x00\x00\x00\x01", b"\x43"


def packet(t, src, dst, sport, dport, size, flags=None, data=b"\x17\x03\x03\x00\x00"):
    """size: taşıma yükünün gerçek boyu; PCAP'e yalnızca `data` yazılır (içeriksiz yakalama gibi)."""
    proto, head = (17, 8) if flags is None else (6, 20)
    ip = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + head + size, 0, 0, 64, proto, 0,
                     socket.inet_aton(src), socket.inet_aton(dst))
    l4 = (struct.pack("!HHHH", sport, dport, 8 + size, 0) if flags is None
          else struct.pack("!HHIIBBHHH", sport, dport, 0, 0, 5 << 4, flags, 0, 0, 0))
    frame = b"\0" * 12 + b"\x08\x00" + ip + l4 + (data if size else b"")
    return t, struct.pack("<IIII", int(t), round(t % 1 * 1e6), len(frame), 14 + 20 + head + size) + frame


def tls(t, dst, port, sends):
    """El sıkışma ve verilen (gecikme, bayt) gönderimleri."""
    yield packet(t, HOST, dst, port, 443, 0, 0x02)
    yield packet(t + .01, dst, HOST, 443, port, 0, 0x12)
    yield packet(t + .02, dst, HOST, 443, port, len(SERVER_HELLO), 0x18, SERVER_HELLO)
    for delay, size in sends:
        yield packet(t + delay, HOST, dst, port, 443, size, 0x18)


def quic(t, dst, port, sends):
    yield packet(t, HOST, dst, port, 443, 1200, data=INITIAL)
    yield packet(t + .01, dst, HOST, 443, port, 1200, data=INITIAL)
    for delay, size in sends:
        yield packet(t + delay, HOST, dst, port, 443, size, data=SHORT)


SESSIONS = [  # (üretici, t0, hedef, port, gönderimler, kanal, etiket)
    (tls, 10, RESOLVER, 5001, [(1, 100), (2, 100)], "doh", "benign_doh"),
    (tls, 11, RESOLVER, 5002, [(1, 250), (9, 250)], "doh", "exfil_doh"),  # aynı pencere ve aynı kenar
    (tls, 60, RESOLVER, 5001, [(1, 90)], "doh", "exfil_doh"),             # aynı port yeniden kullanıldı
    (tls, 20, OTHER, 5003, [(1, 700), (400, 700), (900, 700)], "tls", "exfil_tls"),  # üç pencereye yayılır
    (quic, 30, OTHER, 5003, [(1, 300), (2, 300)], "quic", "benign_video"),  # aynı port, farklı protokol
    (quic, 90, OTHER, 5003, [(1, 300)], "quic", "exfil_quic"),              # QUIC'te port yeniden kullanımı
]


@pytest.fixture
def run(tmp_path):
    packets = sorted(p for make, t, dst, port, sends, *_ in SESSIONS for p in make(T0 + t, dst, port, sends))
    with gzip.open(tmp_path / "trafik.pcap.gz", "wb") as out:
        out.write(struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1) + b"".join(p for _, p in packets))
    (tmp_path / "etiket_h1.jsonl").write_text("".join(json.dumps({
        "src_ip": HOST, "src_port": port, "dst_ip": dst, "dst_port": 443, "proto": 6 if make is tls else 17,
        "kanal": channel, "etiket": label, "t0": T0 + t, "t1": T0 + t + sends[-1][0],
        "uygulama_up": sum(s for _, s in sends)}) + "\n"
        for make, t, dst, port, sends, channel, label in SESSIONS))
    flows = read_flows(tmp_path / "trafik.pcap.gz", "10.10.0.0/24", 300, frozenset({RESOLVER}))
    return tmp_path, flows, len(packets)


def test_every_session_survives_with_port_proto_channel_and_label(run):
    path, flows, n_packets = run
    flows = label_sim_flows(flows, path)
    got = sorted(flows.drop_duplicates("session")[["src_port", "proto", "channel", "label_raw"]].itertuples(index=False, name=None))
    assert got == sorted((port, 6 if make is tls else 17, ch, lab) for make, _, _, port, _, ch, lab in SESSIONS)
    assert (flows.pkts_up + flows.pkts_down).sum() == n_packets == flows.attrs["packets"]


def test_bytes_per_session_are_exact(run):
    _, flows, _ = run
    up = flows.groupby("session")["bytes_up"].sum()
    for make, _, dst, port, sends, *_ in SESSIONS:
        head, opening = (40, 40) if make is tls else (28, 1228)
        assert sum(s + head for _, s in sends) + opening in set(up.filter(like=f":{port}>{dst}"))


def test_diluted_doh_edge_can_be_split_again(run):
    path, flows, _ = run
    flows = label_sim_flows(flows, path)
    edge = build_graphs(flows, 300)[0].edges[("host", HOST), ("dst", RESOLVER)]
    assert edge["y"] == 1 and edge["n_sessions"] == 3  # tek kenarda eriyor
    doh = flows[flows.channel == "doh"]
    assert doh.groupby("session").target.nunique().eq(1).all()  # oturum düzeyinde saf
    assert sorted(doh.target) == [0, 1, 1]


def test_long_session_keeps_identity_across_windows(run):
    _, flows, _ = run
    long = flows[flows.session.str.startswith(f"{HOST}:5003>{OTHER}:443/6")]
    assert len(long) == 3 and long.session.nunique() == 1


def test_missing_or_extra_record_is_an_error(run):
    path, flows, _ = run
    log = path / "etiket_h1.jsonl"
    log.write_text("".join(log.read_text().splitlines(keepends=True)[:-1]))
    with pytest.raises(ValueError, match="Oturum uyuşmazlığı"):
        label_sim_flows(flows, path)

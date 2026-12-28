"""Koşu denetiminin bozuk veriyi gerçekten reddettiğini sınar."""
import gzip
import json

import pytest
from exfilgraph import verify
from test_oturum import HOST, SESSIONS, run  # noqa: F401  (run bir fixture'dır)


@pytest.fixture
def run_dir(run, monkeypatch):  # noqa: F811
    path, _, n = run
    monkeypatch.setattr(verify, "MAX_SILENCE_S", 600)  # küçük örnekte paketler seyrek
    starts = {}
    for _, t, *_, label in SESSIONS:
        starts.setdefault(label, t - SESSIONS[0][1])
    conf = {"cozumleyiciler": ["203.0.113.30"], "cihazlar": {"h1": {"ip": HOST, "etkinlik": [
        {"etiket": label, "gecikme_s": t} for label, t in starts.items()]}}}
    (path / "senaryo.json").write_text(json.dumps(conf))
    (path / "yakalama.txt").write_text(f"yakalanan={n} cekirdek_dusen=0\n")
    return path


def test_intact_run_passes(run_dir):
    flows, summary = verify.verify_run(run_dir)
    assert summary["oturum"] == len(SESSIONS) == flows.session.nunique()
    assert summary["port_yeniden_kullanimi"] == 2
    assert summary["graflar"]["300s"]["pozitif_kenar"] > 0


def edit(path, change):
    path.write_text(change(path.read_text()))


@pytest.mark.parametrize("file, change, message", [
    ("yakalama.txt", lambda s: s.replace("dusen=0", "dusen=3"), "düşürdü"),
    ("yakalama.txt", lambda s: s.replace("yakalanan=", "yakalanan=1"), "yakalayıcı"),
    ("etiket_h1.jsonl", lambda s: s.replace('"kanal": "quic"', '"kanal": "tls"'), "kanal"),
    ("etiket_h1.jsonl", lambda s: s.replace('"uygulama_up": 700', '"uygulama_up": 9999')
     .replace('"uygulama_up": 2100', '"uygulama_up": 9999'), "yakalama eksik"),
    ("senaryo.json", lambda s: s.replace('"exfil_tls", "gecikme_s": 10', '"exfil_tls", "gecikme_s": 500'), "başlamadı"),
    ("senaryo.json", lambda s: s.replace('"benign_video"', '"benign_web"'), "eksik etkinlik"),
])
def test_corrupted_run_is_rejected(run_dir, file, change, message):
    before = (run_dir / file).read_text()
    edit(run_dir / file, change)
    assert (run_dir / file).read_text() != before
    with pytest.raises(ValueError, match=message):
        verify.verify_run(run_dir)


def test_backwards_clock_is_rejected(run_dir):
    with gzip.open(run_dir / "trafik.pcap.gz") as handle:
        data = handle.read()
    first = 16 + int.from_bytes(data[32:36], "little")
    body = data[24:]
    with gzip.open(run_dir / "trafik.pcap.gz", "wb") as out:  # ilk iki paket yer değiştirir
        second = 16 + int.from_bytes(body[first + 8:first + 12], "little")
        out.write(data[:24] + body[first:first + second] + body[:first] + body[first + second:])
    with pytest.raises(ValueError, match="geri gidiyor"):
        verify.verify_run(run_dir)


def test_sleep_gap_is_rejected(run_dir, monkeypatch):
    monkeypatch.setattr(verify, "MAX_SILENCE_S", 60)
    with pytest.raises(ValueError, match="kesinti"):
        verify.verify_run(run_dir)

"""Faz 5 bozmaları: hacim muhasebesi, yalnızca sızıntıya dokunma, etiketlerin korunması."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
import faz5_kacinma as k  # noqa: E402

T0 = 300_000.0


def flow(session, target, channel="tls", start=T0, sizes=(52, 52, 1000), leak=0, clean=0):
    sizes = np.array(sizes, float)
    volume = {f"{n}_{s}": v for s in ("up", "down") for n, v in (("bytes", int(sizes.sum())), ("pkts", len(sizes)))}
    stats = {f"size_{s}_{n}": v for s in ("up", "down") for n, v in (("mean", sizes.mean()), ("std", sizes.std()))}
    return {"window": int(start // 300), "ts_start": start, "ts_end": start + 200, "session": session, "src_ip": "10.0.0.1", "dst_ip": "9.9.9.9",
            "src_port": 1, "dst_port": 443, "proto": 6, "channel": channel, "enc_version": "TLS1.3", **volume, **stats, "iat_mean": 1.0, "iat_std": 1.0,
            "bursts": [start, start + 100, start + 200], "sizinti_sorgu": leak, "zararsiz_sorgu": clean, "ilk_sizinti": np.nan,
            "label_raw": "exfil_tls" if target else "benign_web", "target": target}


def test_padding_moments_match_real_packets():
    """İki noktalı varsayım, ACK ve tek boy veri paketinden oluşan gerçek dilimde birebirdir."""
    row, rng = flow("a", 1, sizes=[52] * 40 + [700] * 60), np.random.default_rng(3)
    got = k.pad_side(row, "up", 200, rng)
    extra = np.random.default_rng(3).uniform(0, 200, 60).round()
    packets = np.concatenate([np.full(40, 52.0), 700 + extra])
    assert got["bytes_up"] == packets.sum()
    assert (got["size_up_mean"], got["size_up_std"]) == pytest.approx((packets.mean(), packets.std()))


def test_padding_respects_mtu_and_leaves_benign_rows():
    flows = pd.DataFrame([flow("a", 1, sizes=[1500] * 5), flow("b", 0)])
    out = k.pad(flows, 600, 600, np.random.default_rng(0))
    pd.testing.assert_frame_equal(out, flows)


def test_doh_padding_only_touches_the_leak_share():
    row = flow("a", 1, "doh", sizes=[200] * 100, leak=1, clean=3)
    assert k.leak_share(row) == 0.25
    grown = k.pad_side(row, "up", 100, np.random.default_rng(0))["bytes_up"] - row["bytes_up"]
    assert 0 < grown <= 25 * 100


@pytest.mark.parametrize("limit", [0, 120, 300])
def test_jitter_keeps_volume_bursts_and_benign_flows(limit):
    flows = pd.DataFrame([flow("a", 1), flow("a", 1, start=T0 + 300), flow("b", 0), flow("c", 0, start=T0 + 1500)])
    out = k.jitter(flows, limit, np.random.default_rng(1))
    old, new = (f[f["session"] == "a"] for f in (flows, out))
    assert sum(map(len, new["bursts"])) == 6 and new["target"].eq(1).all()
    assert abs(new["bytes_up"].sum() - old["bytes_up"].sum()) <= len(new)
    assert (new["ts_start"] // 300 == new["window"]).all() and (new["ts_end"] // 300 == new["window"]).all()
    assert min(b for r in new["bursts"] for b in r) >= T0
    pd.testing.assert_frame_equal(out[out["session"] != "a"].reset_index(drop=True), flows[flows["session"] != "a"].reset_index(drop=True), check_dtype=False)
    if limit == 0:
        assert new["bursts"].tolist() == old["bursts"].tolist()


def test_partial_recompute_equals_the_full_feature_code():
    """Hızlı yol (yalnız değişen oturumlar + düğümler), bozulmuş akışta asıl özellik koduyla aynı tabloyu verir."""
    rng, rows = np.random.default_rng(0), []
    for i in range(40):
        leak = i % 8 == 0
        row = flow(f"s{i % 16}", int(leak), start=T0 + 300 * (i // 8) + 20, sizes=rng.integers(52, 1400, 6))
        rows.append(row | {"src_ip": f"10.0.0.{i % 4}", "dst_ip": f"9.9.9.{i % 16 % 5}"})
    flows = pd.DataFrame(rows).sort_values("ts_start", ignore_index=True)
    sessions = flows.loc[flows["target"] == 1, "session"].unique()
    bent = k.jitter(k.pad(flows, 300, 300, rng), 200, rng)
    fast, full = k.replace_sessions(k.features(flows, "r"), bent, sessions, "r"), k.features(bent, "r")
    assert not full["bytes_up"].equals(k.features(flows, "r")["bytes_up"])
    order = [c for c in full if c != "hist_presence"]
    fast, full = (t[order].sort_values(k.IDS, ignore_index=True) for t in (fast, full))
    pd.testing.assert_frame_equal(fast, full, check_dtype=False, rtol=1e-9)


def test_loss_criterion_is_relative_to_the_unperturbed_result():
    r = {"olay": 72, "recall": 0.7, "ap": 0.9, "fpr": 0.0, "fp": 0, "olaylar": {}, "pozitif": 1}
    assert k.summary([r | {"olay_yakalanan": 60}] * 3, 63)["kayip_5_altinda"]
    assert not k.summary([r | {"olay_yakalanan": 59}] * 3, 63)["kayip_5_altinda"]

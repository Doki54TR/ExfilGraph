from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from exfilgraph.history import HISTORY_FEATURES, history_features

W = 300


def slices(times, up=1000, src="h1", dst="d", session="s", width=0.0):
    """Verilen gönderim anlarından pencereye hizalı akış dilimleri."""
    times = np.asarray(times, float)
    return pd.DataFrame([
        {"session": session, "src_ip": src, "dst_ip": dst, "channel": "tls", "ts_start": part.min(),
         "ts_end": part.max() + width, "bytes_up": up * len(part), "bursts": list(part)}
        for _, part in pd.Series(times).groupby(times // W)])


def test_slow_channel_is_measurable_only_with_history():
    """100 sn'de bir gönderim: pencere başına 3 patlama yetmez, 1 saatlik geçmiş yeter."""
    flows = slices(np.arange(20, 3600, 100))
    short, long = history_features(flows, W, lookback=1), history_features(flows, W, lookback=12)
    assert short["long_periodicity"].isna().all()
    assert long["long_periodicity"].iloc[1:].to_numpy() == pytest.approx(1)
    assert long["long_interval"].iloc[-1] == 100


def test_jittered_beacon_scores_above_random_traffic():
    rng = np.random.default_rng(0)
    beacon = np.cumsum(100 * (1 + rng.uniform(-0.6, 0.6, 400)))
    random = np.cumsum(rng.exponential(100, 400))
    score = {n: history_features(slices(t), W)["long_periodicity"].median() for n, t in (("b", beacon), ("r", random))}
    assert score["b"] == pytest.approx(1 - 0.6 / np.sqrt(3), abs=0.06)  # düzgün dağılımın kuramsal değeri
    assert score["r"] < 0.25


def test_history_is_causal():
    rng = np.random.default_rng(1)
    flows = pd.concat([slices(np.sort(rng.uniform(0, 9000, 150)), session="a"),
                       slices(np.sort(rng.uniform(2000, 9000, 90)), session="b", dst="e")], ignore_index=True)
    full = history_features(flows, W)
    for cut in (5, 12, 20):
        past = history_features(flows[flows.ts_start < cut * W], W)
        pd.testing.assert_frame_equal(full[full.index.get_level_values("w") < cut], past)


def test_old_activity_leaves_the_lookback():
    flows = pd.concat([slices(np.arange(0, 300, 10)), slices([20 * W + 5])], ignore_index=True)
    last = history_features(flows, W, lookback=12).iloc[-1]
    assert last["long_n_bursts"] == 1 and last["long_bytes_up"] == 1000
    assert last["long_presence"] == pytest.approx(1 / 12)


def test_trend_sign_and_scale():
    def trend(volumes):
        flows = pd.concat([slices([k * W + 1], up=v) for k, v in enumerate(volumes)], ignore_index=True)
        return history_features(flows, W)["long_trend"]
    growing = trend([1000 * 2 ** k for k in range(6)])
    assert growing.iloc[:2].isna().all() and growing.iloc[-1] == pytest.approx(1, abs=0.01)
    assert trend([32000, 16000, 8000, 4000]).iloc[-1] < -0.9
    assert trend([5000] * 6).iloc[-1] == pytest.approx(0, abs=1e-9)


def test_burst_crossing_the_window_border_is_counted_once():
    crossing = pd.concat([slices([100, 299.8], width=0.1), slices([300.1])], ignore_index=True)
    assert history_features(crossing, W)["long_n_bursts"].iloc[-1] == 2
    separate = pd.concat([slices([100, 250], width=0.1), slices([310])], ignore_index=True)
    assert history_features(separate, W)["long_n_bursts"].iloc[-1] == 3


def test_sessions_do_not_mix_at_session_level():
    flows = pd.concat([slices(np.arange(0, 3600, 100), session="a"),
                       slices(np.arange(37, 3600, 61), session="b")], ignore_index=True)
    by_session = history_features(flows, W, "session")["long_periodicity"].groupby("key").last()
    assert by_session.to_numpy() == pytest.approx([1, 1])
    assert history_features(flows, W, "pair")["long_periodicity"].iloc[-1] < 0.7


def test_history_features_are_documented():
    doc = (Path(__file__).parents[1] / "docs/04_faz2_on_hazirlik.md").read_text(encoding="utf-8")
    assert [f for f in HISTORY_FEATURES if f"`{f}`" not in doc] == []

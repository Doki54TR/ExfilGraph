"""Faz 2 veri katmanı, ölçüler, GNN nedenselliği ve açıklama denetimleri (yapay veriyle, hızlı)."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import torch
from exfilgraph.analysis import FEATURES, LeakageError
from exfilgraph.dataset import Encoder, select_features
from exfilgraph.explain import gnn_contributions
from exfilgraph.graph import DST_FEATURES, HOST_FEATURES
from exfilgraph.metrics import evaluate, interval, pick_threshold, to_pairs
from exfilgraph.model import TemporalGNN, fit, run_graph, score

sys.path.append(str(Path(__file__).resolve().parents[1] / "scripts"))
from faz2_egit import ROOT, measure, output_dir  # noqa: E402

RNG = np.random.default_rng(0)


def table(run="r", split="train", windows=12, hosts=4, dsts=5, sessions=1):
    keys = [(w, f"h{h}", f"d{d}", f"s{s}") for w in range(windows) for h in range(hosts) for d in range(dsts) for s in range(sessions)]
    t = pd.DataFrame(keys, columns=["w", "src_ip", "dst_ip", "key"])
    t = pd.concat([t, pd.DataFrame(RNG.normal(size=(len(t), len(FEATURES))), columns=FEATURES)], axis=1)
    t["y"] = ((t.src_ip == "h1") & (t.dst_ip == "d2") & (t.w > 3)).astype(int)
    t["uplink_ratio"] += 6 * t.y
    for column, names in (("src_ip", HOST_FEATURES), ("dst_ip", DST_FEATURES)):  # düğüm özelliği aynı düğümde aynıdır
        for n in names:
            t[n] = t.groupby(["w", column])[n].transform("first")
    return t.assign(run=run, split=split, label_raw=np.where(t.y == 1, "exfil_tls", "benign_web"))


def dims(encoder):
    return {k: len(encoder.names(k)) for k in ("edge", "host", "dst")}


def test_selection_and_threshold_refuse_foreign_splits():
    with pytest.raises(LeakageError):
        select_features(pd.concat([table(), table(split="test")]), "pair")
    with pytest.raises(LeakageError):
        pick_threshold(table(split="test"), np.zeros(240))


def test_selection_prunes_copies_constants_and_label_leaking_masks():
    t = table()
    t["rate_up"], t["ch_other"] = t["bytes_up"] * 3, 0.0
    t.loc[t.y == 0, "long_periodicity"] = np.nan
    t.loc[t.index % 25 == 0, "periodicity"] = np.nan
    pair, session = select_features(t, "pair"), select_features(t, "session")
    assert "bytes_up" in pair.features and pair.dropped["rate_up"].startswith("bytes_up")
    assert pair.dropped["ch_other"] == "sabit"
    assert "long_periodicity" in pair.risky_masks and "long_periodicity" not in pair.masks and "periodicity" in pair.masks
    assert "long_trend" in pair.features and "long_trend" not in session.features
    names = Encoder.fit(t, "pair").names()
    assert "periodicity__dolu" in names and "long_periodicity__dolu" not in names
    assert not any("ip" == n or "port" in n for n in names)


def test_threshold_respects_the_budget_even_with_ties():
    val = pd.DataFrame({"split": "val", "y": [0] * 2000 + [1] * 10})
    s = np.r_[np.arange(2000.0), np.full(10, 1998.5)]
    assert (s[:2000] > pick_threshold(val, s)).sum() == 1  # %0,05 x 2000 = 1
    tied = np.r_[np.zeros(2000), np.ones(10)]
    assert (tied[:2000] > pick_threshold(val, tied)).sum() == 0 and (tied[2000:] > pick_threshold(val, tied)).all()


def test_metrics_by_hand():
    t = table(split="val")
    s = t.y.to_numpy(float).copy()
    s[np.flatnonzero(t.y == 0)[:2]] = 1  # iki yanlış alarm
    s[np.flatnonzero(t.y == 1)[0]] = 0  # bir kaçırma
    r = evaluate(t, s, 0.5, 43200)
    assert (r["tp"], r["fp"], r["recall"]) == (7, 2, 7 / 8) and r["precision"] == pytest.approx(7 / 9)
    assert r["cihaz_gun_yanlis_alarm"] == pytest.approx(2 / (4 * 0.5))
    assert r["olay_yakalanan"] == r["olay"] == 1 and r["olaylar"]["r/exfil_tls"]["ilk_alarm_pencere"] == 1
    assert interval(0, 100)[0] == 0 and interval(0, 100)[1] == pytest.approx(0.0362, abs=1e-3)


def test_session_decisions_project_to_pairs():
    t = table(sessions=2)
    pairs, s = to_pairs(t, np.arange(len(t), dtype=float))
    assert len(pairs) == len(t) / 2 and s.max() == len(t) - 1 and pairs.y.sum() == t.y.sum() / 2


def test_level_comparison_uses_the_same_budget_in_the_same_unit():
    """Oturum biriminde 4000 x %0,05 = 2 yanlış alarm; çift biriminde 2000 x %0,05 = 1 olmalı."""
    def big(split):
        t = pd.DataFrame({"w": np.repeat(np.arange(2010), 2), "src_ip": "h", "dst_ip": "d", "run": "r", "split": split})
        return t.assign(y=(t.w >= 2000).astype(int), label_raw=np.where(t.w >= 2000, "exfil_tls", "benign_web"))
    s = np.arange(4020.0)
    s[1::2] -= 4000  # her çiftin ikinci oturumu önemsiz skorlu
    r = measure("m", "session", big("val"), big("test"), s, s, 21600)
    assert (r["val"]["fp"], r["val_cift_birimi"]["fp"], r["val_cift_esigi"]["fp"]) == (2, 2, 1)
    assert r["test_cift_esigi"]["esik"] == r["val_cift_esigi"]["esik"]
    assert "val_cift_esigi" not in measure("m", "pair", big("val"), big("test"), s, s, 21600)


def test_gnn_does_not_see_the_future():
    t = table()
    encoder = Encoder.fit(t, "pair")
    model = TemporalGNN(dims(encoder))
    changed = t.copy()
    changed.loc[changed.w >= 6, list(FEATURES)] += 5
    a, b = (score(model, [run_graph(x, encoder)]) for x in (t, changed))
    past = (t.w < 6).to_numpy()
    np.testing.assert_allclose(a[past], b[past], atol=1e-5)
    assert np.abs(a[~past] - b[~past]).max() > 1e-3
    # Geçmiş ise GRU üzerinden bugünü etkiler.
    changed = t.copy()
    changed.loc[changed.w < 6, list(FEATURES)] += 5
    assert np.abs(score(model, [run_graph(changed, encoder)]) - a)[~past].max() > 1e-4


def test_gnn_ignores_ip_names_and_learns():
    runs, v = [table(f"r{i}") for i in range(6)], table("v", "val")
    encoder = Encoder.fit(pd.concat(runs), "pair")
    model, info = fit([run_graph(r, encoder) for r in runs], [run_graph(v, encoder)], dims(encoder), 0, epochs=60)
    assert info["val_ap"] > 0.9
    renamed = v.assign(src_ip=v.src_ip.map(lambda x: "z" + x), dst_ip=v.dst_ip.map({f"d{i}": f"x{9 - i}" for i in range(5)}))
    np.testing.assert_allclose(score(model, [run_graph(v, encoder)]), score(model, [run_graph(renamed, encoder)]), atol=1e-4)


def test_explanations_are_complete_and_find_the_planted_cause():
    t = table()
    encoder = Encoder.fit(t, "pair")
    graph = run_graph(t, encoder)
    model, _ = fit([graph], [graph], dims(encoder), 0, epochs=60)
    c = gnn_contributions(model, graph, int(np.flatnonzero(t.y == 1)[-1]), {k: encoder.names(k) for k in dims(encoder)}, 200)
    assert abs(c["artik"]) < 0.1 * abs(c["logit"] - c["taban"]) + 0.05
    assert max(c["ozellik"], key=lambda k: c["ozellik"][k]) == "uplink_ratio"
    assert len(c["kenar"]) == len(t) and torch.isfinite(torch.tensor(c["kenar"])).all()


def test_each_pool_writes_to_its_own_folder():
    reports = ROOT / "reports"
    assert output_dir("havuz_v1", False) == (reports / "faz2").resolve()  # Faz 2 davranışı değişmedi
    assert output_dir("havuz_v1", True) == (reports / "faz2_gelistirme").resolve()
    assert output_dir("havuz_v2_2s", False) == (reports / "faz3/havuz_v2_2s").resolve()
    assert output_dir("havuz_v2_2s", True) == (reports / "faz3/havuz_v2_2s_gelistirme").resolve()
    assert output_dir("havuz_v2_2s", False, reports / "faz3/deneme") == (reports / "faz3/deneme").resolve()


@pytest.mark.parametrize("pool, development, folder", [
    ("havuz_v2_2s", False, "faz2"), ("havuz_v2_2s", False, "faz2/alt"), ("havuz_v2_2s", False, "faz3/../faz2"),
    ("havuz_v2_2s", True, "faz2_gelistirme"), ("havuz_v1", True, "faz2"), ("havuz_v1", False, "faz2_gelistirme")])
def test_phase2_results_cannot_be_overwritten(pool, development, folder):
    with pytest.raises(SystemExit, match="ayrılmış"):
        output_dir(pool, development, ROOT / "reports" / folder)

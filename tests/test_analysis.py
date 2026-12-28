import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from exfilgraph.analysis import FEATURES, LeakageError, Scaler, auc, correlated_pairs, edge_table, feature_report
from exfilgraph.labels import label_sim_flows
from test_oturum import run  # noqa: F401  (fixture)

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from faz2_oznitelik import select_runs  # noqa: E402


def table(n=200, split="train", shift=0.0, seed=0):
    rng = np.random.default_rng(seed)
    t = pd.DataFrame(rng.normal(size=(n, len(FEATURES))) + shift, columns=FEATURES)
    t["y"] = (np.arange(n) % 4 == 0).astype(int)
    return t.assign(split=split, label_raw=np.where(t.y == 1, "exfil_tls", "benign_web"))


@pytest.mark.parametrize("function", [Scaler.fit, feature_report, correlated_pairs])
@pytest.mark.parametrize("foreign", ["val", "test"])
def test_statistics_refuse_other_splits(function, foreign):
    mixed = pd.concat([table(), table(1, foreign)], ignore_index=True)
    function(table())
    with pytest.raises(LeakageError):
        function(mixed)


def test_scaler_uses_train_statistics_on_new_data():
    scaler = Scaler.fit(table())
    assert scaler.transform(table()).median().abs().max() < 1e-9
    assert scaler.transform(table(split="test", shift=3)).median().min() > 0.5  # kayma silinmez
    assert Scaler(**scaler.to_dict()) == scaler


def test_scaler_handles_constant_and_missing_features():
    t = table()
    t["ch_tls"], t["periodicity"] = 1.0, np.nan
    x = Scaler.fit(t).transform(t)
    assert (x["ch_tls"] == 0).all() and x["periodicity"].isna().all()
    assert np.isfinite(x.drop(columns="periodicity").to_numpy()).all()


def test_auc_direction_ties_and_small_samples():
    y = pd.Series([0] * 5 + [1] * 5)
    assert auc(pd.Series(range(10)), y) == 1 and auc(pd.Series(range(10)) * -1, y) == 0
    assert auc(pd.Series([7] * 10), y) == 0.5
    assert np.isnan(auc(pd.Series([np.nan] + [1.0] * 9), y))  # bir sınıfta 4 örnek kaldı


def test_report_shows_missingness_separation_and_constants():
    t = table()
    t["bytes_up"] = t.y * 100.0
    t.loc[t.y == 1, "periodicity"] = np.nan
    t["ch_other"] = 0.0
    r = feature_report(t)
    assert r.loc["bytes_up", "auc"] == 1 == r.loc["bytes_up", "auc_exfil_tls"]
    assert (r.loc["periodicity", "eksik_sizinti"], r.loc["periodicity", "eksik_diger"]) == (1, 0)
    assert r.loc["ch_other", "sabit"] and not r.loc["bytes_up", "sabit"]


def test_correlated_pairs_finds_monotone_copy():
    t = table()
    t["rate_up"] = np.exp(t["bytes_up"])
    assert [(p["a"], p["b"], p["rho"]) for p in correlated_pairs(t)] == [("bytes_up", "rate_up", 1.0)]


@pytest.mark.parametrize("level, positives", [("pair", 4), ("session", 6)])
def test_edge_table_from_real_packets(run, level, positives):  # noqa: F811
    path, flows, _ = run
    t = edge_table(label_sim_flows(flows, path), 300, level, "r", "train")
    assert set(FEATURES) <= set(t.columns) and t.y.sum() == positives
    assert not t.duplicated(["w", "src_ip", "dst_ip", "key"]).any()
    assert t.loc[t.y == 1, "label_raw"].str.contains("exfil").all()


def test_cli_never_selects_validation_or_test_runs(tmp_path):
    runs = [{"ad": f"{s}{i}", "bolme": s} for s in ("train", "val", "test") for i in (1, 2)]
    for name in ("train1", "val1", "test1"):
        (tmp_path / "h" / name).mkdir(parents=True)
        (tmp_path / "h" / name / "ozet.json").write_text("{}")
    manifest = {"ad": "h", "kosular": runs}
    assert select_runs(manifest, tmp_path, False) == ("train", ["train1"], ["train2"])
    with pytest.raises(SystemExit):
        select_runs(manifest, tmp_path, True)

"""Faz 4: test koşuları hiçbir yoldan giremez, kapanmış sonuçların üzerine yazılamaz, katlar birbirine sızmaz."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from exfilgraph import birikim, dataset, faz4, soc
from exfilgraph.analysis import LeakageError
from exfilgraph.donmus import FrozenModel, evidence

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT / "scripts"))
import faz2_egit  # noqa: E402
import faz4_kilit as kilit  # noqa: E402
import faz4_p1  # noqa: E402
import faz4_p2  # noqa: E402
import faz4_p3  # noqa: E402
import faz4_p4  # noqa: E402
import faz4_p5  # noqa: E402
import faz4_p7  # noqa: E402


def table(runs=faz4.DEV_RUNS, clean="v2_train_06"):
    rows = [(r, w, f"h{h}", f"d{h}", "", int(h == 0 and w > 3 and r != clean)) for r in runs for w in range(10) for h in range(5)]
    t = pd.DataFrame(rows, columns=["run", "w", "src_ip", "dst_ip", "key", "y"])
    return t.assign(split="train", label_raw=np.where(t.y == 1, "exfil_tls", "benign_web"))


def test_dev_runs_are_the_ten_train_and_val_runs():
    plan = json.loads(faz4.POOL.read_text(encoding="utf-8"))["kosular"]
    assert set(faz4.DEV_RUNS) == {r["ad"] for r in plan if r["bolme"] in ("train", "val")} and len(faz4.DEV_RUNS) == 10


@pytest.mark.parametrize("bad", [table(("v2_train_01", "v2_test_01")), table().assign(split="test")])
def test_test_rows_are_refused(bad):
    for use in (faz4.require_dev, lambda t: faz4.take(t, ["v2_train_01"], "train"), lambda t: faz4.nested_fold(t, "v2_train_01", None)):
        with pytest.raises(LeakageError):
            use(bad)
    with pytest.raises(LeakageError):
        faz4.leak_schedule(["v2_test_01"])


def test_loader_never_opens_a_test_run(monkeypatch):
    seen = {}

    def fake(conf, specs, splits, workers):
        seen.update(runs=[r["ad"] for r in conf["kosular"]], splits=splits)
        return {s: table() for s in specs}
    monkeypatch.setattr(faz4, "load_tables", fake)
    faz4.load_dev([(300, "pair", 12)])
    assert sorted(seen["runs"]) == sorted(faz4.DEV_RUNS) and "test" not in seen["splits"]


def test_relabelled_test_run_in_manifest_is_refused(tmp_path):
    conf = json.loads(faz4.POOL.read_text(encoding="utf-8"))
    conf["kosular"] = [r | {"bolme": "test"} if r["ad"] == "v2_val_01" else r for r in conf["kosular"]]
    (tmp_path / "liste.json").write_text(json.dumps(conf), encoding="utf-8")
    with pytest.raises(LeakageError):
        faz4.load_dev([(300, "pair", 12)], tmp_path / "liste.json")


@pytest.mark.parametrize("outer", faz4.DEV_RUNS)
def test_outer_run_stays_out_of_training_and_threshold(outer):
    t = table()

    def learn(parts, full, held):
        assert outer not in set(full.run) and set(held.run) == {outer} and not {"y", "label_raw"} & set(held)
        assert sorted(r for _, v in parts for r in v.run.unique()) == sorted(set(faz4.DEV_RUNS) - {outer})
        for train, val in parts:
            assert not set(train.run) & set(val.run) and outer not in {*train.run, *val.run} and val.y.sum() > 0
        return [np.arange(len(v), dtype=float) for _, v in parts], np.zeros(len(held)), {}
    fold = faz4.nested_fold(t, outer, learn)
    # Dış koşunun skoru ve etiketi değişse de eşik değişmez.
    flipped = t.assign(y=np.where(t.run == outer, 1 - t.y, t.y))
    again = faz4.nested_fold(flipped, outer, lambda p, f, h: (learn(p, f, h)[0], np.full(len(h), 99.0), {}))
    assert fold["esik"] == again["esik"] and fold["grup_esikleri"] == again["grup_esikleri"]


def test_summary_by_hand():
    t = table()
    folds = []
    for i, run in enumerate(faz4.DEV_RUNS):
        held = faz4.take(t, [run], "dis")
        s = held.y.to_numpy(float) + i  # katların ölçeği farklı; eşikler de öyle
        if run == "v2_train_01":
            s[np.flatnonzero(held.y == 1)[0]] = i  # ilk pencere kaçar
            s[np.flatnonzero(held.y == 0)[0]] = i + 1  # bir yanlış alarm
        folds.append({"kosu": run, "tablo": held, "skor": s, "esik": i + 0.5, "grup_esikleri": [i + 0.5] * 3, "bilgi": {}})
    r = faz4.summarize(folds, 7200, {("v2_train_01", "h0", "d0"): True})
    assert (r["genel"]["fp"], r["genel"]["tp"], r["genel"]["pozitif"], r["genel"]["olay"]) == (1, 53, 54, 9)
    assert r["ilk_alarm"]["exfil_tls"] == {"olay": 9, "yakalanan": 9, "ilk_pencerede": 8, "medyan": 0.0, "en_gec": 1}
    low, high = r["onyukleme"]["recall_ga95"]
    assert low <= 53 / 54 <= high


def test_scores_stay_aligned_with_rows():
    """MLP skorları koşu koşu üretilir; tablo sırası bozulursa etiketler kayar."""
    from test_faz2_model import table as features
    t = pd.concat([features(r) for r in ("b", "a")], ignore_index=True).sort_values(["run", "w", "src_ip", "dst_ip"], ignore_index=True)
    encoder = dataset.Encoder.fit(t, "pair")
    graphs = faz4_p1.graphs_of(t, encoder)
    np.testing.assert_allclose(np.concatenate([g.edge_x.numpy() for g in graphs]), encoder.transform(t, "edge"))


@pytest.mark.parametrize("extra", [[], ["--gelistirme"], ["--cikti-dizini", str(ROOT / "reports/faz3/havuz_v2_2s")]])
def test_closed_phase3_results_cannot_be_overwritten(monkeypatch, tmp_path, extra):
    """Koruma bozulursa eğitim başlamasın diye veri okuma da kapatılır."""
    class Reached(Exception):
        pass

    def stop(*args, **kwargs):
        raise Reached
    monkeypatch.setattr(faz2_egit, "load_tables", stop)
    monkeypatch.setattr(sys, "argv", ["faz2_egit.py", str(faz4.POOL), *extra])
    default_dev = extra == ["--gelistirme"] and not (ROOT / "reports/faz3/havuz_v2_2s_gelistirme").exists()
    if default_dev and not (ROOT / "data/synthetic/havuz_v2_2s").exists():
        pytest.skip("veri arşivi yok (docs/08_veri_ve_kapsam.md)")
    with pytest.raises(Reached if default_dev else SystemExit):
        faz2_egit.main()
    assert faz2_egit.refuse_overwrite(tmp_path) == tmp_path  # boş klasör serbest
    (tmp_path / "x").touch()
    with pytest.raises(SystemExit, match="dolu"):
        faz2_egit.refuse_overwrite(tmp_path)


def test_lock_reports_every_kind_of_change(tmp_path):
    (tmp_path / "k").mkdir()
    for n in "abc":
        (tmp_path / "k" / n).write_text(n)
    before = kilit.snapshot(tmp_path, ("k",), ())
    (tmp_path / "k/a").write_text("değişti")
    (tmp_path / "k/b").unlink()
    (tmp_path / "k/d").write_text("d")
    assert kilit.compare(before, before) == []
    assert kilit.compare(before, kilit.snapshot(tmp_path, ("k",), ())) == ["silinmiş: k/b", "eklenmiş: k/d", "değişmiş: k/a"]


def test_locked_code_and_reports_are_unchanged():
    """Büyük veri klasörleri burada okunmaz; onlar için `scripts/faz4_kilit.py --dogrula`."""
    small = ("reports/faz2", "reports/faz3")
    lock = json.loads(kilit.LOCK.read_text(encoding="utf-8"))["dosyalar"]
    expected = {n: h for n, h in lock.items() if not n.startswith("data/")}
    assert len(expected) > len(kilit.FILES) and kilit.compare(expected, kilit.snapshot(ROOT, small)) == []


def test_ablation_loss_needs_size_and_consistency():
    def result(ap, runs):
        return {"genel": {"ap": ap}, "kosular": [{"kosu": str(i), "ap": a} for i, a in enumerate([*runs, None])]}
    ref = result(0.9, [0.9] * 9)
    assert faz4_p2.loss_against(ref, result(0.87, [0.8] * 8 + [0.9]))["kayip_sayilir"]
    assert not faz4_p2.loss_against(ref, result(0.87, [0.8] * 7 + [0.9] * 2))["kayip_sayilir"]  # tutarsız
    assert not faz4_p2.loss_against(ref, result(0.89, [0.8] * 9))["kayip_sayilir"]  # küçük


def test_ablation_decision_is_cumulative_and_ordered():
    names = [n for n in faz4_p2.EXCLUDE if n != "referans"]
    losses = {n: {"kayip_sayilir": n in ("periyodiklik", "yanit_boyutu+doh_suresi"), "ap_kaybi": 0, "kotulesen_kosu": 0} for n in names}
    decision = faz4_p2.decide(losses)
    assert [s["olculen"] for s in decision["adimlar"]] == ["periyodiklik", "yanit_boyutu", "yanit_boyutu+doh_suresi"]
    assert decision["cikarilan"] == ["yanit_boyutu"]


def test_ablation_removes_features_and_masks():
    from exfilgraph.analysis import FEATURES
    from test_faz2_model import table as features
    t = pd.concat([features(r) for r in ("a", "b")], ignore_index=True)
    for gone in faz4_p2.EXCLUDE.values():
        assert set(gone) <= set(FEATURES)
        assert not set(gone) & {n.removesuffix("__dolu") for n in dataset.Encoder.fit(t, "session", gone).names()}
    t = t.assign(ch_doh=np.arange(len(t)) % 2)
    masked = faz4_p2.without_doh_duration(t)
    assert masked.loc[t.ch_doh == 1, "session_dur_mean"].isna().all()
    pd.testing.assert_frame_equal(masked[t.ch_doh == 0], t[t.ch_doh == 0])


def edges(rows):
    """(pencere, oturum, doh, paket, boyut ort., boyut std.)"""
    t = pd.DataFrame(rows, columns=["w", "key", "ch_doh", "pkts_up", "size_up_mean", "size_up_std"])
    return t.assign(run="v2_train_01", src_ip="h", dst_ip="d", pkts_down=0, size_down_mean=np.nan, size_down_std=np.nan,
                    bytes_up=t.pkts_up * t.size_up_mean, bytes_down=100.0, n_bursts=2)


def test_pooled_features_match_raw_packets_and_ignore_the_future():
    t = edges([(0, "a", 0, 2, 10, 0), (0, "b", 0, 2, 30, 0), (1, "a", 0, 4, 50, 0), (13, "c", 0, 1, 7, 0)])
    got = birikim.add_features(t)
    np.testing.assert_allclose(got.cum_size_up_mean, [20, 20, 35, 7])  # 13. pencere ilk ikisini görmez
    np.testing.assert_allclose(got.cum_size_up_std[2], np.std([10, 10, 30, 30, 50, 50, 50, 50]))
    np.testing.assert_allclose(got.cum_uplink_ratio[0], 80 / 280)
    assert got.cum_size_down_mean.isna().all() and got.burst_pkts_up.tolist() == [1, 1, 2, 0.5]
    columns = list(birikim.POOLED)
    pd.testing.assert_frame_equal(birikim.add_features(t[t.w == 0])[columns], got.loc[:1, columns])


def test_score_accumulation_by_hand():
    t = edges([(0, "a", 0, 1, 1, 0), (1, "a", 0, 1, 1, 0), (1, "x", 1, 1, 1, 0), (2, "b", 0, 1, 1, 0), (13, "b", 0, 1, 1, 0)])
    s = np.array([4.0, 2.0, 99.0, 0.0, 8.0])
    # 2. pencere: geçmiş ortalaması 3, ağırlık 0,5·2/3; DoH kenarı ne değişir ne geçmişe girer; 13. pencere yalnızca 2.yi görür.
    np.testing.assert_allclose(birikim.accumulate(t, s, 0.5), [4, 2 * 0.75 + 4 * 0.25, 99, 1, 8 * 0.75])
    np.testing.assert_array_equal(birikim.accumulate(t, s, 0.0), s)
    mixed = np.array([3, 1, 4, 0, 2])
    np.testing.assert_allclose(birikim.accumulate(t.iloc[mixed].reset_index(drop=True), s[mixed], 0.5), birikim.accumulate(t, s, 0.5)[mixed])


def test_p3_criteria():
    def result(tls, fp=12, events=("a",), first=0):
        names = {"a", "b", faz4_p3.MISSED}
        return {"genel": {"fp": fp, "turler": {"exfil_tls": {"yakalanan": tls}}, "olaylar": {n: {"yakalanan": int(n in events)} for n in names}},
                "ilk_alarm": {k: {"ilk_pencerede": first} for k in ("exfil_tls", "exfil_quic")}}
    base = {s: result(5) for s in range(3)}

    def verdict(*seeds):
        return faz4_p3.judge(base, dict(enumerate(seeds)))
    assert verdict(*[result(6, first=3)] * 3)["ek_olcut"] and verdict(*[result(6, first=3)] * 3)["ilk_pencere_olcutu"]
    assert not verdict(result(6), result(6), result(5))["ek_olcut"]  # bir tohumda artış yok
    assert verdict(result(5), result(5), result(5, events=("a", faz4_p3.MISSED)))["ek_olcut"]
    assert not verdict(result(6), result(6), result(6, fp=13))["ek_olcut"]
    assert not verdict(result(6), result(6), result(6, events=("b",)))["ek_olcut"]  # sayı aynı, olay kaybı var


def test_snapshots_equal_a_model_trained_to_that_epoch():
    from exfilgraph.model import score
    from test_faz2_model import table as features
    t = pd.concat([features(r) for r in ("a", "b")], ignore_index=True).sort_values(["run", "w", "src_ip", "dst_ip"], ignore_index=True)
    encoder = dataset.Encoder.fit(t, "pair")
    graphs, dims = faz4_p1.graphs_of(t, encoder), {k: len(encoder.names(k)) for k in ("edge", "host", "dst")}
    seen = faz4_p4.train_at(graphs, dims, 0, (2, 4), graphs, False, False)
    for epoch in (2, 4):  # ara skor almak eğitimi değiştirmemeli
        np.testing.assert_array_equal(seen[epoch], score(faz4_p1.fit_fixed(graphs, dims, 0, epoch), graphs))
    assert not np.allclose(seen[4], faz4_p4.train_at(graphs, dims, 0, (4,), graphs, True, True)[4])


def test_p4_needs_both_graph_gain_and_beating_the_reference():
    def result(ap, better):
        return {"genel": {"ap": ap}, "kosular": [{"kosu": str(i), "ap": 0.6 if i < better else 0.4} for i in range(9)] + [{"kosu": "bos", "ap": None}]}

    def verdict(ap, better):
        twins = {a: {"genel": {"ap": 0.5}, "kosular": [{"kosu": str(i), "ap": 0.5} for i in range(9)] + [{"kosu": "bos", "ap": None}]} for a in faz4_p4.ARMS}
        return faz4_p4.judge(twins | {"graf": result(ap, better)}, [0.95, 0.96])
    assert verdict(0.97, 8)["gecen_graf_kollari"] == ["graf"] and verdict(0.97, 8)["karar"] == "GNN sürer"
    assert verdict(0.97, 7)["karar"] == verdict(0.955, 9)["karar"] == "GNN kapanır"


def test_evidence_rebuilds_the_accumulated_score():
    t = edges([(0, "a", 0, 1, 1, 0), (0, "b", 0, 1, 1, 0), (1, "a", 0, 1, 1, 0), (1, "x", 1, 1, 1, 0), (2, "b", 0, 1, 1, 0), (13, "b", 0, 1, 1, 0)])
    raw = np.array([4.0, 5.0, 2.0, 99.0, 0.0, 8.0])
    found = evidence(t, raw, range(len(t)), 0.75)
    np.testing.assert_allclose([raw[r] @ w for r, w in found.values()], birikim.accumulate(t, raw, 0.75))
    assert found[4][0].tolist() == [4, 1, 2] and found[3][0].tolist() == [3]  # pencerenin en yüksek skoru; DoH geçmişsiz


def test_frozen_files_are_unchanged_and_load():
    recorded = json.loads((faz4.OUT / "p6_ozetler.json").read_text(encoding="utf-8"))
    assert len(recorded["model"]) == 4 and all(kilit.digest(ROOT / n) == h for n, h in recorded["model"].items())
    model, summary = FrozenModel.load(faz4.OUT), json.loads((faz4.OUT / "p6_karar.json").read_text(encoding="utf-8"))
    assert (model.alpha, model.threshold, model.encoder.names()) == (summary["alfa"], summary["esik"], summary["ozellik"])
    assert summary["kosular"] == list(faz4.DEV_RUNS)
    assert not {"periodicity", "long_periodicity", *dataset.DURATION} & set(model.encoder.selection.features)


def test_fidelity_finds_the_feature_the_model_uses():
    """Yalnızca `a`ya bakan bir model: ilk sıradaki birimi silmek skoru sıfırlar, rastgele silmek ortalamada daha az."""
    class Model:
        threshold = 1.0

        @staticmethod
        def margin(x):
            return 3.0 * x[:, 0] + 2.0 * x[:, 1]
    names = ["a", "a__dolu", *[f"n{i}" for i in range(12)]]
    units = faz4_p5.units_of(names)
    assert units["a"] == [0, 1]
    x = np.zeros((9, len(names)))
    x[0, :2] = 1  # medyan her sütunda 0
    push = pd.DataFrame([[5.0] + [0.0] * 12], index=[0], columns=list(units))
    got, overall = faz4_p5.fidelity(Model, x, {0: (np.array([0]), np.array([1.0]))}, push, units, 200)
    r = got.iloc[0]
    assert (r.skor, r.ilk1, r.ilk5, r.yalniz_ilk5_skor, r.rastgele_kalanlardan) == (5, 5, 5, 5, 0) and overall[0] == "a"
    assert abs(r.rastgele5 - 5 * 5 / 13) < 0.6 and r.sondu_ilk5 == 1


def test_fidelity_criterion():
    def verdict(tls):
        gaps = {"exfil_tls": tls, "exfil_quic": 2.0, "exfil_doh": 2.0}
        return faz4_p5.judge(pd.DataFrame([(f"r{i}", k, g, 0.0) for i in range(5) for k, g in gaps.items()], columns=["run", "label_raw", "ilk5", "rastgele5"]))
    assert verdict(1.0)["olcut_saglandi"] and not verdict(-0.1)["olcut_saglandi"]


def test_soc_text_covers_every_feature_and_never_reads_the_label():
    from exfilgraph.analysis import FEATURES
    assert set(soc.PHRASES) == set(FEATURES)
    row = pd.Series({f: 0.5 for f in FEATURES} | {"w": 0, "src_ip": "10.0.0.1", "dst_ip": "203.0.113.9", "bytes_up": 1234567.0, "ch_tls": 1.0, "ch_doh": 0.0,
                                                 "ch_quic": 0.0, "ch_other": 0.0, "size_up_std": np.nan})
    usual = soc.typical(pd.DataFrame([row]))
    text = soc.summary(row, pd.Series({"bytes_up": 1.5, "size_up_std": 0.5}), usual, 2.0, 0.8, 300, 2, 0.5)  # `y` ve `label_raw` satırda yok
    assert "01.01.1970 00:00-00:05 UTC: 10.0.0.1 cihazı 203.0.113.9 hedefine TLS üzerinden 1,2 MB gönderdi" in text
    assert "ölçülemedi (katkı +0,50)" in text and "2 önceki penceresi" in text and "%50" in text
    assert [soc.number(v) for v in (0, 0.1234, 12.34, 1234.5, 3.0)] == ["0", "0,123", "12,3", "1.234", "3"]


def test_p7_seeds_are_new_and_the_pool_is_isolated():
    p7 = json.loads(faz4_p7.POOL.read_text(encoding="utf-8"))
    assert (p7["ad"], p7["senaryo"], p7["sure_s"], len(p7["kosular"])) == ("havuz_v2_p7", "v2", 3600, 24)
    assert {r["bolme"] for r in p7["kosular"]} == {"dogrulama"} and all(r["sizinti"] for r in p7["kosular"])
    others = [r for f in (ROOT / "configs").glob("*.json") if f != faz4_p7.POOL for r in json.loads(f.read_text(encoding="utf-8")).get("kosular", ())]
    for field in ("ad", "tohum"):
        mine = {r[field] for r in p7["kosular"]}
        assert len(mine) == 24 and not mine & {r[field] for r in others}


def test_p7_refuses_an_incomplete_pool(tmp_path):
    conf = {"ad": "x", "sure_s": 3600, "kosular": [{"ad": "a", "tohum": 1}, {"ad": "b", "tohum": 2}]}
    (tmp_path / "a").mkdir()
    (tmp_path / "a/ozet.json").write_text("{}")
    with pytest.raises(SystemExit, match="b"):
        faz4_p7.finished(conf, tmp_path)


def test_p7_targets():
    def verdict(events, fp, neg=27600):
        return faz4_p7.targets(events, 72, fp, neg)
    assert verdict(72, 6) == {"olay_recall": "kanıtlandı", "fpr": "kanıtlandı"}
    assert verdict(71, 7) == verdict(69, 13) == {"olay_recall": "nokta tahmini hedefte, kanıtlanmadı", "fpr": "nokta tahmini hedefte, kanıtlanmadı"}
    assert verdict(68, 14) == {"olay_recall": "tutmadı", "fpr": "tutmadı"}

from pathlib import Path

from exfilgraph.graph import DST_FEATURES, EDGE_FEATURES, HOST_FEATURES


def test_every_feature_is_documented():
    doc = (Path(__file__).parents[1] / "docs/02_graf_ozellik_sozlugu.md").read_text(encoding="utf-8")
    assert [f for f in EDGE_FEATURES + HOST_FEATURES + DST_FEATURES if f"`{f}`" not in doc] == []

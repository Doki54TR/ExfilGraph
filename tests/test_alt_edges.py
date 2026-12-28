import numpy as np
import pandas as pd
import pytest
from exfilgraph.alt_edges import build_level_graphs, dilution, load_flows
from exfilgraph.graph import EDGE_FEATURES, build_graphs, to_heterodata
from exfilgraph.labels import label_sim_flows
from test_dogrulama import run_dir  # noqa: F401  (fixture)
from test_oturum import HOST, RESOLVER, run  # noqa: F401  (fixture)

DOH_EDGE = ("host", HOST), ("dst", RESOLVER)


@pytest.fixture
def flows(run):  # noqa: F811
    path, raw, _ = run
    return label_sim_flows(raw, path)


def test_pair_level_equals_phase1_graph(flows):
    for a, b in zip(build_graphs(flows, 300), build_level_graphs(flows, 300, "pair"), strict=True):
        assert a.number_of_edges() == b.number_of_edges()
        for u, v, d in a.edges(data=True):
            np.testing.assert_equal(d, b.edges[u, v, ""])


def test_only_session_level_separates_tunnel_from_legitimate_doh(flows):
    """Tünel ile meşru DoH aynı kanalı kullanır: kanal düzeyi seyrelmeyi çözmez."""
    labels = {level: sorted(d["y"] for d in build_level_graphs(flows, 300, level)[0].get_edge_data(*DOH_EDGE).values())
              for level in ("pair", "channel", "session")}
    assert labels == {"pair": [1], "channel": [1], "session": [0, 1, 1]}
    mixed = {level: d["karisik"] for level, d in dilution(flows, 300).items()}
    assert mixed["channel"] >= 1 and mixed["session"] == 0


def test_channel_level_separates_protocols(flows):
    edges = build_level_graphs(flows, 300, "channel")[0].get_edge_data(("host", HOST), ("dst", "203.0.113.40"))
    assert set(edges) == {"tls", "quic"}


@pytest.mark.parametrize("level", ["channel", "session"])
def test_no_bytes_lost_and_nodes_unchanged(flows, level):
    for a, b in zip(build_graphs(flows, 300), build_level_graphs(flows, 300, level), strict=True):
        for n in ("bytes_up", "bytes_down", "pkts_up", "n_sessions"):
            assert sum(d[n] for *_, d in a.edges(data=True)) == sum(d[n] for *_, d in b.edges(data=True))
        for node, attrs in a.nodes(data=True):
            np.testing.assert_equal(attrs, b.nodes[node])


def test_session_graph_converts_to_pyg_without_identity_features(flows):
    graph = build_level_graphs(flows, 300, "session")[0]
    data = to_heterodata(graph)
    assert data.validate()
    edges = data["host", "sends_to", "dst"]
    assert edges.edge_attr.shape == (graph.number_of_edges(), 2 * len(EDGE_FEATURES))


def test_load_flows_rereads_pcap_for_other_slice_lengths(run_dir, flows):  # noqa: F811
    conf = (run_dir / "senaryo.json").read_text()
    (run_dir / "senaryo.json").write_text(conf.replace("{", '{"sure_s": 3600, ', 1))
    flows.to_parquet(run_dir / "akislar.parquet")
    stored, fine = load_flows(run_dir), load_flows(run_dir, 5)
    pd.testing.assert_series_equal(stored["session"], flows["session"])
    assert len(fine) > len(stored) and fine.bytes_up.sum() == stored.bytes_up.sum()

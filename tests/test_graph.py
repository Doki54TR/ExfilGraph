import numpy as np
import pandas as pd
import pytest
from exfilgraph.graph import DST_FEATURES, EDGE_FEATURES, HOST_FEATURES, build_graphs, periodicity, to_heterodata


def flow(t, src, dst, up, down, port=1000, target=0, bursts=None):
    return dict(session=f"{src}:{port}>{dst}", ts_start=t, ts_end=t + 5, src_ip=src, dst_ip=dst, src_port=port, dst_port=443, proto=6,
                channel="tls", bytes_up=up, bytes_down=down, pkts_up=2, pkts_down=2, size_up_mean=up / 2,
                size_up_std=0.0, size_down_mean=down / 2, size_down_std=0.0, iat_mean=1.0, iat_std=0.5,
                bursts=bursts or [t], target=target)


@pytest.fixture
def flows():
    return pd.DataFrame([
        flow(0, "h1", "web", 100, 900), flow(1, "h2", "web", 100, 900),
        flow(10, "h1", "evil", 900, 100, 1001, 1), flow(11, "h1", "web", 100, 900, 1002),
        flow(20, "h1", "evil", 900, 100, 1001, 1),
    ])


def test_edge_and_node_values(flows):
    g0, g1, g2 = build_graphs(flows, 10)
    web = ("dst", "web")
    assert g0.nodes[web]["in_degree"] == 2 and g0.nodes[web]["top_host_share"] == 0.5
    evil = g1.edges[("host", "h1"), ("dst", "evil")]
    assert evil["uplink_ratio"] == 0.9 and evil["is_new_edge"] == 1 and evil["y"] == 1
    assert g1.edges[("host", "h1"), web]["is_new_edge"] == 0
    assert g1.nodes[("host", "h1")]["up_vs_history"] == pytest.approx(np.log2(1001 / 101))
    later = g2.edges[("host", "h1"), ("dst", "evil")]
    assert (later["edge_age"], later["hist_bytes_up"], later["hist_presence"]) == (1, 900, 0.5)


def test_features_do_not_see_the_future(flows):
    full, cut = build_graphs(flows, 10)[:2], build_graphs(flows[flows.ts_start < 20], 10)
    for a, b in zip(full, cut, strict=True):
        for u, v, d in a.edges(data=True):
            np.testing.assert_equal(d, b.edges[u, v])
        for n, d in a.nodes(data=True):
            np.testing.assert_equal(d, b.nodes[n])


def test_unknown_target_is_not_negative(flows):
    flows["target"] = flows["target"].astype(object)
    flows.loc[0, "target"] = None
    assert build_graphs(flows, 10)[0].edges[("host", "h1"), ("dst", "web")]["y"] is None


def test_periodicity():
    assert periodicity([0, 10, 20, 30, 40]) == 1
    assert np.isnan(periodicity([0, 1, 2]))
    rng = np.random.default_rng(0)
    assert periodicity(list(np.cumsum(rng.exponential(10, 5000)))) < 0.1


def test_heterodata_has_values_and_masks(flows):
    data = to_heterodata(build_graphs(flows, 10)[1])
    assert data.validate()
    assert data["host"].x.shape == (1, 2 * len(HOST_FEATURES))
    assert data["dst"].x.shape == (2, 2 * len(DST_FEATURES))
    assert data["host", "sends_to", "dst"].edge_attr.shape == (2, 2 * len(EDGE_FEATURES))
    assert not data["host", "sends_to", "dst"].edge_attr.isnan().any()

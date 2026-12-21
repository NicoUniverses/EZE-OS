"""Zephyr graphs of D-Wave Advantage2 and the minor-embedding checker (0.4.12).

Reference: dwave-graphs 1.3.0, ``dwave.graphs.zephyr_graph(m, t)`` (graphs.py line 30). The
SHA-256 digests below are of the sorted edge list "a,b;a,b;..." that dwave-graphs 1.3.0 builds
(computed 2026-12-21); zephyr_graph(12, 4) has 4800 nodes and 45864 edges.
D-Wave solver properties (read 2026-12-21): Advantage2_system1, Zephyr "Z12", 4547 qubits and
40938 couplers after the 2026-12-11 change.
"""
import hashlib

import pytest

from ezeos import zephyr as Z
from ezeos.annealing import QUBO
from ezeos.cli import main

DWAVE_GRAPHS_SHA256 = {
    (1, 1): "5f00487d12ae922548299ba896c8293d56bb4fdb1394cb28b967ad324c92e0ff",
    (2, 2): "9c86e466765f80f24dfe1f5fb23bac17cbd1940aa1751553d47ab3fde581e28f",
    (3, 4): "f14baa6b915ef6b90855071fadca99ebc9852623c964d578a3c924b47c11f37b",
    (12, 4): "279f23b98669aa0cab843776b11ead5a909dbc3c0f6cfe56e591fa50d94fd150",
}


def _digest(edges):
    return hashlib.sha256(";".join(f"{a},{b}" for a, b in edges).encode()).hexdigest()


@pytest.mark.parametrize("m,t", sorted(DWAVE_GRAPHS_SHA256))
def test_edges_equal_dwave_graphs(m, t):
    assert _digest(Z.zephyr_edges(m, t)) == DWAVE_GRAPHS_SHA256[(m, t)]


def test_advantage2_lattice_counts_and_degree():
    edges = Z.zephyr_edges(12, 4)
    assert (Z.node_count(12, 4), len(edges)) == (4800, 45864)
    deg = Z.degrees(edges)
    assert len(deg) == 4800 and max(deg.values()) == 20          # "degree (20)"
    assert Z.node_count(3, 4) == 336                             # "Z_3 is a graph with 336 nodes"


@pytest.mark.parametrize("m,t", [(1, 1), (1, 3), (2, 2), (2, 4), (4, 3)])
def test_closed_forms_match_the_construction(m, t):
    edges = Z.zephyr_edges(m, t)
    assert len(edges) == Z.edge_count(m, t)
    assert {q for e in edges for q in e} == set(range(Z.node_count(m, t)))
    assert all(a < b for a, b in edges)


def test_linear_index_roundtrip_and_bounds():
    for q in range(Z.node_count(3, 2)):
        assert Z.linear_index(*Z.zephyr_index(q, 3, 2), 3, 2) == q
    assert Z.linear_index(0, 0, 0, 0, 0, 12) == 0
    assert Z.linear_index(1, 24, 3, 1, 11, 12) == 4799
    with pytest.raises(ValueError):
        Z.linear_index(0, 25, 0, 0, 0, 12)
    with pytest.raises(ValueError):
        Z.zephyr_index(4800, 12)
    with pytest.raises(ValueError):
        Z.zephyr_edges(0, 4)


def test_published_working_graphs():
    s1 = Z.SOLVERS["Advantage2_system1"]
    assert (s1.m, s1.t, s1.working_qubits, s1.working_couplers) == (12, 4, 4547, 40938)
    assert s1.last_change == "2026-12-11"
    assert (s1.ideal_qubits(), s1.ideal_couplers()) == (4800, 45864)
    assert round(s1.qubit_yield(), 4) == 0.9473
    s4 = Z.SOLVERS["Advantage2_system4"]
    assert (s4.ideal_qubits(), s4.working_qubits, s4.working_couplers) == (1248, 1198, 10463)
    for s in Z.SOLVERS.values():
        assert s.working_qubits <= s.ideal_qubits() and s.working_couplers <= s.ideal_couplers()


def test_verify_embedding_accepts_a_valid_minor():
    target = Z.zephyr_edges(2, 2)
    adj = {}
    for a, b in target:
        adj.setdefault(a, set()).add(b)
        adj.setdefault(b, set()).add(a)
    # Zephyr has triangles (odd coupler + two internal couplers), so a 3-variable QUBO embeds 1:1
    a, b = next((a, b) for a, b in target if adj[a] & adj[b])
    c = min(adj[a] & adj[b])
    triangle = QUBO().add(0, 1, 1.0).add(1, 2, 1.0).add(0, 2, 1.0)
    assert Z.verify_embedding({0: [a], 1: [b], 2: [c]}, triangle.quadratic, target) == []
    # a chain of two qubits reaches a neighbour that only its second qubit touches
    x = min(adj[b] - adj[a] - {a})
    assert Z.verify_embedding({0: [a, b], 1: [x]}, [(0, 1)], target) == []
    assert Z.verify_embedding({0: [a], 1: [x]}, [(0, 1)], target) == [
        "edge (0, 1): no coupler between the two chains"]


def test_verify_embedding_reports_each_kind_of_problem():
    target = [(0, 1), (1, 2), (2, 3)]
    assert Z.verify_embedding({0: [0, 1], 1: [2, 3]}, [(0, 1)], target) == []
    assert Z.verify_embedding({0: [0, 2], 1: [3]}, [], target) == ["variable 0: chain [0, 2] is not connected"]
    assert Z.verify_embedding({0: [0, 1], 1: [1]}, [], target) == ["qubit 1 is shared by variables 0 and 1"]
    assert Z.verify_embedding({0: []}, [], target) == ["variable 0: empty chain"]
    assert Z.verify_embedding({0: [9]}, [], target) == ["variable 0: qubit 9 is not in the target graph"]
    assert Z.verify_embedding({0: [0], 1: [3]}, [(0, 1)], target) == [
        "edge (0, 1): no coupler between the two chains"]
    assert Z.verify_embedding({0: [0]}, [(0, 5)], target) == ["edge (0, 5): variable without a chain"]


def test_cli_zephyr(capsys):
    assert main(["zephyr"]) == 0
    out = capsys.readouterr().out
    assert "Z(12, 4)" in out and "4547 qubits" in out and "45864 couplers" in out
    assert main(["zephyr", "Advantage_system9"]) == 1

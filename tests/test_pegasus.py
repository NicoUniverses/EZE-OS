"""Pegasus graphs of D-Wave Advantage (0.4.14).

Reference: dwave-graphs 1.3.0, ``dwave.graphs.pegasus_graph(m, fabric_only, offsets_index)``
(pegasus.py line 32). The SHA-256 digests are of the sorted edge list "a,b;a,b;..." that
dwave-graphs 1.3.0 builds (computed 2026-12-23); node lists were compared too, and the
linear index of every node of pegasus_graph(16, coordinates=True) matched.
D-Wave Per-QPU Solver Properties (read 2026-12-23): Advantage_system6, "P16", 5612 qubits and
40088 couplers; the only Pegasus solver listed.
"""
import hashlib

import pytest

from ezeos import pegasus as P
from ezeos import zephyr as Z
from ezeos.cli import main

# (m, fabric_only, offsets_index) -> (nodes, edges, sha256 of the edge list)
DWAVE_GRAPHS = {
    (2, True, 0): (40, 164, "03cd871d924cc331a8950aacb85e636cc4b0d8597a8b782cf7529afe6fe72746"),
    (3, True, 0): (128, 704, "b70c2ce7f196388ca80a900030a273bdf5599a11fe5037c1c16aff525fa01707"),
    (6, True, 0): (680, 4484, "d8a638771c3ea0f32de2e8812b36dcbb6024616f6f1338518d7e519650f7640c"),
    (16, True, 0): (5640, 40484, "c5f7b57eb3bda0b29c96bc31bb5a894418a7a31e614446ea3686292ab6690519"),
    (3, False, 0): (144, 720, "3eee9911a088eb6de9cc9aeb82cd7d0121c5306c04e4d3b15ffa0170cb23c5e7"),
    (16, False, 0): (5760, 40656, "291d207dead601cf7ab23b18f7380bddf4e5f4ebe86b011babb308d3186ba2ad"),
    (4, True, 5): (264, 1604, "31b884c8e42dc1653fff005d1e6f27a1f6acded8c697ce8cff3ac99990e8115c"),
    (4, True, 7): (216, 1548, "e27f69a5ec081cae13a0816a7145fa407097162d3ddcd7e62c45c146867c60a9"),
    (4, False, 3): (288, 1632, "0072dafd7c2688671d15466bd9b74988fa8fb634178ca65c4ec2ab4b58265b3e"),
}


def _digest(edges):
    return hashlib.sha256(";".join(f"{a},{b}" for a, b in edges).encode()).hexdigest()


@pytest.mark.parametrize("key", sorted(DWAVE_GRAPHS))
def test_edges_equal_dwave_graphs(key):
    nodes, n_edges, sha = DWAVE_GRAPHS[key]
    edges = P.pegasus_edges(*key)
    assert (len(P.pegasus_nodes(*key)), len(edges), _digest(edges)) == (nodes, n_edges, sha)
    # every node of the graph touches a coupler, and every coupler joins two of its nodes
    assert {q for e in edges for q in e} == set(P.pegasus_nodes(*key))


def test_advantage_lattice_degree_and_formulas():
    edges = P.pegasus_edges(16)
    deg = Z.degrees(edges)
    assert max(deg.values()) == 15                       # "The maximum degree of this graph is 15"
    for m in (2, 3, 5, 16):
        assert len(P.pegasus_nodes(m)) == P.node_count(m) == 24 * m * (m - 1) - 8 * (m - 1)
        assert len(P.pegasus_nodes(m, fabric_only=False)) == P.node_count(m, False) == 24 * m * (m - 1)
        # docstring bound for the full graph, default offsets: 12*(15*(m-1)^2 + m - 3)
        assert len(P.pegasus_edges(m, fabric_only=False)) == 12 * (15 * (m - 1) ** 2 + m - 3)


def test_fabric_is_the_largest_connected_component():
    m = 4
    full = P.pegasus_edges(m, fabric_only=False)
    adj = {}
    for a, b in full:
        adj.setdefault(a, set()).add(b)
        adj.setdefault(b, set()).add(a)
    fabric = set(P.pegasus_nodes(m))
    start = next(iter(fabric))
    seen, stack = {start}, [start]
    while stack:
        for nb in adj[stack.pop()]:
            if nb not in seen:
                seen.add(nb)
                stack.append(nb)
    assert seen == fabric
    # what fabric_only drops is 8(m-1) qubits outside that component
    assert len(set(adj) - fabric) == 8 * (m - 1)


def test_linear_index_roundtrip_and_bounds():
    for q in range(24 * 3 * 2):
        assert P.linear_index(*P.pegasus_index(q, 3), 3) == q
    assert P.linear_index(0, 0, 0, 0, 16) == 0
    assert P.linear_index(1, 15, 11, 14, 16) == 5759
    with pytest.raises(ValueError):
        P.linear_index(0, 0, 12, 0, 16)
    with pytest.raises(ValueError):
        P.pegasus_index(5760, 16)
    with pytest.raises(ValueError):
        P.pegasus_edges(1)
    with pytest.raises(ValueError):
        P.pegasus_edges(3, offsets_index=8)


def test_published_working_graph_of_advantage_system6():
    s = P.SOLVERS["Advantage_system6"]
    assert (s.m, s.working_qubits, s.working_couplers) == (16, 5612, 40088)
    assert (s.ideal_qubits(), s.ideal_couplers()) == (5640, 40484)
    assert s.changes[0] == ("2026-05-27", "Advantage_system6", "Name change")
    assert s.known_removed_qubits() == [104, 119, 727, 742]
    # the qubits named as removed are real fabric qubits of P16
    assert set(s.known_removed_qubits()) <= set(P.pegasus_nodes(16))


def test_verify_embedding_on_pegasus():
    target = P.pegasus_edges(2)
    adj = {}
    for a, b in target:
        adj.setdefault(a, set()).add(b)
        adj.setdefault(b, set()).add(a)
    # an odd coupler and a shared internal neighbour form a triangle: 3 variables embed 1:1
    a, b = next((a, b) for a, b in target if adj[a] & adj[b])
    c = min(adj[a] & adj[b])
    assert Z.verify_embedding({0: [a], 1: [b], 2: [c]}, [(0, 1), (1, 2), (0, 2)], target) == []
    # qubit 104 is gone on Advantage_system6: a chain through it is rejected on the working graph
    working = [(x, y) for x, y in P.pegasus_edges(16) if 104 not in (x, y)]
    nb = min(n for x, y in P.pegasus_edges(16) if 104 in (x, y) for n in (x, y) if n != 104)
    assert Z.verify_embedding({0: [104], 1: [nb]}, [(0, 1)], working)[0] == (
        "variable 0: qubit 104 is not in the target graph")


def test_cli_pegasus(capsys):
    assert main(["pegasus"]) == 0
    out = capsys.readouterr().out
    assert "P(16)" in out and "5612 qubits" in out and "40484 couplers" in out
    assert "104, 119, 727, 742" in out and "of 28 missing" in out
    assert main(["pegasus", "Advantage_system9"]) == 1

"""IQM Radiance 54 on the coupling map of IQM's 54-qubit Aphrodite architecture.

References:
- iqm-client 37.1.1 (PyPI), iqm/qiskit_iqm/fake_backends/fake_aphrodite.py (read 2026-12-12):
  ``IQMFakeAphrodite``, 54 qubits QB1..QB54, 90 pairs in ``connectivity``, natives PRX + CZ.
- IQM Radiance page (iqm.tech/products/iqm-radiance/): 54 qubits on a square lattice with tunable
  couplers, median CZ 99.5 %. That Radiance 54 uses the Aphrodite layout is an inference.
"""
import random
from collections import Counter

import pytest

from ezeos import devices as D
from ezeos import gates as G
from ezeos.circuit import Circuit
from ezeos.simulator import circuit_unitary
from ezeos.transpile import Layout, transpile

# connectivity of IQMFakeAphrodite as IQM writes it (1-based), in IQM's order
APHRODITE_QB = [
    (1, 2), (1, 5), (2, 6), (3, 4), (3, 9), (4, 5), (4, 10), (5, 6), (5, 11), (6, 7),
    (6, 12), (7, 13), (8, 9), (8, 16), (9, 10), (9, 17), (10, 11), (10, 18), (11, 12), (11, 19),
    (12, 13), (12, 20), (13, 14), (13, 21), (14, 22), (15, 16), (15, 23), (16, 17), (16, 24), (17, 18),
    (17, 25), (18, 19), (18, 26), (19, 20), (19, 27), (20, 21), (20, 28), (21, 22), (21, 29), (22, 30),
    (23, 24), (24, 25), (24, 32), (25, 26), (25, 33), (26, 27), (26, 34), (27, 28), (27, 35), (28, 29),
    (28, 36), (29, 30), (29, 37), (30, 31), (30, 38), (31, 39), (32, 33), (32, 40), (33, 34), (33, 41),
    (34, 35), (34, 42), (35, 36), (35, 43), (36, 37), (36, 44), (37, 38), (37, 45), (38, 39), (38, 46),
    (40, 41), (41, 42), (41, 47), (42, 43), (42, 48), (43, 44), (43, 49), (44, 45), (44, 50), (45, 46),
    (45, 51), (47, 48), (48, 49), (48, 52), (49, 50), (49, 53), (50, 51), (50, 54), (52, 53), (53, 54),
]
APHRODITE = [(a - 1, b - 1) for a, b in APHRODITE_QB]


def _adjacency(edges, n):
    adj = {q: set() for q in range(n)}
    for a, b in edges:
        adj[a].add(b)
        adj[b].add(a)
    return adj


def _lattice_positions(edges, n):
    """Place each qubit on a square lattice from IQM's numbering: consecutive QB numbers sit side by
    side in a row, any other coupler goes to the next row. Fails if two qubits land on one site or an
    edge is not a unit step."""
    adj = _adjacency(edges, n)
    pos = {0: (0, 0)}
    todo = [0]
    while todo:
        q = todo.pop()
        x, y = pos[q]
        for nxt in adj[q]:
            step = 1 if nxt > q else -1
            p = (x + step, y) if abs(nxt - q) == 1 else (x, y + step)
            if nxt in pos:
                assert pos[nxt] == p, (q, nxt)
            else:
                pos[nxt] = p
                todo.append(nxt)
    assert len(pos) == n                                   # connected
    assert len(set(pos.values())) == n                     # one qubit per lattice site
    return pos


def test_iqm_pairs_normalises_and_keeps_order():
    assert D.iqm_pairs([(2, 1), (1, 3)]) == [(0, 1), (0, 2)]


@pytest.mark.parametrize("pairs", [[(1, 1)], [(0, 2)], [(1, 2), (2, 1)]])
def test_iqm_pairs_rejects_bad_pairs(pairs):
    with pytest.raises(ValueError):
        D.iqm_pairs(pairs)


def test_aphrodite_matches_iqm_fake_backend():
    edges = D.iqm_aphrodite()
    assert edges == APHRODITE
    assert len(edges) == 90 and len(set(edges)) == 90
    assert {q for e in edges for q in e} == set(range(54))


def test_aphrodite_against_iqm_client_when_installed():
    fake = pytest.importorskip("iqm.qiskit_iqm.fake_backends.fake_aphrodite")
    backend = fake.IQMFakeAphrodite()
    cmap = {tuple(sorted(e)) for e in backend.coupling_map.get_edges()}
    assert cmap == set(APHRODITE)


def test_aphrodite_degrees_and_old_grid():
    deg = Counter()
    for a, b in D.iqm_aphrodite():
        deg[a] += 1
        deg[b] += 1
    assert Counter(deg.values()) == {2: 16, 3: 4, 4: 34}
    assert sum(deg.values()) == 180
    assert D.grid_couplers(6, 9) == 93                     # the old 6x9 assumption had 3 pairs too many


def test_aphrodite_is_a_full_cut_square_lattice():
    edges = D.iqm_aphrodite()
    pos = _lattice_positions(edges, 54)
    site = {p: q for q, p in pos.items()}
    # every pair of neighbouring occupied sites is a coupler: the lattice is cut, never thinned
    lattice = {tuple(sorted((q, site[(x + dx, y + dy)])))
               for (x, y), q in site.items()
               for dx, dy in ((1, 0), (0, 1)) if (x + dx, y + dy) in site}
    assert lattice == set(edges)
    rows = Counter(y for _, y in pos.values())
    assert [rows[y] for y in sorted(rows)] == [2, 5, 7, 8, 9, 8, 7, 5, 3]


def test_garnet_embeds_in_a_square_lattice_too():
    pos = _lattice_positions(D.iqm_garnet(), 20)
    rows = Counter(y for _, y in pos.values())
    assert sum(rows.values()) == 20 and max(rows.values()) <= 5


def test_radiance_54_uses_aphrodite():
    dev = D.get("iqm_radiance_54")
    assert dev.coupling_map() == APHRODITE
    assert "inference" in dev.notes and "Aphrodite" in dev.notes
    assert dev.native_gates == D.IQM_NATIVE
    assert dev.fidelity_2q == pytest.approx(0.995)
    assert dev.gate_time_2q_ns is None                     # the fake's CZ 120 ns is not an IQM figure
    assert D.get("radiance") is dev


@pytest.mark.parametrize("seed", [7, 8])
def test_radiance_54_transpile_on_a_square_preserves_exact_unitary(seed):
    rng = random.Random(seed)
    circ = Circuit(4)
    for _ in range(5):
        a = rng.randrange(4)
        b = (a + rng.choice([1, 3])) % 4                   # neighbours around the plaquette
        circ.u(rng.uniform(-3, 3), rng.uniform(-3, 3), rng.uniform(-3, 3), a)
        circ.cx(a, b)
    # physical plaquette QB18 - QB19 - QB27 - QB26 (17 - 18 - 26 - 25)
    square = [17, 18, 26, 25]
    native, rep = transpile(circ, D.get("iqm_radiance_54"), layout=Layout(square))
    assert rep.swaps_inserted == 0
    assert {i.name for i in native} <= set(D.IQM_NATIVE)
    phys = {p: k for k, p in enumerate(square)}
    red = Circuit(4)
    for ins in native:
        assert all(q in phys for q in ins.qubits)
        red.append(ins.name, [phys[q] for q in ins.qubits], ins.params)
    assert G.equal_up_to_phase(circuit_unitary(red), circuit_unitary(circ))


def test_radiance_54_routes_between_far_corners():
    dev = D.get("iqm_radiance_54")
    assert not dev.is_connected(0, 53)
    c = Circuit(54).h(0).cx(0, 53)
    native, rep = transpile(c, dev, layout=Layout(list(range(54))))
    assert rep.swaps_inserted > 0
    for ins in native:
        if len(ins.qubits) == 2:
            assert dev.is_connected(*ins.qubits)

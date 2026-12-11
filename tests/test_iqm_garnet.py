"""IQM Radiance 20 on the coupling map of IQM Garnet.

References:
- iqm-client 37.1.1 (PyPI), iqm/qiskit_iqm/fake_backends/fake_garnet.py (read 2026-12-11):
  ``IQMFakeGarnet``, 20 qubits QB1..QB20, two-qubit CZ errors for 30 pairs, natives PRX + CZ.
- IQM Radiance page (iqm.tech/products/iqm-radiance/), Radiance 20 FAQ: median CZ 99.51 % over
  30 pairs. That Radiance 20 uses the Garnet layout is an inference (EZE OS verifier, 2026-12-10).
"""
import random
from collections import Counter

import pytest

from ezeos import devices as D
from ezeos import gates as G
from ezeos.circuit import Circuit
from ezeos.simulator import circuit_unitary
from ezeos.transpile import Layout, transpile

# pairs of IQMFakeGarnet, 0-based (QB1 -> 0), low qubit first, in IQM's order
GARNET = [
    (0, 1), (0, 3), (1, 4), (2, 3), (2, 7), (3, 4), (3, 8), (4, 5), (4, 9), (5, 6),
    (5, 10), (6, 11), (7, 8), (7, 12), (8, 9), (8, 13), (9, 10), (9, 14), (10, 11), (10, 15),
    (11, 16), (12, 13), (13, 14), (13, 17), (14, 15), (14, 18), (15, 16), (15, 19), (17, 18), (18, 19),
]


def _degrees(edges, n):
    deg = Counter()
    for a, b in edges:
        deg[a] += 1
        deg[b] += 1
    return [deg[q] for q in range(n)]


def test_garnet_matches_iqm_fake_backend():
    edges = D.iqm_garnet()
    assert edges == GARNET
    assert len(set(edges)) == 30 and all(a < b for a, b in edges)


def test_garnet_against_iqm_client_when_installed():
    fake = pytest.importorskip("iqm.qiskit_iqm.fake_backends.fake_garnet")
    backend = fake.IQMFakeGarnet()
    cmap = {tuple(sorted(e)) for e in backend.coupling_map.get_edges()}
    assert cmap == set(GARNET)


def test_garnet_is_a_cut_square_lattice():
    deg = _degrees(D.iqm_garnet(), 20)
    assert max(deg) == 4 and min(deg) == 2           # no qubit with more than four neighbours
    assert Counter(deg) == {2: 8, 3: 4, 4: 8}
    assert sum(deg) == 60


def test_garnet_connected_and_bipartite():
    adj = {q: set() for q in range(20)}
    for a, b in D.iqm_garnet():
        adj[a].add(b)
        adj[b].add(a)
    colour = {0: 0}
    todo = [0]
    while todo:
        q = todo.pop()
        for nxt in adj[q]:
            if nxt not in colour:
                colour[nxt] = 1 - colour[q]
                todo.append(nxt)
            assert colour[nxt] != colour[q]            # a square lattice has no odd cycle
    assert len(colour) == 20


def test_radiance_20_uses_garnet_and_matches_faq_pair_count():
    dev = D.get("iqm_radiance_20")
    assert dev.coupling_map() == GARNET
    assert len(dev.coupling_map()) == 30                # "median CZ ... over 30 pairs" (IQM FAQ)
    assert D.grid_couplers(4, 5) == 31                  # the old 4x5 assumption had one pair too many
    assert "inference" in dev.notes
    assert dev.fidelity_2q == pytest.approx(0.9951)
    assert dev.native_gates == D.IQM_NATIVE


@pytest.mark.parametrize("seed", [41, 42])
def test_radiance_20_transpile_on_a_path_preserves_exact_unitary(seed):
    rng = random.Random(seed)
    circ = Circuit(3)
    for _ in range(4):
        a = rng.choice([0, 1])
        circ.u(rng.uniform(-3, 3), rng.uniform(-3, 3), rng.uniform(-3, 3), a)
        circ.cx(a, a + 1)
    # physical path QB3 - QB8 - QB13 (2 - 7 - 12)
    native, rep = transpile(circ, D.get("iqm_radiance_20"), layout=Layout([2, 7, 12]))
    assert rep.swaps_inserted == 0
    assert {i.name for i in native} <= set(D.IQM_NATIVE)
    phys = {2: 0, 7: 1, 12: 2}
    red = Circuit(3)
    for ins in native:
        red.append(ins.name, [phys[q] for q in ins.qubits], ins.params)
    assert G.equal_up_to_phase(circuit_unitary(red), circuit_unitary(circ))


def test_radiance_20_routes_between_unconnected_corners():
    dev = D.get("iqm_radiance_20")
    assert not dev.is_connected(0, 19)
    c = Circuit(20).h(0).cx(0, 19)
    native, rep = transpile(c, dev, layout=Layout(list(range(20))))
    assert rep.swaps_inserted > 0
    for ins in native:
        if len(ins.qubits) == 2:
            assert dev.is_connected(*ins.qubits)

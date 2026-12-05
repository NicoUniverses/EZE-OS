"""IBM Heron r2: the real heavy-hex coupling map.

References:
- IBM processor types guide (quantum.cloud.ibm.com/docs/en/guides/processor-types, read 2026-12-05):
  Heron r2 (July 2024) has "156 qubits in a heavy-hexagonal lattice"; Heron r3 (July 2025) is
  described only as manufacturing improvements to coherence and gate fidelity.
- qiskit-ibm-runtime 0.52.1 (PyPI), fake_provider/backends/fez/conf_fez.json: 156 qubits,
  processor_type Heron r2, basis gates cz, id, rz, sx, x, 176 undirected couplers. The
  marrakesh and kingston fake backends of the same release carry the identical map.
"""
import hashlib
import random
from collections import Counter

import pytest

from ezeos import devices as D
from ezeos import gates as G
from ezeos.circuit import Circuit
from ezeos.simulator import circuit_unitary
from ezeos.transpile import Layout, transpile

# sha256 of repr(sorted undirected edges of conf_fez.json), each edge a (low, high) tuple.
FEZ_SHA256 = "ffd22a167556315524cc2fed805d1e965ae0253ba72b3a24b0eb9297b69c0ce9"


def _undirected(edges):
    return sorted({tuple(sorted(e)) for e in edges})


def _degrees(edges, n):
    deg = Counter()
    for a, b in edges:
        deg[a] += 1
        deg[b] += 1
    return [deg[q] for q in range(n)]


def test_heron_r2_matches_ibm_fez_exactly():
    edges = _undirected(D.heron_r2())
    assert len(edges) == 176 == len(D.heron_r2())          # no duplicates
    assert hashlib.sha256(repr(edges).encode()).hexdigest() == FEZ_SHA256
    # a few couplers read directly from conf_fez.json
    for e in [(0, 1), (3, 16), (16, 23), (15, 19), (19, 35), (21, 36), (36, 41), (139, 155)]:
        assert e in edges
    assert (15, 20) not in edges                           # lines are not joined end to end


def test_heron_r2_against_qiskit_when_installed():
    fake = pytest.importorskip("qiskit_ibm_runtime.fake_provider")
    cmap = fake.FakeFez().configuration().coupling_map
    assert _undirected(cmap) == _undirected(D.heron_r2())


def test_heron_r2_is_heavy_hex():
    edges = D.heron_r2()
    deg = _degrees(edges, 156)
    assert max(deg) == 3 and min(deg) == 1
    # column 0 of every line is a dead end; column 15 ends a line, so a bridge there gives degree 2
    assert Counter(deg) == {1: 8, 2: 100, 3: 48}
    bridges = [q for r in range(7) for q in range(r * 20 + 16, r * 20 + 20)]
    assert all(deg[q] == 2 for q in bridges)               # each bridge joins two lines
    # heavy-hex: no two degree-3 qubits are adjacent
    assert not any(deg[a] == 3 and deg[b] == 3 for a, b in edges)


def test_heron_r2_connected():
    adj = {q: set() for q in range(156)}
    for a, b in D.heron_r2():
        adj[a].add(b)
        adj[b].add(a)
    seen, todo = {0}, [0]
    while todo:
        for nxt in adj[todo.pop()] - seen:
            seen.add(nxt)
            todo.append(nxt)
    assert len(seen) == 156


def test_heavy_hex_rows_small_and_errors():
    # 2 lines of 8 with bridges every 4: columns 3, 7 after line 0
    assert D.heavy_hex_rows(2, 8) == [
        (0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (5, 6), (6, 7),
        (3, 8), (8, 13), (7, 9), (9, 17),
        (10, 11), (11, 12), (12, 13), (13, 14), (14, 15), (15, 16), (16, 17),
    ]
    assert D.heavy_hex_rows(1, 5) == D.line(5)
    with pytest.raises(ValueError):
        D.heavy_hex_rows(0, 16)
    with pytest.raises(ValueError):
        D.heavy_hex_rows(3, 5)       # bridges at 0, 4 after even lines but only at 1 after odd ones


def test_catalog_heron_uses_real_map():
    dev = D.get("heron")
    assert dev.qubits == 156 and "r2" in dev.model
    assert _undirected(dev.coupling_map()) == _undirected(D.heron_r2())
    assert dev.native_gates == ("rz", "sx", "x", "cz")   # basis of conf_fez.json minus id
    assert dev.is_connected(3, 16) and dev.is_connected(16, 23)
    assert not dev.is_connected(3, 23)


@pytest.mark.parametrize("seed", [31, 32])
def test_heron_transpile_across_a_bridge_preserves_exact_unitary(seed):
    rng = random.Random(seed)
    circ = Circuit(3)
    for _ in range(4):
        a = rng.choice([0, 1])
        circ.u(rng.uniform(-3, 3), rng.uniform(-3, 3), rng.uniform(-3, 3), a)
        circ.cx(a, a + 1)
    # physical path 3 - 16 - 23: line 0, bridge, line 1
    native, rep = transpile(circ, D.get("heron"), layout=Layout([3, 16, 23]))
    assert rep.swaps_inserted == 0
    assert {i.name for i in native} <= {"rz", "sx", "x", "cz"}
    phys = {3: 0, 16: 1, 23: 2}
    red = Circuit(3)
    for ins in native:
        red.append(ins.name, [phys[q] for q in ins.qubits], ins.params)
    assert G.equal_up_to_phase(circuit_unitary(red), circuit_unitary(circ))


def test_heron_routes_corner_to_corner():
    dev = D.get("heron")
    c = Circuit(156).h(0).cx(0, 155)
    native, rep = transpile(c, dev, layout=Layout(list(range(156))))
    assert rep.swaps_inserted > 0
    for ins in native:
        if ins.name == "cz":
            assert dev.is_connected(*ins.qubits)

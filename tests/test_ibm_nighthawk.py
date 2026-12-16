"""IBM Quantum Nighthawk: square-lattice shape from the published counts, catalog data, transpile.

References (read 2026-12-02):
- IBM Quantum blog "What's new Q4 2025": ibm_miami is the first Nighthawk QPU, "120 qubits,
  218 couplers", square lattice, available to Premium and Flex Plan users.
- IBM Quantum blog, 2026-08-31 (Nighthawk r2): 120 programmable qubits, 218 dedicated couplers,
  most qubits connected to four neighbours.
- quantum.cloud.ibm.com/docs/guides/plans-overview: the On-Prem Plan is "an entirely dedicated
  on-premises quantum system that is serviced and maintained by IBM Quantum".
"""
import random

import pytest

from ezeos import algorithms as A
from ezeos import devices as D
from ezeos import gates as G
from ezeos.backends import IBMBackend, backend_for
from ezeos.circuit import Circuit
from ezeos.simulator import circuit_unitary
from ezeos.transpile import Layout, transpile


def test_grid_couplers_matches_grid_edges():
    for rows in range(1, 7):
        for cols in range(1, 9):
            assert D.grid_couplers(rows, cols) == len(D.grid(rows, cols))
    with pytest.raises(ValueError):
        D.grid_couplers(0, 3)


def test_grid_shapes():
    assert D.grid_shapes(120, 218) == [(10, 12)]       # Nighthawk: the counts fix the lattice
    assert D.grid_shapes(108, 195) == [(9, 12)]        # Cepheus' full lattice (Braket lists 193 of 195)
    assert D.grid_shapes(150, 275) == [(10, 15)]       # the 10x15 model used for Radiance 150
    assert D.grid_shapes(16, 24) == [(4, 4)]
    assert D.grid_shapes(5, 4) == [(1, 5)]             # a line is a 1 x n lattice
    assert D.grid_shapes(120, 217) == [(8, 15)]
    assert D.grid_shapes(120, 216) == []               # no full square lattice has these counts
    assert D.grid_shapes(36, 60) == [(6, 6)]
    with pytest.raises(ValueError):
        D.grid_shapes(0, 0)


def test_grid_shapes_matches_brute_force():
    # 2rc - r - c can coincide for different shapes; then the counts alone do not fix the lattice
    found = {}
    for q in range(1, 200):
        for rows in range(1, q + 1):
            if q % rows == 0 and rows <= q // rows:
                found.setdefault((q, D.grid_couplers(rows, q // rows)), []).append((rows, q // rows))
    for (q, e), shapes in found.items():
        assert D.grid_shapes(q, e) == shapes


def test_nighthawk_catalog_entry():
    dev = D.get("ibm_nighthawk")
    assert D.get("nighthawk") is dev and D.get("ibm_miami") is dev
    assert dev.vendor == "IBM" and dev.form == "cloud" and dev.qubits == 120
    assert dev.native_gates == ("rz", "sx", "x", "cz")
    edges = dev.coupling_map()
    assert len(edges) == 218                               # published coupler count
    assert len(set(map(frozenset, edges))) == 218          # no duplicate couplers
    degrees = [len(v) for v in dev.neighbors().values()]
    assert max(degrees) == 4 and min(degrees) == 2         # corners have 2, bulk has 4
    assert sum(1 for d in degrees if d == 4) == 8 * 10     # most qubits have four neighbours
    assert sum(1 for d in degrees if d == 4) > len(degrees) // 2
    assert "nighthawk-r2" in dev.source
    assert "no public price" in dev.purchase
    assert D.get("ibm") is D.get("ibm_system_two_heron")   # the old alias is unchanged
    assert "On-Prem Plan" in D.get("heron").purchase


def test_nighthawk_backend_is_ibm():
    assert isinstance(backend_for(D.get("nighthawk")), IBMBackend)


@pytest.mark.parametrize("seed", [21, 22])
def test_nighthawk_transpile_preserves_exact_unitary(seed):
    rng = random.Random(seed)
    circ = Circuit(3)
    for _ in range(4):
        a = rng.choice([0, 1])
        circ.u(rng.uniform(-3, 3), rng.uniform(-3, 3), rng.uniform(-3, 3), a)
        circ.cx(a, a + 1)
        circ.rzz(rng.uniform(-3, 3), a, a + 1)
    native, rep = transpile(circ, D.get("nighthawk"), layout=Layout([0, 1, 2]))  # a lattice row
    assert rep.swaps_inserted == 0
    assert {i.name for i in native} <= {"rz", "sx", "x", "cz"}
    red = Circuit(3)
    for ins in native:
        red.append(ins.name, ins.qubits, ins.params)
    assert G.equal_up_to_phase(circuit_unitary(red), circuit_unitary(circ))


def test_nighthawk_routes_across_the_lattice():
    # qubits 0 and 119 are opposite corners of the 10x12 lattice: routing must insert SWAPs
    c = Circuit(120).h(0).cx(0, 119)
    native, rep = transpile(c, D.get("nighthawk"), layout=Layout(list(range(120))))
    assert rep.swaps_inserted > 0
    dev = D.get("nighthawk")
    for ins in native:
        if ins.name == "cz":
            assert dev.is_connected(*ins.qubits)


def test_bell_on_nighthawk_uses_one_cz():
    native, _ = transpile(A.bell(), D.get("nighthawk"))
    assert sum(1 for i in native if i.name == "cz") == 1

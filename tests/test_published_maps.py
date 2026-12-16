"""Coupling maps loaded from the vendors' own published data (0.4.7).

References:
- Amazon Braket Developer Guide, Cepheus-1-108Q ``connectivityGraph``
  (https://docs.aws.amazon.com/braket/latest/developerguide/braket-submit-to-qpu.html): 193 pairs,
  read by Grok on 2026-12-13 (grok-research PR #96), checked by Claude and the EZE OS verifier
  (0 differences). Rows of 9 qubits; the two couplers of qubit 8 are not in the graph.
- qiskit-ibm-runtime 0.52.1 on PyPI, fake_provider/backends/miami/conf_miami.json (read 2026-12-16):
  ibm_miami (Nighthawk r1), 120 qubits, 436 directed edges = 218 couplers = grid(12, 10),
  basis_gates ["cz", "id", "rz", "sx", "x"].
"""
import pytest

from ezeos import algorithms as A
from ezeos import devices as D
from ezeos import gates as G
from ezeos.circuit import Circuit
from ezeos.cli import main
from ezeos.simulator import circuit_unitary
from ezeos.transpile import Layout, initial_layout, transpile


def test_grid_without_drops_only_the_named_couplers():
    edges = D.grid_without(2, 3, [(1, 0), (4, 5)])         # pair order does not matter
    assert edges == [(0, 3), (1, 2), (1, 4), (2, 5), (3, 4)]
    assert D.grid_without(3, 3, []) == D.grid(3, 3)
    with pytest.raises(ValueError):
        D.grid_without(2, 3, [(0, 4)])                     # a diagonal is not a grid coupler


def test_cepheus_map_is_braket_connectivity_graph():
    edges = D.cepheus_braket()
    assert len(edges) == 193 and len(set(edges)) == 193
    assert D.grid_couplers(12, 9) == 195                   # full 12x9 lattice
    assert set(D.grid(12, 9)) - set(edges) == {(7, 8), (8, 17)}
    assert all(a < b for a, b in edges)
    # spot checks against the published list: rows of 9, first pairs and last row
    assert edges[:4] == [(0, 1), (0, 9), (1, 2), (1, 10)]
    assert (6, 15) in edges and (16, 17) in edges and (17, 26) in edges
    assert (106, 107) in edges and (98, 107) in edges and (99, 108) not in edges
    assert D.get("cepheus").coupling_map() == edges


def test_components_and_isolated_qubits():
    cep = D.get("cepheus")
    comps = cep.components()
    assert [len(c) for c in comps] == [107, 1] and comps[1] == [8]
    assert cep.isolated_qubits() == [8]
    for key in ("ibm_nighthawk", "iqm_radiance_20", "heron"):
        dev = D.get(key)
        assert len(dev.components()) == 1 and dev.isolated_qubits() == []
    dwave = [d for d in D.unique() if not d.coupling_map()][0]
    assert dwave.isolated_qubits() == []                    # no map: nobody is singled out
    assert len(dwave.components()) == dwave.qubits


def test_cepheus_layout_avoids_the_isolated_qubit():
    ghz = A.ghz(107)
    lay = initial_layout(ghz, D.get("cepheus"))
    assert 8 not in lay.l2p and len(set(lay.l2p)) == 107


def test_layout_rejects_more_interacting_qubits_than_the_largest_region():
    with pytest.raises(ValueError, match="largest connected region"):
        initial_layout(A.ghz(108), D.get("cepheus"))
    # a qubit that only gets single-qubit gates can sit on the isolated one
    c = A.ghz(107)
    wide = Circuit(108)
    for ins in c:
        wide.append(ins.name, ins.qubits, ins.params)
    wide.h(107)
    lay = initial_layout(wide, D.get("cepheus"))
    assert lay.l2p[107] == 8


def test_cepheus_row_routes_exactly():
    # qubits 6, 7 and 16 form an L; 7-8 is missing, so a CX between 7 and 17 needs a route
    circ = Circuit(3).h(0).cx(0, 1).cx(1, 2).rz(0.4, 2).cx(0, 2)
    native, _ = transpile(circ, D.get("cepheus"), layout=Layout([7, 16, 17]))
    assert {i.name for i in native} <= {"rx", "rz", "cz"}
    used = sorted({q for ins in native for q in ins.qubits})
    assert 8 not in used
    for ins in native:
        if ins.name == "cz":
            assert D.get("cepheus").is_connected(*ins.qubits)


def test_nighthawk_map_is_ibm_miami():
    dev = D.get("ibm_nighthawk")
    edges = dev.coupling_map()
    assert edges == D.nighthawk_r1() == D.grid(12, 10)
    assert len(edges) == 218
    assert (0, 10) in edges and (0, 12) not in edges        # rows of 10, as in conf_miami.json
    assert sorted(dev.neighbors()[0]) == [1, 10]
    assert "conf_miami.json" in dev.notes


def test_nighthawk_bell_on_ibm_pair_is_exact():
    native, rep = transpile(A.bell(), D.get("nighthawk"), layout=Layout([0, 10]))
    assert rep.swaps_inserted == 0
    assert {i.name for i in native if len(i.qubits) == 2} == {"cz"}
    red = Circuit(2)
    for ins in native:
        if ins.is_gate:
            red.append(ins.name, tuple({0: 0, 10: 1}[q] for q in ins.qubits), ins.params)
    assert G.equal_up_to_phase(circuit_unitary(red), circuit_unitary(Circuit(2).h(0).cx(0, 1)))


def test_info_prints_isolated_qubits(capsys):
    assert main(["info", "cepheus"]) == 0
    out = capsys.readouterr().out
    assert "couplers: 193" in out and "107 qubits" in out and "isolated qubits: 8" in out
    assert main(["info", "nighthawk"]) == 0
    assert "isolated qubits: none" in capsys.readouterr().out

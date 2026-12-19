"""IBM's ``operational`` flag is read before the ``gate_error >= 1`` heuristic.

Source: qiskit-ibm-runtime 0.52.1 (PyPI wheel, read 2026-12-19),
qiskit_ibm_runtime/models/backend_properties.py: ``is_gate_operational()`` (lines 338-352) and
``is_qubit_operational()`` (lines 461-473) return ``bool(properties["operational"][0])`` and
``True`` "if property operational not existent"; ``faulty_qubits()`` / ``faulty_gates()``
(lines 322-336) list what is not operational. None of the 0.52.1 ``props_*.json`` files has an
``operational`` entry, which is why EZE OS keeps the error-1 heuristic as a fallback (research by
Grok, grok-research PR #122).
"""
import dataclasses

import pytest

from ezeos import calibration as C
from ezeos import devices as D
from ezeos import gates as G
from ezeos.circuit import Circuit
from ezeos.simulator import circuit_unitary
from ezeos.transpile import Layout, transpile


def _props(errors=None, flags=None, qubit_flags=None):
    """2x2 lattice (0-1, 0-2, 1-3, 2-3), CZ in both directions. ``errors`` / ``flags`` map a
    directed pair to its gate_error / operational value; ``qubit_flags`` maps qubit -> operational."""
    errors, flags, qubit_flags = errors or {}, flags or {}, qubit_flags or {}
    gates = []
    for a, b in D.grid(2, 2):
        for pair in ((a, b), (b, a)):
            params = [{"name": "gate_error", "value": errors.get(pair, 2e-3), "unit": ""}]
            if pair in flags:
                params.append({"name": "operational", "value": flags[pair], "unit": ""})
            gates.append({"gate": "cz", "qubits": list(pair), "parameters": params})
    qubits = []
    for q in range(4):
        entries = [{"name": "T1", "value": 100.0, "unit": "us"}]
        if q in qubit_flags:
            entries.append({"name": "operational", "value": qubit_flags[q], "unit": ""})
        qubits.append(entries)
    return {"backend_name": "fake_flags", "last_update_date": "2026-12-19", "qubits": qubits, "gates": gates}


def _device():
    return dataclasses.replace(D.get("ibm_nighthawk"), key="square", qubits=4, topology=lambda: D.grid(2, 2))


ALL = [(a, b) for a, b in D.grid(2, 2)] + [(b, a) for a, b in D.grid(2, 2)]


def test_parser_reads_operational_for_qubits_and_gates():
    cal = C.from_properties(_props(flags={(0, 1): 0, (1, 0): 1}, qubit_flags={2: 0, 3: 1}))
    assert cal.gate_operational == {("cz", (0, 1)): False, ("cz", (1, 0)): True}
    assert cal.qubit_operational == {2: False, 3: True}
    assert cal.t1_us[2] == 100.0                     # the flag does not disturb the other entries


def test_without_flags_the_heuristic_decides_and_is_named():
    cal = C.from_properties(_props(errors={(1, 3): 1.0}))
    assert cal.failure_source() == "gate_error"
    assert cal.failed_couplers() == [(1, 3)]
    assert cal.faulty_qubits() == []                 # missing flag means operational, as in IBM


def test_flag_wins_over_the_error_in_both_directions():
    # error 1 but flagged operational: kept. Low error but flagged down: failed.
    flags = {p: 1 for p in ALL}
    flags[(2, 0)] = 0                                # one direction down is enough
    cal = C.from_properties(_props(errors={(1, 3): 1.0, (3, 1): 1.0}, flags=flags))
    assert cal.failure_source() == "operational"
    assert cal.failed_couplers() == [(0, 2)]


def test_mixed_snapshot_uses_the_flag_where_present_and_the_heuristic_elsewhere():
    cal = C.from_properties(_props(errors={(2, 3): 1.0, (0, 1): 1.0},
                                   flags={(0, 1): 1, (1, 0): 1, (1, 3): 0}))
    assert cal.failure_source() == "mixed"
    assert cal.failed_couplers() == [(1, 3), (2, 3)]
    assert cal.failure_source("ecr") == "gate_error"  # no data at all for another gate


def test_faulty_qubit_removes_its_couplers_and_routing_stays_exact():
    dev = _device()
    cal = C.from_properties(_props(qubit_flags={0: 1, 3: 0}))
    assert cal.failed_couplers() == [] and cal.faulty_qubits() == [3]
    work = C.working_device(dev, cal)
    assert work.coupling_map() == [(0, 1), (0, 2)]
    # a circuit on the three healthy qubits routes on the working map and keeps its unitary
    circ = Circuit(4).h(1).cz(1, 2).rzz(0.4, 2, 0).cx(0, 1)
    native, rep = transpile(circ, work, layout=Layout([0, 1, 2, 3]))
    red = Circuit(4)
    for ins in native:
        assert len(ins.qubits) < 2 or work.is_connected(*ins.qubits)
        red.append(ins.name, ins.qubits, ins.params)
    where = list(rep.final_layout)
    for q in range(4):
        p = where[q]
        if p != q:
            red.swap(p, q)
            other = where.index(q)
            where[q], where[other] = q, p
    assert G.equal_up_to_phase(circuit_unitary(red), circuit_unitary(circ))


def test_report_says_where_the_failed_list_comes_from():
    heur = C.report(C.from_properties(_props(errors={(0, 1): 1.0})))
    assert "failed couplers: 0-1 (from heuristic gate_error >= 1, no 'operational' flag)" in heur
    assert "faulty qubits" not in heur
    flags = {p: 1 for p in ALL}
    flags[(0, 1)] = 0
    flagged = C.report(C.from_properties(_props(flags=flags, qubit_flags={2: 0})))
    assert "failed couplers: 0-1 (from IBM 'operational' flag)" in flagged
    assert "faulty qubits: q2" in flagged


def test_miami_snapshot_has_no_flag_when_installed():
    fake = pytest.importorskip("qiskit_ibm_runtime.fake_provider")
    import os
    cal = C.load(os.path.join(os.path.dirname(fake.__file__), "backends", "miami", "props_miami.json"))
    assert cal.gate_operational == {} and cal.qubit_operational == {}
    assert cal.failure_source() == "gate_error" and len(cal.failed_couplers()) == 7

"""AQT MARMOT (on-premises rack) and IBEX Q1 as a cloud device.

Reference (read 2026-12-04): AQT MARMOT product page, https://www.aqt.eu/marmot/
"20 fully connected qubits", natives RZ, R, RXX, single-qubit gate fidelity (99.96 +/- 0.01) %,
two-qubit gate fidelity (98.47 +/- 0.3) % over all pairs of an 11-qubit register,
T1 = (1.165 +/- 0.011) s, "T2 time between 0.5-1.2 s", max. gate count per circuit 2000,
two 19-inch rack cabinets and < 2 kW. SPAM and readout time are not published.
"""
import math
import random
from dataclasses import replace

import pytest

from ezeos import algorithms as A
from ezeos import devices as D
from ezeos import gates as G
from ezeos import timing as T
from ezeos.backends import AQTBackend, backend_for
from ezeos.backends.vendors import gate_count
from ezeos.circuit import Circuit
from ezeos.simulator import circuit_unitary
from ezeos.transpile import transpile
from test_aqt_ibex import _random_circuit, _reduce


def test_marmot_catalog_entry_matches_published_figures():
    m = D.get("aqt_marmot")
    assert (m.qubits, m.form) == (20, "system")
    assert m.native_gates == ("r", "rz", "rxx")
    assert len(m.topology()) == 20 * 19 // 2          # fully connected
    assert (m.fidelity_1q, m.fidelity_2q) == pytest.approx((0.9996, 0.9847))
    assert m.t1_us == pytest.approx(1.165e6)            # 1.165 s
    assert m.t2_us == pytest.approx(0.5e6)              # low end of 0.5-1.2 s
    assert m.t2_kind is None and m.readout_ns is None   # not stated on the page
    assert m.gate_time_1q_ns is None and m.gate_time_2q_ns is None  # only a 10-100 us range
    assert m.max_gates == 2000
    assert m.source == "https://www.aqt.eu/marmot/"
    assert D.get("marmot") is m
    assert m.coherence_consistent()


def test_ibex_q1_is_cloud_and_aqt_alias_unchanged():
    ibex = D.get("aqt_ibex_q1")
    assert ibex.form == "cloud"
    assert "MARMOT" in ibex.purchase
    assert ibex.max_gates is None
    assert D.get("aqt") is ibex


def test_marmot_defaults_to_aqt_backend_ibex_to_braket():
    assert backend_for(D.get("aqt_marmot")).name == "aqt"
    assert backend_for(D.get("aqt_ibex_q1")).name == "braket"


@pytest.mark.parametrize("seed", [3, 17])
def test_marmot_transpile_preserves_exact_unitary(seed):
    rng = random.Random(seed)
    circ = _random_circuit(3, 8, rng)
    native, rep = transpile(circ, D.get("aqt_marmot"))
    assert {i.name for i in native} <= {"r", "rz", "rxx"}
    assert rep.initial_layout == rep.final_layout  # all-to-all: no SWAPs
    AQTBackend.check(native, max_gates=2000)
    reduced = _reduce(native, 3, rep.initial_layout)
    assert G.equal_up_to_phase(circuit_unitary(reduced), circuit_unitary(circ))


def test_gate_count_ignores_measure_and_barrier():
    c = Circuit(2).rz(0.3, 0).rxx(math.pi / 2, 0, 1)
    c.append("barrier", [0, 1], [])
    c.measure_all()
    assert gate_count(c) == 2


def test_check_enforces_published_gate_limit():
    ok = Circuit(1)
    for _ in range(2000):
        ok.rz(0.1, 0)
    AQTBackend.check(ok, max_gates=2000)
    ok.rz(0.1, 0)
    with pytest.raises(ValueError, match="2001 gates"):
        AQTBackend.check(ok, max_gates=2000)
    AQTBackend.check(ok)                                 # no limit when not given


def test_run_rejects_too_long_circuit_before_needing_the_sdk():
    long = Circuit(1)
    for _ in range(2001):
        long.rz(0.1, 0)
    with pytest.raises(ValueError, match="at most 2000"):
        AQTBackend(D.get("aqt_marmot")).run(long)


def test_marmot_has_no_single_gate_time_so_schedule_refuses():
    m = D.get("aqt_marmot")
    native, _ = transpile(A.bell(), m)
    with pytest.raises(ValueError, match="no published gate times"):
        T.schedule(native, m)


def test_marmot_idle_relaxation_at_top_of_published_gate_time_range():
    # worst case: every gate at 100 us, the top of the published "10 to 100 us" range
    m = replace(D.get("aqt_marmot"), gate_time_1q_ns=100_000.0, gate_time_2q_ns=100_000.0)
    native, _ = transpile(A.bell(), m)
    sched = T.schedule(native, m)
    decay = T.idle_relaxation(sched, m)
    for q, (gamma, coherence) in decay.items():
        t = sched.idle()[q]
        assert gamma == pytest.approx(1 - math.exp(-t / 1.165e9))
        assert coherence == pytest.approx(math.exp(-t / 0.5e9))
        assert 0.0 <= gamma < 1e-3 and 1.0 - 1e-3 < coherence <= 1.0

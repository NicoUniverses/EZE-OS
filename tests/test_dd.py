"""Dynamical decoupling (ezeos.dd) against qiskit-ibm-runtime 0.53.0 + Qiskit 2.6.3.

The reference timelines below were produced by ``generate_dd_pass_manager`` of
qiskit-ibm-runtime 0.53.0 (``executor/dynamical_decoupling.py``) on ``FakeKingston`` with
Qiskit 2.6.3, reading ``node_start_time`` for qubits 0-3 (delays left out). FakeKingston has
``dt`` 4 ns, ``pulse_alignment`` 1, ``x``/``sx`` 8 dt and ``cz`` 17 dt on (0, 1) and (1, 2), the
32 ns / 68 ns of the catalog's Heron r2.
"""
import pytest

from ezeos import Circuit, devices, density
from ezeos.dd import (DEFAULT_OPTIONS, constrained_taus, dd_counts, dd_sequence, pad_dd,
                      scheduled_starts)
from ezeos.simulator import statevector

HERON = devices.get("ibm_system_two_heron")
PI, HALF = 3.14159265359, 1.570796326795


def _first():
    c = Circuit(3)
    c.sx(0); c.cz(0, 1); c.x(2); c.cz(0, 1); c.rz(0.3, 1); c.cz(1, 2)
    c.sx(0); c.x(0); c.cz(0, 1); c.sx(2)
    return c


def _second():
    c = Circuit(4)
    c.x(0); c.sx(2)
    for _ in range(4):
        c.cz(0, 1); c.sx(0); c.sx(1)
    c.append("barrier", [0, 1, 2])
    c.cz(1, 2)
    return c


def _timeline(sched):
    rows = []
    for s in sched.slots:
        ins = s.instruction
        row = (round(s.start / 4), ins.name, ins.qubits)
        rows.append(row + tuple(round(p, 12) for p in ins.params))
    return sorted(rows)


QISKIT = {
    ("first", "XY4", "alap", "middle", False): [
        (0, "sx", (0,)), (0, "x", (2,)), (8, "cz", (0, 1)), (8, "rz", (2,), HALF), (8, "x", (2,)),
        (16, "rz", (2,), -HALF), (16, "rz", (2,), PI), (18, "x", (2,)), (25, "cz", (0, 1)),
        (26, "rz", (2,), -PI), (26, "rz", (2,), -HALF), (26, "x", (2,)), (34, "rz", (2,), HALF),
        (34, "x", (2,)), (42, "cz", (1, 2)), (42, "rz", (1,), 0.3), (43, "sx", (0,)),
        (51, "x", (0,)), (59, "cz", (0, 1)), (68, "sx", (2,))],
    ("first", "XpXm", "asap", "edges", True): [
        (0, "sx", (0,)), (0, "x", (2,)), (8, "cz", (0, 1)), (12, "x", (2,)), (25, "cz", (0, 1)),
        (29, "rz", (2,), PI), (29, "x", (2,)), (37, "rz", (2,), -PI), (42, "cz", (1, 2)),
        (42, "rz", (1,), 0.3), (42, "sx", (0,)), (50, "x", (0,)), (59, "cz", (0, 1)),
        (59, "sx", (2,))],
    ("second", "XX", "alap", "middle", False): [
        (0, "x", (0,)), (8, "cz", (0, 1)), (21, "x", (2,)), (25, "sx", (0,)), (25, "sx", (1,)),
        (27, "x", (3,)), (33, "cz", (0, 1)), (50, "sx", (0,)), (50, "sx", (1,)),
        (58, "cz", (0, 1)), (71, "x", (2,)), (75, "sx", (0,)), (75, "sx", (1,)),
        (83, "cz", (0, 1)), (90, "x", (3,)), (100, "sx", (0,)), (100, "sx", (1,)),
        (100, "sx", (2,)), (108, "barrier", (0, 1, 2)), (108, "cz", (1, 2)), (108, "x", (0,)),
        (117, "x", (0,))],
    ("second", "XY4", "alap", "middle", True): [
        (0, "x", (0,)), (8, "cz", (0, 1)), (25, "sx", (0,)), (25, "sx", (1,)),
        (33, "cz", (0, 1)), (50, "sx", (0,)), (50, "sx", (1,)), (58, "cz", (0, 1)),
        (75, "sx", (0,)), (75, "sx", (1,)), (83, "cz", (0, 1)), (100, "sx", (0,)),
        (100, "sx", (1,)), (100, "sx", (2,)), (108, "barrier", (0, 1, 2)), (108, "cz", (1, 2))],
}


@pytest.mark.parametrize("key", sorted(QISKIT))
def test_timeline_equals_qiskit(key):
    which, seq, method, dist, skip = key
    circuit = _first() if which == "first" else _second()
    _, sched = pad_dd(circuit, HERON, seq, method, dist, skip)
    assert _timeline(sched) == QISKIT[key]


def test_sequences_equal_make_dd_sequence():
    gates, spacing = dd_sequence("XX")
    assert gates == [("x", ()), ("x", ())] and spacing == [0.25, 0.5, 0.25]
    gates, spacing = dd_sequence("XpXm")
    assert [g for g, _ in gates] == ["x", "rz", "x", "rz"]
    assert spacing == [0.25, 0.5, 0, 0, 0.25]
    gates, spacing = dd_sequence("XY4")
    assert [g for g, _ in gates].count("x") == 4 and len(gates) == 10
    assert spacing == [0.125, 0.25, 0, 0, 0.25, 0, 0, 0.25, 0, 0, 0.125]
    for t in ("XX", "XpXm", "XY4"):
        assert sum(dd_sequence(t)[1]) == 1
    with pytest.raises(ValueError):
        dd_sequence("CPMG")


@pytest.mark.parametrize("seq", ["XX", "XpXm", "XY4"])
def test_each_sequence_is_the_identity(seq):
    gates, _ = dd_sequence(seq)
    c = Circuit(1)
    c.h(0); c.t(0)
    ref = statevector(c)
    for name, params in gates:
        c.append(name, [0], params)
    overlap = sum(a.conjugate() * b for a, b in zip(ref.amp, statevector(c).amp))
    assert abs(abs(overlap) - 1) < 1e-12


def test_constrained_taus_worked_example():
    # Qiskit's comment in PadDynamicalDecoupling._pad: XY4 with 160 dt pulses in 992 dt,
    # alignment 16 -> 48dt-X-80dt-Y-80dt-X-80dt-Y-64dt
    spacing = [0.125, 0.25, 0.25, 0.25, 0.125]
    assert constrained_taus(352, spacing, 16, "edges") == [48, 80, 80, 80, 64]
    middle = constrained_taus(352, spacing, 16, "middle")
    assert middle == [32, 80, 128, 80, 32] and sum(middle) == 352
    assert constrained_taus(109, [0.25, 0.5, 0.25]) == [27, 55, 27]
    with pytest.raises(ValueError):
        constrained_taus(10, spacing, 1, "start")


def test_alap_is_mirrored_asap():
    c = _first()
    dur = [8, 17, 8, 17, 0, 17, 8, 8, 17, 8]
    assert scheduled_starts(c, dur, "asap") == [0, 8, 0, 25, 42, 42, 42, 50, 59, 59]
    assert scheduled_starts(c, dur, "alap") == [0, 8, 34, 25, 42, 42, 43, 51, 59, 68]
    with pytest.raises(ValueError):
        scheduled_starts(c, dur, "lazy")


@pytest.mark.parametrize("seq", ["XX", "XpXm", "XY4"])
def test_dd_keeps_the_ideal_state(seq):
    c = _second()
    c.sx(3)
    out, _ = pad_dd(c, HERON, seq)
    assert dd_counts(out, c)
    a, b = statevector(c).amp, statevector(out).amp
    overlap = sum(x.conjugate() * y for x, y in zip(a, b))
    assert abs(abs(overlap) - 1) < 1e-12


def test_qubit_filter_and_counts():
    c = _second()
    out, _ = pad_dd(c, HERON, "XX")
    assert dd_counts(out, c) == {0: 2, 2: 2, 3: 2}
    out, _ = pad_dd(c, HERON, "XX", qubits=[3])
    assert dd_counts(out, c) == {3: 2}


def test_reset_gap_is_skipped_only_when_asked():
    c2 = Circuit(2)
    c2.cz(0, 1); c2.append("reset", [0])
    for _ in range(6):
        c2.sx(1)
    c2.cz(0, 1)
    assert dd_counts(pad_dd(c2, HERON, "XX", "asap", readout_ns=0)[0], c2) == {0: 2}
    assert dd_counts(pad_dd(c2, HERON, "XX", "asap", skip_reset_qubits=True,
                           readout_ns=0)[0], c2) == {}


def test_density_runs_the_dd_schedule():
    c = _second()
    out, sched = pad_dd(c, HERON, "XY4")
    plain = density.run(c, HERON, virtual=("rz",))
    dd = density.run(out, HERON, virtual=("rz",), sched=sched)
    assert abs(dd.trace() - 1) < 1e-12
    assert sched.duration == pytest.approx(125 * 4)
    assert dd.probabilities() == pytest.approx(plain.probabilities(), abs=5e-3)
    with pytest.raises(ValueError):
        density.run(c, HERON, sched=sched)


def test_ibm_defaults_and_errors():
    assert DEFAULT_OPTIONS == {"enable": False, "sequence_type": "XX",
                               "extra_slack_distribution": "middle",
                               "scheduling_method": "alap", "skip_reset_qubits": False}
    with pytest.raises(ValueError):
        pad_dd(_first(), devices.get("ionq_forte"))
    c = Circuit(1)
    c.h(0)
    with pytest.raises(ValueError):
        pad_dd(c, HERON)
    with pytest.raises(ValueError):
        pad_dd(_first(), HERON, extra_slack_distribution="start")

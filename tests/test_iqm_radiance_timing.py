"""IQM Radiance 150 catalog entry, sourced Radiance fidelities and the ASAP gate-timing schedule.

Reference (read 2026-12-01): IQM Radiance product page, https://iqm.tech/products/iqm-radiance/
- 20, 54 or 150 qubits; square lattice with tunable couplers (54 and 150); PRX and CZ native.
- Typical spec: median PRX >= 99.9 %, median CZ >= 99.3 %, median readout >= 97.0 %,
  PRX <= 40 ns, CZ <= 60 ns.
- Radiance 20 FAQ: median CZ 99.51 % over 30 pairs; Radiance 54: median CZ 99.5 %.
"""
import math
import random

import pytest

from ezeos import algorithms as A
from ezeos import devices as D
from ezeos import gates as G
from ezeos import timing as T
from ezeos.circuit import Circuit
from ezeos.simulator import circuit_unitary
from ezeos.transpile import Layout, transpile

PI = math.pi


def test_radiance_150_catalog_entry():
    dev = D.get("iqm_radiance_150")
    assert dev.qubits == 150 and dev.form == "system"
    assert dev.native_gates == ("prx", "cz")
    assert dev.source == "https://iqm.tech/products/iqm-radiance/"
    assert (dev.fidelity_1q, dev.fidelity_2q, dev.fidelity_readout) == pytest.approx((0.999, 0.993, 0.97))
    assert (dev.gate_time_1q_ns, dev.gate_time_2q_ns) == (40.0, 60.0)
    assert D.get("radiance_150") is dev
    assert D.get("radiance") is D.get("iqm_radiance_54")   # old alias unchanged


def test_radiance_150_is_a_connected_square_lattice():
    dev = D.get("iqm_radiance_150")
    nb = dev.neighbors()
    assert max(len(v) for v in nb.values()) == 4
    assert min(len(v) for v in nb.values()) == 2           # corners
    assert len(dev.coupling_map()) == 10 * 14 + 9 * 15
    seen, todo = {0}, [0]
    while todo:
        for b in nb[todo.pop()]:
            if b not in seen:
                seen.add(b)
                todo.append(b)
    assert len(seen) == 150


def test_radiance_20_and_54_use_published_cz_medians():
    assert D.get("iqm_radiance_20").fidelity_2q == pytest.approx(0.9951)
    assert D.get("iqm_radiance_54").fidelity_2q == pytest.approx(0.995)


@pytest.mark.parametrize("seed", [21, 22, 23])
def test_radiance_150_transpile_preserves_exact_unitary(seed):
    rng = random.Random(seed)
    circ = Circuit(3)
    for _ in range(4):
        a = rng.choice([0, 1])
        circ.u(rng.uniform(-PI, PI), rng.uniform(-PI, PI), rng.uniform(-PI, PI), a)
        circ.cx(a, a + 1)
        circ.rzz(rng.uniform(-PI, PI), a + 1, a)
    native, rep = transpile(circ, D.get("iqm_radiance_150"), layout=Layout([0, 1, 2]))
    assert rep.swaps_inserted == 0
    assert {i.name for i in native} <= {"prx", "cz"}
    red = Circuit(3)
    for ins in native:
        red.append(ins.name, ins.qubits, ins.params)
    assert G.equal_up_to_phase(circuit_unitary(red), circuit_unitary(circ))


# --- timing ----------------------------------------------------------------

def _rad():
    return D.get("iqm_radiance_150")


def test_gate_duration_uses_published_times():
    c = Circuit(2).append("prx", [0], [PI, 0.0]).append("cz", [0, 1])
    dev = _rad()
    assert [T.gate_duration(i, dev) for i in c] == [40.0, 60.0]
    assert T.gate_duration(Circuit(1).measure(0).instructions[0], dev, readout_ns=500) == 500.0


def test_asap_schedule_runs_independent_gates_in_parallel():
    c = Circuit(3)
    c.append("prx", [0], [PI / 2, 0.0]).append("prx", [2], [PI / 2, 0.0])   # parallel, 0..40
    c.append("cz", [0, 1])                                                  # 40..100
    c.append("prx", [1], [PI, 0.0])                                         # 100..140
    s = T.schedule(c, _rad())
    assert [(sl.start, sl.end) for sl in s.slots] == [(0, 40), (0, 40), (40, 100), (100, 140)]
    assert s.duration == 140.0
    assert s.busy() == {0: 100.0, 1: 100.0, 2: 40.0}
    assert s.idle() == {0: 40.0, 1: 40.0, 2: 100.0}
    assert s.idle(until_end=False) == {0: 0.0, 1: 40.0, 2: 0.0}
    assert [sl.index for sl in s.on_qubit(1)] == [2, 3]


def test_barrier_aligns_qubits_and_measure_uses_readout_time():
    c = Circuit(2).append("prx", [0], [PI, 0.0])
    c.barrier()
    c.append("prx", [1], [PI, 0.0])
    c.measure_all()
    s = T.schedule(c, _rad(), readout_ns=300)
    assert s.slots[2].start == 40.0                       # waits for the barrier
    assert s.duration == 40 + 40 + 300
    assert s.busy() == {0: 340.0, 1: 340.0}


def test_bell_on_radiance_matches_depth_times_gate_times():
    native, _ = transpile(A.bell(), _rad())
    s = T.schedule(native, _rad())
    n2 = native.two_qubit_count()
    assert n2 == 1
    assert s.duration == pytest.approx(T.circuit_duration(native, _rad()))
    assert 60.0 <= s.duration <= 60.0 + 40.0 * sum(1 for i in native if i.is_gate and len(i.qubits) == 1)


def test_virtual_gates_take_no_time():
    c = Circuit(1).append("prx", [0], [PI, 0.0]).rz(0.3, 0).append("prx", [0], [PI, 0.0])
    with pytest.raises(ValueError, match="not native"):
        T.schedule(c, _rad())
    assert T.schedule(c, _rad(), virtual=("rz",)).duration == 80.0


def test_devices_without_published_times_are_rejected():
    c = Circuit(2).cz(0, 1)
    with pytest.raises(ValueError, match="no published gate times"):
        T.schedule(c, D.get("iqm_radiance_54"))
    timed = T.timed_devices()
    assert _rad() in timed and D.get("iqm_radiance_54") not in timed


def test_wider_gates_must_be_transpiled_first():
    c = Circuit(3).append("ccx", [0, 1, 2])
    with pytest.raises(ValueError, match="transpile"):
        T.schedule(c, _rad(), check_native=False)

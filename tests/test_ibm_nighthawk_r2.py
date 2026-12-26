"""IBM Nighthawk r2 (``ibm_phoenix``) from IBM's own data in qiskit-ibm-runtime 0.53.0.

References (read 2026-12-24):
- PyPI wheel qiskit_ibm_runtime-0.53.0-py3-none-any.whl (uploaded 2026-12-18):
  fake_provider/backends/phoenix/conf_phoenix.json (17,118 bytes, git blob
  c4db20f091c5e9df0cfb51759ccda0f052ba38d8): processor_type Nighthawk revision 2, 120 qubits,
  436 directed edges, basis_gates cz, id, rz, sx, x, xslow, clops_h 1975000, mcps 109661.
  props_phoenix.json (785,064 bytes, blob e82ac4c6bed80d3c23b0e451d2910379c1cedf84),
  last_update_date 2026-11-22: medians SX error 2.37e-4, CZ error 1.76e-3, readout error 4.64e-3,
  T1 179.9 us, T2 148.9 us, SX 40 ns, CZ 68 ns, readout 1340 ns; qubit 17 without T1/T2; couplers
  7-17, 8-18, 16-17, 17-18, 17-27 and 62-63 with gate_error 1.
- quantum.cloud.ibm.com/docs/en/guides/qpu-information: CLOPS, MCPS and EPLG definitions.
- IBM dashboard for ibm_phoenix, 2Q error (layered) 2.644E-3 (grok-research PR #140, confirmed by
  the EZE OS verifier on 2026-12-23 in PR #144).
"""
import hashlib
import json
import math
import random

import pytest

from ezeos import calibration as C
from ezeos import devices as D
from ezeos import gates as G
from ezeos.circuit import Circuit
from ezeos.simulator import circuit_unitary
from ezeos.transpile import Layout, transpile

# SHA-256 of json.dumps(sorted unordered pairs) of conf_phoenix.json's coupling_map
PHOENIX_PAIRS_SHA256 = "a7b8b353ef995add64f49e550b167bfe0fece3e504667a1c6d4eef1ef873a9cb"
PHOENIX_FAILED = [(7, 17), (8, 18), (16, 17), (17, 18), (17, 27), (62, 63)]


def _pairs(edges):
    return sorted({tuple(sorted(e)) for e in edges})


def test_nighthawk_r2_map_is_ibm_phoenix():
    pairs = _pairs(D.nighthawk_r2())
    assert len(pairs) == 218
    digest = hashlib.sha256(json.dumps([list(p) for p in pairs]).encode()).hexdigest()
    assert digest == PHOENIX_PAIRS_SHA256
    assert pairs == _pairs(D.nighthawk_r1())        # r2 keeps the r1 lattice and numbering


def test_nighthawk_r2_catalog_entry():
    dev = D.get("ibm_nighthawk_r2")
    assert D.get("ibm_phoenix") is dev and D.get("nighthawk_r2") is dev
    assert D.get("nighthawk") is D.get("ibm_miami") is not dev     # r1 stays its own entry
    assert dev.qubits == 120 and dev.form == "cloud" and dev.topology_source == "published"
    assert "0.53.0" in dev.topology_ref and "conf_phoenix.json" in dev.topology_ref
    # IBM's basis minus the identity and xslow, which the transpiler never emits
    assert set(dev.native_gates) == {"cz", "id", "rz", "sx", "x", "xslow"} - {"id", "xslow"}
    assert (dev.fidelity_1q, dev.fidelity_2q, dev.fidelity_readout) == (0.99976, 0.99824, 0.99536)
    assert abs(dev.fidelity_1q - (1 - 2.3745e-4)) < 5e-6
    assert abs(dev.fidelity_2q - (1 - 1.7596e-3)) < 5e-6
    assert abs(dev.fidelity_readout - (1 - 4.6387e-3)) < 5e-6
    assert (dev.t1_us, dev.t2_us) == (180.0, 149.0) and dev.t2_us <= 2 * dev.t1_us
    assert (dev.gate_time_1q_ns, dev.gate_time_2q_ns, dev.readout_ns) == (40.0, 68.0, 1340.0)
    assert "no public price" in dev.purchase
    assert dev.natives_published()


def test_nighthawk_r2_benchmarks():
    dev = D.get("ibm_phoenix")
    got = {b.metric: b.value for b in dev.benchmarks}
    assert got == {"clops_h": 1975000, "mcps": 109661, "eplg": 2.644e-3}
    assert dev.benchmark_problems() == []
    assert dev.benchmark("clops_h").label() == "1.975e+06 (measured, 2026-12-18)"
    assert dev.benchmark("eplg").as_of == "2026-12-23"
    # the dashboard rounds the SDK figures: CLOPS 2.0M, MCPS 109.7 kHz
    assert round(got["clops_h"] / 1e6, 1) == 2.0 and round(got["mcps"] / 1e3, 1) == 109.7
    assert dev.benchmark("quantum_volume") is None


def test_eplg_must_be_an_error():
    for bad in (1.0, 2.0, 0.0):
        with pytest.raises(ValueError):
            D.Benchmark("eplg", bad, "measured", "2026-12-23", "https://e")
    assert D.Benchmark("eplg", 0.5, "measured", "2026-12-23", "https://e").value == 0.5


def _phoenix_like_snapshot():
    """Calibration with the failed couplers of props_phoenix.json and a small error elsewhere."""
    errors = {("cz", p): 1.0 if p in PHOENIX_FAILED else 1.7e-3 for p in _pairs(D.nighthawk_r2())}
    return C.Calibration(backend="ibm_phoenix", date="2026-11-22", gate_error=errors)


def test_working_nighthawk_r2_isolates_qubit_17():
    cal = _phoenix_like_snapshot()
    assert cal.failed_couplers() == PHOENIX_FAILED
    work = C.working_device(D.get("ibm_phoenix"), cal)
    assert len(work.coupling_map()) == 218 - 6
    assert work.isolated_qubits() == [17]          # all four couplers of qubit 17 failed
    assert len(work.components()) == 2


def test_routing_on_working_r2_avoids_failed_couplers():
    work = C.working_device(D.get("ibm_phoenix"), _phoenix_like_snapshot())
    c = Circuit(3).h(0).cx(0, 1).cx(1, 2)
    native, _ = transpile(c, work, layout=Layout([7, 8, 18]))   # 7-8 works, 8-18 failed
    for ins in native:
        if ins.name == "cz":
            a, b = sorted(ins.qubits)
            assert (a, b) not in PHOENIX_FAILED and work.is_connected(a, b)


@pytest.mark.parametrize("seed", [31, 32])
def test_nighthawk_r2_transpile_preserves_exact_unitary(seed):
    rng = random.Random(seed)
    circ = Circuit(3)
    for _ in range(4):
        a = rng.choice([0, 1])
        circ.u(rng.uniform(-3, 3), rng.uniform(-3, 3), rng.uniform(-3, 3), a)
        circ.cx(a, a + 1)
        circ.rzz(rng.uniform(-3, 3), a, a + 1)
    native, rep = transpile(circ, D.get("ibm_phoenix"), layout=Layout([0, 1, 2]))
    assert rep.swaps_inserted == 0
    assert {i.name for i in native} <= {"rz", "sx", "x", "cz"}
    red = Circuit(3)
    for ins in native:
        red.append(ins.name, ins.qubits, ins.params)
    assert G.equal_up_to_phase(circuit_unitary(red), circuit_unitary(circ))


def test_xslow_is_a_1000_ns_x_that_only_the_scheduler_accepts():
    # IBM: "Bit-flip (X) gate with an extended duration" (XSlowGate, qiskit-ibm-runtime 0.50.0+);
    # gate_length 1000 ns on all 120 qubits of props_phoenix.json (qiskit-ibm-runtime 0.53.0).
    from ezeos import density, gates, timing
    from ezeos.circuit import Circuit
    from ezeos.transpile import transpile

    assert gates.allclose(gates.get("xslow").unitary(), gates.get("x").unitary())
    dev = D.get("ibm_phoenix")
    assert dict(dev.gate_times_ns) == {"xslow": 1000.0}
    assert "xslow" not in dev.native_gates
    c = Circuit(2).append("xslow", [0]).x(1)
    sched = timing.schedule(c, dev)
    assert [s.duration for s in sched.slots] == [1000.0, 40.0]
    assert sched.idle()[1] == 960.0
    # same final state as X, but the slow pulse decays more while it runs
    slow = density.run(c, dev, during_gates=True)
    fast = density.run(Circuit(2).x(0).x(1), dev, during_gates=True)
    assert slow.probability_of("11") < fast.probability_of("11")
    assert slow.probability_of("11") == pytest.approx(math.exp(-1000 / 180e3) * math.exp(-1000 / 180e3), rel=1e-9)
    nat = transpile(Circuit(1).x(0), dev)
    nat = getattr(nat, "circuit", nat[0] if isinstance(nat, tuple) else nat)
    assert "xslow" not in {i.name for i in nat}
    for other in D.unique():
        if other.key != "ibm_nighthawk_r2":
            assert other.gate_times_ns == ()

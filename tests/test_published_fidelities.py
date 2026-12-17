"""Fidelities from public vendor data only, and the IQM Halocene 150 catalog entry.

References:
- SpinQ: the Triangulum II page publishes only algorithm fidelities (Grover 0.83, Deutsch 0.88),
  no gate or readout fidelity (radar 2026-12-02 E7, confirmed by the Verificador 2026-12-03).
- IBM Nighthawk: no median in IBM's blogs ("Heron-class"); since 0.4.8 the catalog uses the medians of
  IBM's ibm_miami calibration (props_miami.json, qiskit-ibm-runtime 0.52.1), see test_calibration.py
- IQM Halocene product page, https://iqm.tech/products/iqm-halocene/ (read 2026-12-08):
  "150 qubits with tunable couplers", "Square lattice", arbitrary X/Y rotations and CZ native,
  secure on-premises deployment; launch release 2025-11-13: "commercially available by the end
  of 2026", "targeting 99.7% physical two-qubit gate fidelity" (a target, not a measurement).
"""
import math
import random

import pytest

from ezeos import devices as D
from ezeos import gates as G
from ezeos.circuit import Circuit
from ezeos.kernel import expected_fidelity
from ezeos.simulator import NoiseModel, circuit_unitary
from ezeos.transpile import Layout, transpile

PI = math.pi
PLAN = (0.999, 0.99, 0.98)


def test_planning_values_are_the_documented_assumptions():
    assert tuple(D.PLANNING_FIDELITY.values()) == PLAN
    assert list(D.PLANNING_FIDELITY) == ["fidelity_1q", "fidelity_2q", "fidelity_readout"]


@pytest.mark.parametrize("key", ["spinq_triangulum", "spinq_gemini_mini", "iqm_halocene_150", "ionq_tempo"])
def test_unpublished_fidelities_stay_none(key):
    dev = D.get(key)
    assert (dev.fidelity_1q, dev.fidelity_2q, dev.fidelity_readout) == (None, None, None)
    assert dev.unpublished_fidelities() == ["fidelity_1q", "fidelity_2q", "fidelity_readout"]
    assert dev.planning_fidelities() == PLAN


def test_planning_fidelities_mix_published_and_planning_values():
    rad = D.get("iqm_radiance_20")                      # only the 2q median is published
    assert rad.unpublished_fidelities() == ["fidelity_1q", "fidelity_readout"]
    assert rad.planning_fidelities() == pytest.approx((0.999, 0.9951, 0.98))
    ion = D.get("ionq_forte_enterprise")                # all three published
    assert ion.unpublished_fidelities() == []
    assert ion.planning_fidelities() == pytest.approx((0.9998, 0.996, 0.995))


def test_every_stored_fidelity_is_a_probability():
    for dev in D.unique():
        for name in D.PLANNING_FIDELITY:
            value = getattr(dev, name)
            assert value is None or 0.0 < value <= 1.0, (dev.key, name, value)


def test_noise_model_falls_back_to_planning_values():
    nm = NoiseModel.from_device(D.get("spinq_triangulum"))
    assert (nm.p1, nm.p2, nm.readout) == pytest.approx((0.001, 0.01, 0.02))
    nm = NoiseModel.from_device(D.get("quantinuum_helios"))   # readout unpublished
    assert (nm.p1, nm.p2, nm.readout) == pytest.approx((1 - 0.999975, 1 - 0.99921, 0.02))


def test_expected_fidelity_with_unpublished_values():
    c = Circuit(2).h(0).cx(0, 1)
    assert expected_fidelity(c, D.get("spinq_gemini_mini")) == pytest.approx(0.999 * 0.99 * 0.98 ** 2)
    assert expected_fidelity(c, D.get("ezeos_sim")) == 1.0


# --- IQM Halocene 150 ------------------------------------------------------

def test_halocene_catalog_entry():
    dev = D.get("iqm_halocene_150")
    assert dev.qubits == 150 and dev.form == "system" and dev.gate_model
    assert dev.vendor == "IQM Quantum Computers"
    assert dev.native_gates == ("prx", "cz")
    assert dev.source == "https://iqm.tech/products/iqm-halocene/"
    assert "end of 2026" in dev.purchase and "no public price" in dev.purchase
    assert (dev.gate_time_1q_ns, dev.gate_time_2q_ns, dev.t1_us, dev.t2_us) == (None,) * 4
    assert D.get("halocene") is dev
    assert D.get("radiance_150") is D.get("iqm_radiance_150")


def test_halocene_is_a_connected_square_lattice():
    dev = D.get("iqm_halocene_150")
    nb = dev.neighbors()
    assert max(len(v) for v in nb.values()) == 4
    assert len(dev.coupling_map()) == D.grid_couplers(10, 15)
    seen, todo = {0}, [0]
    while todo:
        for b in nb[todo.pop()]:
            if b not in seen:
                seen.add(b)
                todo.append(b)
    assert len(seen) == 150


@pytest.mark.parametrize("seed", [31, 32, 33])
def test_halocene_transpile_preserves_exact_unitary(seed):
    rng = random.Random(seed)
    circ = Circuit(3)
    for _ in range(4):
        a = rng.choice([0, 1])
        circ.u(rng.uniform(-PI, PI), rng.uniform(-PI, PI), rng.uniform(-PI, PI), a)
        circ.cx(a, a + 1)
        circ.ryy(rng.uniform(-PI, PI), a, a + 1)
    native, rep = transpile(circ, D.get("iqm_halocene_150"), layout=Layout([0, 1, 2]))
    assert rep.swaps_inserted == 0
    assert {i.name for i in native} <= {"prx", "cz"}
    red = Circuit(3)
    for ins in native:
        red.append(ins.name, ins.qubits, ins.params)
    assert G.equal_up_to_phase(circuit_unitary(red), circuit_unitary(circ))

"""``ezeos.density``: density matrices and T1/T2 thermal relaxation on the gate schedule.

Reference: Qiskit Aer 0.18.4, ``qiskit_aer.noise.thermal_relaxation_error(t1, t2, time)``
(excited_state_population 0) in ``AerSimulator(method="density_matrix")``. Checked on
2026-12-26: the channel agrees with Aer to 2e-16 on random 3-qubit states, and full
schedules on Cepheus-1-108Q and Heron r2 agree to 4e-16. The Aer numbers below were
produced in that check; the other tests use the closed form of the channel.
"""
import cmath
import math
import random

import pytest

from ezeos import density as Dn
from ezeos import devices as D
from ezeos import gates as G
from ezeos import timing as T
from ezeos.circuit import Circuit
from ezeos.simulator import statevector


def dev(key):
    return next(d for d in D.unique() if d.key == key)


def random_rho(n, seed):
    rng = random.Random(seed)
    dim = 1 << n
    vecs = [[complex(rng.gauss(0, 1), rng.gauss(0, 1)) for _ in range(dim)] for _ in range(3)]
    w = [rng.random() for _ in vecs]
    s = sum(w)
    rho = [[0j] * dim for _ in range(dim)]
    for p, v in zip(w, vecs):
        norm = sum(abs(x) ** 2 for x in v)
        for i in range(dim):
            for j in range(dim):
                rho[i][j] += p / s * v[i] * v[j].conjugate() / norm
    return rho


def close(a, b, tol=1e-12):
    return all(abs(x - y) < tol for ra, rb in zip(a, b) for x, y in zip(ra, rb))


def test_unitary_evolution_matches_the_statevector():
    c = Circuit(3).h(0).cx(0, 1).rx(0.4, 2).cz(1, 2).append("ry", [0], [1.1])
    sv = statevector(c)
    dm = Dn.run(c)
    assert close(dm.rho, Dn.DensityMatrix.from_statevector(sv).rho)
    assert dm.purity() == pytest.approx(1.0)
    assert dm.fidelity(sv) == pytest.approx(1.0)
    assert dm.probabilities() == pytest.approx(sv.probabilities())


def test_bell_state_reductions():
    dm = Dn.run(Circuit(2).h(0).cx(0, 1))
    assert dm.probability_of("00") == pytest.approx(0.5)
    assert dm.probability_of("11") == pytest.approx(0.5)
    assert dm.bloch(0) == pytest.approx((0.0, 0.0, 0.0))
    assert dm.trace() == pytest.approx(1.0)


def test_bloch_vector_of_a_pure_qubit():
    dm = Dn.run(Circuit(1).h(0).append("s", [0]))
    assert dm.bloch(0) == pytest.approx((0.0, 1.0, 0.0), abs=1e-12)


def test_thermal_relaxation_closed_form_on_one_qubit():
    t1, t2, t = 50.0, 30.0, 20.0
    a, b = 0.3, cmath.exp(0.7j) * math.sqrt(0.7)
    dm = Dn.DensityMatrix.from_statevector([a, b])
    dm.thermal_relaxation(0, t, t1, t2)
    g, coh = 1 - math.exp(-t / t1), math.exp(-t / t2)
    assert dm.rho[1][1].real == pytest.approx(0.7 * (1 - g))
    assert dm.rho[0][0].real == pytest.approx(0.09 + 0.7 * g)
    assert dm.rho[0][1] == pytest.approx(a * b.conjugate() * coh)
    assert dm.rho[1][0] == pytest.approx(b * a.conjugate() * coh)


def test_channel_equals_its_kraus_form_and_preserves_trace():
    for seed, q in ((1, 0), (2, 1), (3, 2)):
        rho = random_rho(3, seed)
        a = Dn.DensityMatrix(3, rho)
        a.thermal_relaxation(q, 37.0, 80.0, 120.0)
        b = Dn.DensityMatrix(3, rho)
        b.apply_kraus(Dn.thermal_relaxation_kraus(37.0, 80.0, 120.0), [q])
        assert close(a.rho, b.rho)
        assert a.trace() == pytest.approx(1.0)


def test_kraus_operators_are_complete():
    ks = Dn.thermal_relaxation_kraus(10.0, 25.0, 10.0)
    total = [[0j, 0j], [0j, 0j]]
    for k in ks:
        kk = G.matmul(G.dagger(k), k)
        total = [[total[i][j] + kk[i][j] for j in range(2)] for i in range(2)]
    assert close(total, G.identity(1))


def test_relaxation_composes_in_time():
    rho = random_rho(2, 7)
    a = Dn.DensityMatrix(2, rho)
    a.thermal_relaxation(1, 30.0, 60.0, 90.0)
    a.thermal_relaxation(1, 45.0, 60.0, 90.0)
    b = Dn.DensityMatrix(2, rho)
    b.thermal_relaxation(1, 75.0, 60.0, 90.0)
    assert close(a.rho, b.rho)


def test_long_times_reach_the_ground_state():
    dm = Dn.DensityMatrix.from_statevector([0, 1])
    dm.thermal_relaxation(0, 1e6, 1.0, 1.0)
    assert dm.probabilities() == pytest.approx([1.0, 0.0])


def test_unphysical_t2_and_bad_inputs_are_rejected():
    dm = Dn.DensityMatrix(1)
    with pytest.raises(ValueError):
        dm.thermal_relaxation(0, 1.0, 10.0, 21.0)
    with pytest.raises(ValueError):
        dm.thermal_relaxation(0, -1.0, 10.0, 5.0)
    with pytest.raises(ValueError):
        Dn.relaxation_parameters(1.0, 0.0, 1.0)
    with pytest.raises(ValueError):
        Dn.DensityMatrix(Dn.MAX_QUBITS + 1)
    with pytest.raises(ValueError):
        Dn.DensityMatrix(2, [[1, 0], [0, 0]])
    with pytest.raises(ValueError):
        Dn.DensityMatrix.from_statevector([1, 0, 0])
    with pytest.raises(ValueError):
        Dn.run(Circuit(1).x(0).measure(0))


def test_idle_decay_equals_timing_idle_relaxation():
    # q0 is excited and then waits while q1 runs ten 1q gates on Heron r3.
    d = dev("ibm_heron_r3")
    c = Circuit(2).x(0)
    for _ in range(10):
        c.sx(1)
    sched = T.schedule(c, d)
    gamma, coherence = T.idle_relaxation(sched, d)[0]
    dm = Dn.run(c, d)
    assert 1 - dm.expectation_z(0) == pytest.approx(2 * (1 - gamma))
    assert dm.rho[1][1].real + dm.rho[3][3].real == pytest.approx(1 - gamma)


def test_idle_coherence_of_a_superposition():
    d = dev("rigetti_cepheus_1_108q")
    c = Circuit(2).rx(math.pi / 2, 0)
    for _ in range(5):
        c.rx(math.pi, 1)
    dm = Dn.run(c, d)
    t = T.circuit_duration(c, d) - d.gate_time_1q_ns
    g, coh = Dn.relaxation_parameters(t, d.t1_us * 1e3, d.t2_us * 1e3)
    ideal = Dn.run(c)
    x_ideal = ideal.bloch(0)[1]
    assert dm.bloch(0)[1] == pytest.approx(x_ideal * coh)
    assert dm.expectation_z(0) == pytest.approx(g)


def test_back_to_back_gates_stay_pure_without_gate_relaxation():
    c = Circuit(2).rx(math.pi / 2, 0).cz(0, 1).rx(math.pi, 1).rx(math.pi / 2, 0)
    dm = Dn.run(c, dev("rigetti_cepheus_1_108q"), ("rz",))
    assert dm.purity() == pytest.approx(1.0)


def test_relaxation_during_gates_matches_aer():
    # Aer 0.18.4, same schedule (rx 0-40, cz 40-100, rx 100-140 on both), T1 25 us, T2 10 us.
    c = Circuit(2).rx(math.pi / 2, 0).cz(0, 1).rx(math.pi, 1).rx(math.pi / 2, 0)
    dm = Dn.run(c, dev("rigetti_cepheus_1_108q"), ("rz",), during_gates=True)
    aer = [1.0496960255676147e-05, 0.001588223722137963, 0.006555353079264612, 0.9918459262383417]
    assert dm.probabilities() == pytest.approx(aer, abs=1e-12)
    assert dm.rho[0][1] == pytest.approx(3.1783162744844568e-06j, abs=1e-12)
    assert dm.purity() == pytest.approx(0.98381171596457, abs=1e-12)


def test_wide_transpiled_circuits_are_compacted():
    from ezeos.transpile import transpile

    d = dev("ibm_system_two_heron")
    res = transpile(Circuit(2).h(0).cx(0, 1), d)
    nat = getattr(res, "circuit", res[0] if isinstance(res, tuple) else res)
    assert nat.num_qubits > Dn.MAX_QUBITS
    small, kept = Dn.compact(nat)
    assert small.num_qubits == len(kept) == 2
    dm = Dn.run(nat, d, ("rz",))
    assert dm.qubits == kept
    assert 0.99 < Dn.idle_fidelity(nat, d, ("rz",)) <= 1.0
    assert Dn.idle_fidelity(nat, d, ("rz",), during_gates=True) < Dn.idle_fidelity(nat, d, ("rz",))


def test_explicit_t1_t2_and_devices_without_them():
    d = dev("ibm_heron_r3")
    c = Circuit(2).x(0)
    for _ in range(4):
        c.sx(1)
    published = Dn.run(c, d)
    shorter = Dn.run(c, d, t1_us=1.0, t2_us=1.0)
    assert shorter.expectation_z(0) > published.expectation_z(0)
    with pytest.raises(ValueError):
        Dn.run(c, d, t1_us=1.0, t2_us=3.0)
    no_t = next(d for d in D.unique() if d.t1_us is None and d.gate_time_1q_ns is not None)
    with pytest.raises(ValueError):
        Dn.run(Circuit(1), no_t)

"""Gate errors in ``ezeos.density``: depolarizing channels sized from published fidelities.

Reference: Qiskit Aer 0.18.4. ``depolarizing_error(p, n)`` is
``(1 - p) rho + p Tr_q(rho) (x) I/2**n``; ``noise/device/models.py``
``_device_depolarizing_error`` picks ``p = d (e - r) / (d (1 - r) - 1)`` so that the
depolarizing channel followed by the gate's thermal relaxation (``depol.compose(relax)``)
has average gate error ``e``. Checked on 2026-12-27: ``depolarize`` agrees with Aer to
6e-17 on random 3- and 4-qubit states, ``depolarizing_parameter`` to 4e-16 for 1 and 2
qubits, and the full schedules below agree with the exact composition of Aer's errors
(``qiskit.quantum_info``) to 2e-15 and with ``AerSimulator(method="density_matrix")`` to
2e-10. The other tests check the formulas against independent constructions.
"""
import itertools
import math
import random

import pytest

from ezeos import density as Dn
from ezeos import devices as D
from ezeos.circuit import Circuit

I2 = [[1, 0], [0, 1]]
X = [[0, 1], [1, 0]]
Y = [[0, -1j], [1j, 0]]
Z = [[1, 0], [0, -1]]


def dev(key):
    return next(d for d in D.unique() if d.key == key)


def kron(a, b):
    """``a`` on the high qubit, ``b`` on qubit 0 (little-endian)."""
    return [[a[i][j] * b[k][l] for j in range(len(a)) for l in range(len(b))]
            for i in range(len(a)) for k in range(len(b))]


def paulis(n):
    out = [[[1]]]
    for _ in range(n):
        out = [kron(p, q) for p in (I2, X, Y, Z) for q in out]
    return out


def depolarizing_kraus(p, n):
    ps = paulis(n)
    m = 4 ** n
    first = math.sqrt(1 - p * (m - 1) / m)
    return ([[[first * x for x in row] for row in ps[0]]]
            + [[[math.sqrt(p / m) * x for x in row] for row in q] for q in ps[1:]])


def random_rho(n, seed):
    rng = random.Random(seed)
    dim = 1 << n
    vecs = [[complex(rng.gauss(0, 1), rng.gauss(0, 1)) for _ in range(dim)] for _ in range(3)]
    rho = [[0j] * dim for _ in range(dim)]
    for v in vecs:
        norm = sum(abs(x) ** 2 for x in v) * len(vecs)
        for i in range(dim):
            for j in range(dim):
                rho[i][j] += v[i] * v[j].conjugate() / norm
    return rho


def close(a, b, tol=1e-12):
    return all(abs(x - y) < tol for ra, rb in zip(a, b) for x, y in zip(ra, rb))


def choi_fidelity(apply, n):
    """Average gate fidelity of ``apply`` (acting on qubits 0..n-1) from the Choi state."""
    d = 1 << n
    amp = [0j] * (d * d)
    for k in range(d):
        amp[k | k << n] = 1 / math.sqrt(d)
    dm = Dn.DensityMatrix.from_statevector(amp)
    apply(dm)
    f_pro = dm.fidelity(amp)
    return (d * f_pro + 1) / (d + 1)


@pytest.mark.parametrize("n,qubits", [(3, [1]), (3, [2, 0]), (4, [1, 3])])
@pytest.mark.parametrize("p", [0.0, 0.013, 0.5, 1.0])
def test_depolarize_equals_the_pauli_kraus_form(n, qubits, p):
    rho = random_rho(n, 7 * n + len(qubits))
    a = Dn.DensityMatrix(n, rho)
    a.depolarize(qubits, p)
    b = Dn.DensityMatrix(n, rho)
    b.apply_kraus(depolarizing_kraus(p, len(qubits)), qubits)
    assert close(a.rho, b.rho)
    assert a.trace() == pytest.approx(1.0)


def test_full_depolarizing_leaves_the_rest_alone():
    rho = random_rho(3, 11)
    dm = Dn.DensityMatrix(3, rho)
    before = Dn.DensityMatrix(3, rho).bloch(2)
    dm.depolarize([0, 1], 1.0)
    assert dm.bloch(0) == pytest.approx((0, 0, 0), abs=1e-12)
    assert dm.bloch(1) == pytest.approx((0, 0, 0), abs=1e-12)
    assert dm.bloch(2) == pytest.approx(before, abs=1e-12)
    top = Dn.DensityMatrix(1)
    top.depolarize([0], 4 / 3)
    assert top.bloch(0) == pytest.approx((0, 0, -1 / 3))


def test_depolarize_rejects_bad_arguments():
    dm = Dn.DensityMatrix(2)
    for qs, p in (([0], -0.1), ([0], 1.4), ([0, 0], 0.1), ([2], 0.1), ([], 0.1)):
        with pytest.raises(ValueError):
            dm.depolarize(qs, p)


def test_average_gate_fidelity_of_known_channels():
    assert Dn.average_gate_fidelity([[[1, 0], [0, 1]]]) == pytest.approx(1.0)
    for n, p in ((1, 0.02), (2, 0.3)):
        d = 2 ** n
        assert Dn.average_gate_fidelity(depolarizing_kraus(p, n)) == pytest.approx(1 - p * (d - 1) / d)


def test_relaxation_fidelity_over_the_six_cardinal_states():
    # The six Pauli eigenstates form a 2-design: their mean fidelity is the average gate fidelity.
    t, t1, t2 = 68.0, 283e3, 144e3
    s = 1 / math.sqrt(2)
    states = [[1, 0], [0, 1], [s, s], [s, -s], [s, 1j * s], [s, -1j * s]]
    total = 0.0
    for psi in states:
        dm = Dn.DensityMatrix.from_statevector(psi)
        dm.thermal_relaxation(0, t, t1, t2)
        total += dm.fidelity(psi)
    assert Dn.relaxation_fidelity(t, t1, t2) == pytest.approx(total / 6, abs=1e-15)
    assert Dn.relaxation_fidelity(0.0, t1, t2, 2) == 1.0


def test_two_qubit_relaxation_fidelity_is_the_tensor_product():
    t, t1, t2 = 1000.0, 25e3, 10e3
    k = Dn.thermal_relaxation_kraus(t, t1, t2)
    pair = [kron(a, b) for a, b in itertools.product(k, k)]
    assert Dn.relaxation_fidelity(t, t1, t2, 2) == pytest.approx(Dn.average_gate_fidelity(pair), abs=1e-15)


@pytest.mark.parametrize("n,error,t", [(1, 2.4e-4, 32.0), (1, 1e-3, 40.0),
                                       (2, 1.83e-3, 68.0), (2, 8e-3, 60.0)])
def test_depolarizing_then_relaxation_has_the_published_fidelity(n, error, t):
    t1, t2 = (283e3, 144e3) if t != 60.0 else (25e3, 10e3)
    p = Dn.depolarizing_parameter(error, n, Dn.relaxation_fidelity(t, t1, t2, n))

    def channel(dm):
        dm.depolarize(list(range(n)), p)
        for q in range(n):
            dm.thermal_relaxation(q, t, t1, t2)

    assert choi_fidelity(channel, n) == pytest.approx(1 - error, abs=1e-14)
    d = 2 ** n
    assert Dn.depolarizing_parameter(error, n) == pytest.approx(d * error / (d - 1))


def test_depolarizing_parameter_limits():
    assert Dn.depolarizing_parameter(1e-4, 1, 1 - 2e-4) == 0.0
    # Cepheus: T2 = 10 us relaxes a CZ pair more in 60 ns than the published 99.5 % allows.
    assert Dn.depolarizing_parameter(5e-3, 2, Dn.relaxation_fidelity(60.0, 25e3, 10e3, 2)) == 0.0
    assert Dn.depolarizing_parameter(0.0, 2) == 0.0
    assert Dn.depolarizing_parameter(0.9, 1) == pytest.approx(4 / 3)
    assert Dn.depolarizing_parameter(0.99, 2) == pytest.approx(16 / 15)
    for e, n in ((-0.1, 1), (1.1, 1), (0.1, 0)):
        with pytest.raises(ValueError):
            Dn.depolarizing_parameter(e, n)


HERON = Circuit(3).append("sx", [0]).append("rz", [1], [0.7]).append("x", [1]).append("cz", [0, 1]) \
    .append("sx", [2]).append("cz", [1, 2]).append("rz", [2], [1.3]).append("sx", [2])
CEPHEUS = Circuit(3).append("rx", [0], [math.pi / 2]).append("cz", [0, 1]).append("rz", [1], [0.4]) \
    .append("rx", [1], [math.pi]).append("cz", [1, 2]).append("rx", [2], [math.pi / 2])


def test_heron_r2_schedule_with_gate_errors_matches_aer():
    # ibm_system_two_heron: 1q 0.99976, 2q 0.99817, T1 283 us, T2 144 us, relaxation in gates.
    dm = Dn.run(HERON, dev("ibm_system_two_heron"), ("rz",), during_gates=True, gate_errors=True)
    aer = [0.000595188815270, 0.000594385956080, 0.316098547254104, 0.315652302658035,
           0.000735262235917, 0.000734288817072, 0.182924131515171, 0.182665892748352]
    assert dm.probabilities() == pytest.approx(aer, abs=1e-14)


def test_cepheus_schedule_with_gate_errors_matches_aer():
    # Cepheus-1-108Q: 1q 0.999, 2q 0.995, T1 25 us, T2 10 us, idle relaxation only.
    dm = Dn.run(CEPHEUS, dev("rigetti_cepheus_1_108q"), ("rz",), gate_errors=True)
    aer = [0.002317287718609, 0.002291550357257, 0.249078799588492, 0.246312362335643,
           0.002317287718609, 0.002291550357257, 0.249078799588491, 0.246312362335643]
    assert dm.probabilities() == pytest.approx(aer, abs=1e-14)


def test_virtual_gates_carry_no_error():
    d = dev("rigetti_cepheus_1_108q")
    c = Circuit(1).append("rz", [0], [0.3]).append("rz", [0], [1.1])
    assert Dn.run(c, d, ("rz",), gate_errors=True).purity() == pytest.approx(1.0)
    one = Dn.run(Circuit(1).append("rx", [0], [math.pi]), d, gate_errors=True, t1_us=1e12, t2_us=1e12)
    assert one.expectation_z(0) == pytest.approx(-1 + 2 * Dn.depolarizing_parameter(1e-3, 1) / 2)


def test_gate_error_inputs():
    d = dev("rigetti_cepheus_1_108q")
    c = Circuit(2).append("rx", [0], [math.pi]).append("cz", [0, 1])
    with pytest.raises(ValueError):
        Dn.run(c, gate_errors=True)
    lower = Dn.run(c, d, gate_errors=True, fidelity_2q=0.9)
    assert lower.purity() < Dn.run(c, d, gate_errors=True).purity()
    with pytest.raises(ValueError):
        Dn.run(c, d, gate_errors=True, fidelity_1q=1.5)
    unpublished = next(x for x in D.unique() if x.fidelity_1q is None and x.fidelity_2q is None)
    with pytest.raises(ValueError, match="publishes no"):
        Dn.gate_fidelities(unpublished)
    assert Dn.gate_fidelities(unpublished, 0.99, 0.9) == (0.99, 0.9)


def test_noisy_fidelity_is_below_the_idle_one():
    from ezeos.transpile import transpile

    d = dev("ibm_system_two_heron")
    res = transpile(Circuit(2).h(0).cx(0, 1), d)
    nat = getattr(res, "circuit", res[0] if isinstance(res, tuple) else res)
    idle = Dn.idle_fidelity(nat, d, ("rz",), during_gates=True)
    noisy = Dn.noisy_fidelity(nat, d, ("rz",))
    assert 0.99 < noisy < idle <= 1.0

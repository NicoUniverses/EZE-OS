"""Layerwise Richardson extrapolation checked against Mitiq 1.2.0 (``mitiq.lre``).

Sources. Grok's LRE report (grok-research PR #170, ``investigacion/eze-os/2027-01-04-lre.md``),
re-read by Claude in the PyPI wheel of Mitiq 1.2.0 (2026-12-21):
``mitiq/lre/multivariate_scaling/layerwise_folding.py`` (``_get_chunks``,
``_folding_patterns``, ``get_scale_factor_vectors``, ``_multivariate_layer_scaling``),
``mitiq/lre/inference/multivariate_richardson.py`` (``_full_monomial_basis_term_exponents``,
``sample_matrix``, ``multivariate_richardson_coefficients``) and ``mitiq/lre/lre.py``
(``combine_results``). The examples marked "Mitiq's tests" are copied from the wheel's own
``mitiq/lre/tests``; the ones on :func:`sample` were produced on 2027-01-02 by Mitiq 1.2.0
itself (cirq-core 1.6.1), with the circuit built by Cirq's default ``EARLIEST`` insertion.
"""
import math

import pytest

from ezeos import devices as D
from ezeos import lre as L
from ezeos import zne as Z
from ezeos import gates as G
from ezeos.circuit import Circuit

from test_zne import bell_like, sample


def mitiq_circuit1():
    """``test_circuit1`` of Mitiq's ``test_layerwise_folding.py`` (3 moments)."""
    c = Circuit(3)
    c.h(0); c.h(1); c.h(2); c.cx(0, 1); c.x(2); c.ccx(0, 1, 2)
    return c


def mitiq_circuit_3q2m():
    """``test_circuit1`` of Mitiq's ``test_multivariate_richardson.py`` (2 moments)."""
    c = Circuit(3)
    c.h(0); c.h(1); c.h(2); c.cx(0, 1)
    return c


def per_qubit(circuit):
    """Each qubit's gates in order: the invariant of a moment's gates, which commute."""
    out = {}
    for ins in circuit:
        for q in ins.qubits:
            out.setdefault(q, []).append((ins.name, tuple(round(p, 12) for p in ins.params)))
    return out


# Mitiq's tests: get_scale_factor_vectors(test_circuit1, degree, fold_multiplier)
MITIQ_VECTORS = [
    (1, 1, [(1, 1, 1), (3, 1, 1), (1, 3, 1), (1, 1, 3)]),
    (2, 1, [(1, 1, 1), (3, 1, 1), (1, 3, 1), (1, 1, 3), (5, 1, 1), (3, 3, 1), (3, 1, 3),
            (1, 5, 1), (1, 3, 3), (1, 1, 5)]),
    (2, 3, [(1, 1, 1), (7, 1, 1), (1, 7, 1), (1, 1, 7), (13, 1, 1), (7, 7, 1), (7, 1, 7),
            (1, 13, 1), (1, 7, 7), (1, 1, 13)]),
]


@pytest.mark.parametrize("degree,k,expected", MITIQ_VECTORS)
def test_scale_factor_vectors_equal_mitiq_tests(degree, k, expected):
    c = mitiq_circuit1()
    assert len(Z.moments(c)) == 3
    assert L.scale_factor_vectors(c, degree, k) == expected
    c.measure_all()  # terminal measurements are not a layer
    assert L.scale_factor_vectors(c, degree, k) == expected


def test_monomial_exponents_equal_mitiq_tests():
    assert L.monomial_exponents(1, 1) == [(0,), (1,)]
    assert L.monomial_exponents(2, 2) == [(0, 0), (1, 0), (0, 1), (2, 0), (1, 1), (0, 2)]
    assert L.monomial_exponents(3, 2) == [
        (0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1), (2, 0, 0), (1, 1, 0), (0, 2, 0),
        (1, 0, 1), (0, 1, 1), (0, 0, 2)]
    assert L.monomial_exponents(2, -1) == [] and L.monomial_exponents(0, 3) == [()]
    # the count is C(l + d, d), Mitiq's "stars and bars"
    assert len(L.monomial_exponents(5, 3)) == math.comb(8, 3)


def test_sample_matrix_equals_mitiq_tests():
    assert L.sample_matrix(mitiq_circuit_3q2m(), 2, 1) == [
        [1, 1, 1, 1, 1, 1], [1, 3, 1, 9, 3, 1], [1, 1, 3, 1, 3, 9],
        [1, 5, 1, 25, 5, 1], [1, 3, 3, 9, 9, 9], [1, 1, 5, 1, 5, 25]]
    assert L.sample_matrix(sample(), 2, 1, 2) == L.sample_matrix(mitiq_circuit_3q2m(), 2, 1)


# Mitiq's tests (test_coeffs, atol 1e-3 there; the exact fractions are matched here)
MITIQ_COEFFS = [
    (lambda: mitiq_circuit_3q2m(), 2, 3,
     [1.5555555555555578, -0.38888888888888934, -0.38888888888888934, 0.09722222222222215,
      0.027777777777777804, 0.09722222222222232]),
    (lambda: mitiq_circuit1(), 2, 2,
     [2.4062499999999956, -0.6874999999999987, -0.6874999999999987, -0.6874999999999987,
      0.15624999999999956, 0.06249999999999997, 0.06249999999999997, 0.15624999999999956,
      0.06249999999999997, 0.15624999999999956]),
]


@pytest.mark.parametrize("make,degree,k,expected", MITIQ_COEFFS)
def test_coefficients_equal_mitiq_tests(make, degree, k, expected):
    assert L.richardson_coefficients(make(), degree, k) == pytest.approx(expected, abs=1e-12)


# Mitiq 1.2.0 multivariate_richardson_coefficients(sample, degree, k, num_chunks), as repr
MITIQ_SAMPLE_COEFFS = [
    (1, 1, None, [3.5] + [-0.5] * 5),
    (2, 2, 2, [1.875, -0.625, -0.625, 0.15625, 0.0625, 0.15625]),
    (3, 1, 3, [6.5625, -3.9375, -3.9375, -3.9375, 1.6875, 1.125, 1.125, 1.6875, 1.125, 1.6875,
               -0.3125, -0.1875, -0.1875, -0.1875, -0.125, -0.1875, -0.3125, -0.1875, -0.1875,
               -0.3125]),
    (2, 3, None, [2.5972222222222223] + [-0.4722222222222222] * 5
     + [0.09722222222222222, 0.027777777777777776, 0.027777777777777776,
        0.027777777777777776, 0.027777777777777776, 0.09722222222222222,
        0.027777777777777776, 0.027777777777777776, 0.027777777777777776,
        0.09722222222222222, 0.027777777777777776, 0.027777777777777776,
        0.09722222222222222, 0.027777777777777776, 0.09722222222222222]),
]


@pytest.mark.parametrize("degree,k,n,expected", MITIQ_SAMPLE_COEFFS)
def test_coefficients_equal_mitiq_output(degree, k, n, expected):
    assert L.richardson_coefficients(sample(), degree, k, n) == expected
    assert len(L.scale_factor_vectors(sample(), degree, k, n)) == len(expected)


@pytest.mark.parametrize("degree,k,n", [(1, 1, None), (2, 1, None), (2, 2, 2), (3, 1, 3),
                                        (2, 3, 4)])
def test_coefficients_are_the_first_row_of_the_inverse_sample_matrix(degree, k, n):
    """The weights ``w`` solve ``M^T w = e_0``: the fitted polynomial's value at zero noise is
    its constant term, the first monomial."""
    m = L.sample_matrix(sample(), degree, k, n)
    size = len(m)
    mt = [[float(m[i][j]) for i in range(size)] for j in range(size)]
    w = Z._solve(mt, [1.0] + [0.0] * (size - 1))
    assert L.richardson_coefficients(sample(), degree, k, n) == pytest.approx(w, abs=1e-9)
    assert sum(w) == pytest.approx(1.0)


def test_coefficients_large_determinant_and_overflow():
    """Mitiq's ``test_lre_coefficients_large_determinant`` and ``..._overflow``."""
    c = Circuit(1)
    for _ in range(7):
        c.x(0)
    c.measure(0)
    w = L.richardson_coefficients(c, 5, 3, 4)
    assert len(w) == 126 and sum(w) == pytest.approx(1.0)
    vectors = L.scale_factor_vectors(c, 5, 3, 4)
    moment = sum(wi * a ** 2 * b * cc * d for wi, (a, b, cc, d) in zip(w, vectors))
    assert moment == pytest.approx(0.0, abs=1e-9)
    one = Circuit(1); one.x(0)
    with pytest.raises(OverflowError, match="LRE coefficient"):
        L.richardson_coefficients(one, 1050, 1)


def test_chunks_equal_mitiq():
    # Mitiq 1.2.0 _get_chunks(sample, 2): moments [H S], [CNOT], [Rz T] | [CZ], [Rx]
    parts = L.chunks(sample(), 2)
    assert [sorted(i.name for i in p) for p in parts] == [
        ["cx", "h", "rz", "s", "t"], ["cz", "rx"]]
    # Mitiq's test_layers_with_chunking: 9 moments in 4 chunks are 3, 2, 2, 2
    c = mitiq_circuit1()
    triple = Circuit(3)
    for _ in range(3):
        for ins in c:
            triple.append(ins.name, ins.qubits, ins.params)
    assert len(Z.moments(triple)) == 9
    sizes = [len(Z.moments(_as_circuit(p))) for p in L.chunks(triple, 4)]
    assert sizes == [3, 2, 2, 2]
    assert len(L.chunks(triple, 1)) == 1 and len(L.chunks(triple, 5)) == 5
    with pytest.raises(ValueError, match="greater than or equal to 1"):
        L.chunks(sample(), 0)
    with pytest.raises(ValueError, match="cannot be greater"):
        L.chunks(sample(), 6)


def _as_circuit(instructions, n=3):
    c = Circuit(n)
    for ins in instructions:
        c.append(ins.name, ins.qubits, ins.params)
    return c


# Mitiq 1.2.0 multivariate_layer_scaling(sample, 1, 1, 2) with fold_gates_at_random (the
# default) and with fold_global, written as each qubit's gates
H, S, T = ("h", ()), ("s", ()), ("t", ())
CX, CZ = ("cx", ()), ("cz", ())
RZ, RZI, RX, RXI = ("rz", (0.3,)), ("rz", (-0.3,)), ("rx", (-0.7,)), ("rx", (0.7,))
MITIQ_SCALED = {
    (1, 1): {0: [H, CX, T], 1: [CX, RZ, CZ], 2: [S, CZ, RX]},
    (3, 1): {0: [H, H, H, CX, CX, CX, T, ("tdg", ()), T],
             1: [CX, CX, CX, RZ, RZI, RZ, CZ], 2: [S, ("sdg", ()), S, CZ, RX]},
    (1, 3): {0: [H, CX, T], 1: [CX, RZ, CZ, CZ, CZ], 2: [S, CZ, CZ, CZ, RX, RXI, RX]},
}
MITIQ_SCALED_GLOBAL = {
    (1, 1): MITIQ_SCALED[(1, 1)],
    (3, 1): {0: [H, CX, T, ("tdg", ()), CX, H, H, CX, T],
             1: [CX, RZ, RZI, CX, CX, RZ, CZ], 2: [S, ("sdg", ()), S, CZ, RX]},
    (1, 3): {0: [H, CX, T], 1: [CX, RZ, CZ, CZ, CZ], 2: [S, CZ, RX, RXI, CZ, CZ, RX]},
}


@pytest.mark.parametrize("folding,expected", [("random", MITIQ_SCALED),
                                              ("global", MITIQ_SCALED_GLOBAL)])
def test_layer_scaling_equals_mitiq(folding, expected):
    scaled = L.layer_scaling(sample(), 1, 1, 2, folding=folding)
    assert len(scaled) == 3
    for vector, circuit in zip(L.scale_factor_vectors(sample(), 1, 1, 2), scaled):
        assert per_qubit(circuit) == expected[vector]


@pytest.mark.parametrize("degree,k,n", [(1, 1, None), (2, 1, 2), (2, 2, 3)])
def test_layer_scaling_keeps_the_exact_unitary(degree, k, n):
    c = sample()
    u = c.to_matrix()
    scaled = L.layer_scaling(c, degree, k, n)
    assert len(scaled) == math.comb(len(L.chunks(c, n)) + degree, degree)
    for s, v in zip(scaled, L.scale_factor_vectors(c, degree, k, n)):
        assert G.allclose(s.to_matrix(), u, 1e-12)
        # each chunk's gates are multiplied by its scale factor
        sizes = [len(p) for p in L.chunks(c, n)]
        assert len(s) == sum(a * b for a, b in zip(sizes, v))


def test_layer_scaling_keeps_measurements_and_checks_arguments():
    c = sample(); c.measure_all()
    for s in L.layer_scaling(c, 1, 1, 2):
        assert [i.name for i in s][-3:] == ["measure"] * 3
    with pytest.raises(ValueError, match="degree"):
        L.layer_scaling(sample(), 0, 1)
    with pytest.raises(ValueError, match="Fold multiplier"):
        L.sample_matrix(sample(), 1, 0)
    with pytest.raises(ValueError, match="folding"):
        L.layer_scaling(sample(), 1, 1, folding="layer")


def test_combine_is_exact_for_polynomials_of_the_degree():
    """A polynomial of total degree <= d in the layer scales is extrapolated exactly."""
    c = sample()
    vectors = L.scale_factor_vectors(c, 2, 1, 3)

    def f(a, b, cc):
        return 0.9 - 0.02 * a - 0.03 * b + 0.001 * a * cc + 0.004 * b * b - 0.01 * cc

    values = [f(*v) for v in vectors]
    assert L.combine(values, c, 2, 1, 3) == pytest.approx(0.9, abs=1e-12)
    with pytest.raises(ValueError, match="values are needed"):
        L.combine(values[:-1], c, 2, 1, 3)


@pytest.mark.parametrize("degree,k,n", [(1, 1, None), (2, 1, 2), (2, 2, 3)])
def test_lre_on_heron_moves_toward_the_ideal_value(degree, k, n):
    dev = D.get("ibm_system_two_heron")
    r = L.lre(bell_like(), dev, [0, 1], degree, k, n, virtual=["rz"])
    assert r.ideal == pytest.approx(-1.0, abs=1e-12)
    assert sum(r.weights) == pytest.approx(1.0)
    assert r.vectors[0] == (1,) * len(r.vectors[0])
    assert abs(r.zero_noise - r.ideal) < abs(r.unmitigated - r.ideal) / 5
    text = L.report(r)
    assert "LRE at 0" in text and "ideal" in text


def test_lre_readout_and_native_check():
    dev = D.get("ibm_system_two_heron")
    plain = L.lre(bell_like(), dev, [0, 1], virtual=["rz"])
    read = L.lre(bell_like(), dev, [0, 1], virtual=["rz"], readout=True)
    assert abs(read.values[0]) < abs(plain.values[0])
    with pytest.raises(ValueError):
        L.lre(sample(), dev, [0])  # h is not native on Heron

"""Zero-noise extrapolation: folding and extrapolators checked against Mitiq 1.2.0.

Sources. Grok's ZNE report (grok-research PR #160, ``investigacion/eze-os/2026-12-31-zne.md``),
re-read by Claude on 2026-12-29 in the PyPI wheels: Mitiq 1.2.0 (2026-12-21),
``mitiq/zne/scaling/folding.py`` and ``mitiq/zne/inference.py``, and qiskit-ibm-runtime 0.53.0,
``options/zne_options.py`` (``noise_factors`` default ``(1, 3, 5)``, ``extrapolator`` default
``("exponential", "linear")``, ``amplifier`` default ``"gate_folding"``, 2-qubit gate folding).

Reference values below were produced on 2026-12-29 by Mitiq 1.2.0 itself (with cirq-core 1.6):
``fold_global`` on the 7-gate circuit of :func:`sample` (one operation per moment, so Mitiq's
operation order is the gate order), ``_create_fold_mask`` with the given seeds (the ``order`` is
``numpy.random.RandomState(seed).shuffle`` of the indices, which is what Mitiq uses), and the
``extrapolate`` static methods of ``RichardsonFactory``, ``LinearFactory``, ``PolyFactory`` and
``ExpFactory`` (asymptote given). All matched: folds exactly, extrapolations to 6e-15.
"""
import math

import pytest

from ezeos import devices as D
from ezeos import gates as G
from ezeos import zne as Z
from ezeos.circuit import Circuit


def sample():
    c = Circuit(3)
    c.h(0); c.cx(0, 1); c.rz(0.3, 1); c.s(2); c.cz(1, 2); c.t(0); c.rx(-0.7, 2)
    return c


def seq(c):
    return [(i.name, i.qubits) + ((round(i.params[0], 12),) if i.params else ()) for i in c]


BASE = [("h", (0,)), ("cx", (0, 1)), ("rz", (1,), 0.3), ("s", (2,)), ("cz", (1, 2)),
        ("t", (0,)), ("rx", (2,), -0.7)]
INV = [("rx", (2,), 0.7), ("tdg", (0,)), ("cz", (1, 2)), ("sdg", (2,)), ("rz", (1,), -0.3),
       ("cx", (0, 1)), ("h", (0,))]

# Mitiq 1.2.0 fold_global(sample(), s), as lengths and the expected sequences
MITIQ_GLOBAL = {
    1: BASE,
    1.5: BASE + INV[:2] + BASE[-2:],
    2: BASE + INV[:4] + BASE[-4:],
    2.6: BASE + INV[:6] + BASE[-6:],
    3: BASE + INV + BASE,
    3.7: BASE + INV + BASE + INV[:2] + BASE[-2:],
    4.2: BASE + INV + BASE + INV[:4] + BASE[-4:],
    5: BASE + INV + BASE + INV + BASE,
}

W7 = [0.99, 0.9801, 0.99, 0.99, 0.9801, 0.99, 0.99]
# (weights, scale, order = RandomState(seed).shuffle, Mitiq's _create_fold_mask(w, s, seed))
MITIQ_MASKS = [
    (W7, 2.0, [6, 2, 1, 3, 0, 5, 4], [0, 1, 1, 0, 0, 0, 1]),                       # seed 0
    (W7, 3.7, [2, 5, 0, 6, 3, 1, 4], [1, 1, 2, 1, 1, 2, 1]),                       # seed 7
    ([1.0, 0.5, 2.0, 0.0], 4, [3, 1, 0, 2], [2, 2, 1, 0]),                         # seed 3
    ([0, 1, 0, 0, 1, 0, 0], 2.0, [2, 5, 4, 6, 3, 0, 1], [0, 0, 0, 0, 1, 0, 0]),    # seed 11
    ([0, 1, 0, 0, 1, 0, 1, 1, 0, 1], 4.3, [9, 5, 2, 4, 7, 1, 0, 8, 6, 3],
     [0, 1, 0, 0, 2, 0, 1, 2, 0, 2]),                                               # seed 5
]

XS3, YS3 = [1.0, 3.0, 5.0], [0.81, 0.62, 0.49]
XS4, YS4 = [1.0, 1.5, 2.0, 3.0], [-0.91, -0.86, -0.83, -0.74]
MITIQ_EXTRAP = [
    (lambda: Z.richardson(XS3, YS3), 0.9274999999999999),
    (lambda: Z.linear(XS3, YS3), 0.880000000000001),
    (lambda: Z.richardson(XS4, YS4), -1.160000000000003),
    (lambda: Z.linear(XS4, YS4), -0.9914285714285711),
    (lambda: Z.polynomial(XS4, YS4, 2), -0.9881818181818172),
    (lambda: Z.exponential(XS3, YS3, 0.0), 0.9153376316785647),
    (lambda: Z.exponential(XS3, YS3, 0.2), 0.9344511635853427),
    (lambda: Z.exponential(XS4, YS4, 0.0), -1.0075718250998034),
]


@pytest.mark.parametrize("scale", sorted(MITIQ_GLOBAL))
def test_fold_global_equals_mitiq(scale):
    folded = Z.fold_global(sample(), scale)
    assert seq(folded) == MITIQ_GLOBAL[scale]


@pytest.mark.parametrize("scale", [1, 1.5, 2.6, 3, 4.2])
def test_folding_keeps_the_exact_unitary(scale):
    c = sample()
    u = c.to_matrix()
    assert G.allclose(Z.fold_global(c, scale).to_matrix(), u, 1e-12)
    assert G.allclose(Z.fold_gates_at_random(c, scale, seed=1).to_matrix(), u, 1e-12)


@pytest.mark.parametrize("w,scale,order,mask", MITIQ_MASKS)
def test_fold_mask_equals_mitiq(w, scale, order, mask):
    assert Z.fold_mask(w, scale, order=order) == mask


def test_fold_mask_odd_scales_are_uniform_and_skip_zero_weights():
    assert Z.fold_mask([1, 0, 1], 3) == [1, 0, 1]
    assert Z.fold_mask([1, 0, 1], 5, seed=4) == [2, 0, 2]
    with pytest.raises(ValueError):
        Z.fold_mask([1, 1], 2, order=[0, 0])


def test_default_and_two_qubit_weights():
    c = sample()
    assert Z.default_weights(c) == [0.99 ** len(i.qubits) for i in c]
    assert Z.two_qubit_weights(c) == [0, 1, 0, 0, 1, 0, 0]
    folded = Z.fold_gates_at_random(c, 3, weights=Z.two_qubit_weights(c))
    assert folded.count_ops()["cx"] == 3 and folded.count_ops()["cz"] == 3
    assert folded.count_ops()["h"] == 1


def test_apply_fold_mask_and_noise_scale():
    c = sample()
    folded = Z.apply_fold_mask(c, [0, 1, 0, 0, 0, 0, 2])
    assert seq(folded) == (BASE[:2] + [INV[5], BASE[1]] + BASE[2:] + [INV[0], BASE[6]] * 2)
    assert Z.noise_scale(c, folded) == pytest.approx(13 / 7)
    with pytest.raises(ValueError):
        Z.apply_fold_mask(c, [1, 2])


def test_measurements_are_kept_at_the_end_and_resets_refused():
    c = sample()
    c.measure(0)
    folded = Z.fold_global(c, 3)
    assert folded.instructions[-1].name == "measure" and len(folded) == 22
    bad = sample()
    bad.measure(1)
    bad.x(1)
    with pytest.raises(ValueError):
        Z.fold_global(bad, 3)
    r = Circuit(1)
    r.reset(0)
    with pytest.raises(ValueError):
        Z.fold_global(r, 3)
    with pytest.raises(ValueError):
        Z.fold_global(sample(), 0.5)


@pytest.mark.parametrize("fn,expected", MITIQ_EXTRAP)
def test_extrapolators_equal_mitiq(fn, expected):
    assert fn() == pytest.approx(expected, abs=1e-12)


def test_extrapolators_on_exact_models():
    xs = [1.0, 2.0, 3.0, 4.0]
    cubic = [2 - 0.3 * x + 0.05 * x ** 2 - 0.01 * x ** 3 for x in xs]
    assert Z.richardson(xs, cubic) == pytest.approx(2.0, abs=1e-12)
    assert Z.polynomial(xs, [3 - 2 * x for x in xs], 1) == pytest.approx(3.0)
    decay = [0.8 * math.exp(-0.15 * x) for x in xs]
    assert Z.exponential(xs, decay) == pytest.approx(0.8, abs=1e-12)
    rising = [0.5 - 0.4 * math.exp(-0.3 * x) for x in xs]
    assert Z.exponential(xs, rising, asymptote=0.5) == pytest.approx(0.1, abs=1e-12)
    assert Z.fallback([3, 1, 5], [0.2, 0.9, 0.1]) == 0.9


def test_extrapolate_by_name_and_errors():
    assert Z.extrapolate("polynomial_degree_2", XS4, YS4) == pytest.approx(-0.9881818181818172)
    assert Z.extrapolate("linear", XS3, YS3) == pytest.approx(0.88)
    assert Z.extrapolate("exponential", XS3, YS3) == pytest.approx(0.9153376316785647)
    for bad in ("polynomial_degree_8", "spline"):
        with pytest.raises(ValueError):
            Z.extrapolate(bad, XS3, YS3)
    with pytest.raises(ValueError):
        Z.polynomial(XS3, YS3, 3)
    with pytest.raises(ValueError):
        Z.richardson([1, 1], [0.5, 0.4])


def test_ibm_defaults():
    assert Z.IBM_NOISE_FACTORS == (1, 3, 5)
    assert Z.IBM_EXTRAPOLATORS == ("exponential", "linear")
    assert Z.IBM_AMPLIFIER == "gate_folding"


def test_z_expectation():
    assert Z.z_expectation([1, 0, 0, 0], [0, 1]) == 1
    assert Z.z_expectation([0, 1, 0, 0], [0]) == -1
    assert Z.z_expectation([0, 1, 0, 0], [1]) == 1
    assert Z.z_expectation([0.5, 0, 0, 0.5], [0, 1]) == 1


def bell_like():
    c = Circuit(2)
    c.sx(0); c.cz(0, 1); c.sx(1); c.rz(0.3, 1); c.cz(0, 1); c.sx(0)
    return c


@pytest.mark.parametrize("extrapolator", ["richardson", "linear", "exponential"])
@pytest.mark.parametrize("folding", ["global", "random", "random_2q"])
def test_zne_on_heron_moves_toward_the_ideal_value(extrapolator, folding):
    dev = D.get("ibm_system_two_heron")
    r = Z.zne(bell_like(), dev, [0, 1], extrapolator=extrapolator, folding=folding, seed=3,
              virtual=["rz"])
    assert r.ideal == pytest.approx(-1.0, abs=1e-12)
    # noise grows with the scale factor
    assert abs(r.values[0]) > abs(r.values[1]) > abs(r.values[2])
    error, raw = abs(r.zero_noise - r.ideal), abs(r.unmitigated - r.ideal)
    if folding == "random_2q":
        # only the CZs are amplified: 1q errors and idle relaxation stay at scale 1, so the
        # extrapolation removes only part of the error
        assert raw / 5 < error < raw
    else:
        assert error < raw / 5
    assert "ideal" in Z.report(r)


def test_zne_with_readout_and_errors():
    dev = D.get("ibm_system_two_heron")
    plain = Z.zne(bell_like(), dev, [0, 1], virtual=["rz"])
    read = Z.zne(bell_like(), dev, [0, 1], virtual=["rz"], readout=True)
    assert abs(read.values[0]) < abs(plain.values[0])
    with pytest.raises(ValueError):
        Z.zne(sample(), dev, [0])  # h is not native on Heron
    with pytest.raises(ValueError):
        Z.zne(bell_like(), dev, [0], folding="layer", virtual=["rz"])

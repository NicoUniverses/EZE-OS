"""Readout asymmetry: IBM's ``prob_meas0_prep1`` / ``prob_meas1_prep0`` and the readout channel of
``ezeos.density``.

Sources. Catalog pairs are medians over all qubits of the ``props_<name>.json`` files of
qiskit-ibm-runtime (kingston and boston identical in 0.52.1 and 0.53.0, miami from 0.52.1, phoenix
from 0.53.0), recomputed by EZE OS on 2026-12-28 from the PyPI wheels; Grok's readout report
(grok-research PR #158) gives the same kingston and phoenix medians. Reference model: Qiskit Aer
0.18.4, ``basic_device_readout_errors`` and ``ReadoutError``. Checked on 2026-12-28: the matrix
equals Aer's ``ReadoutError.probabilities`` exactly, the per-qubit composition equals the Kronecker
product to 6e-17, and 2,000,000 ``AerSimulator`` shots of H(0) X(2) with three different readout
errors fall within 1.1 standard deviations of :func:`apply_readout` on every outcome.
"""
import random

import pytest

from ezeos import calibration as C
from ezeos import density as Dn
from ezeos import devices as D
from ezeos.circuit import Circuit

# medians (P(0|1), P(1|0)) per catalog entry, as recomputed from the wheels on 2026-12-28
PUBLISHED = {
    "ibm_system_two_heron": (0.011474609375, 0.0087890625),    # ibm_kingston, 2026-04-15
    "ibm_heron_r3": (0.0048828125, 0.00390625),                 # ibm_boston, 2026-04-17
    "ibm_nighthawk": (0.02001953125, 0.0157470703125),          # ibm_miami, 2026-04-17
    "ibm_nighthawk_r2": (0.00732421875, 0.001708984375),        # ibm_phoenix, 2026-11-22
}


def random_probs(n, seed):
    rng = random.Random(seed)
    p = [rng.random() for _ in range(1 << n)]
    s = sum(p)
    return [x / s for x in p]


@pytest.mark.parametrize("key,pair", sorted(PUBLISHED.items()))
def test_catalog_pairs(key, pair):
    dev = D.get(key)
    assert dev.readout_flips() == pair
    # on IBM's snapshots |0> is read better than |1> (relaxation during the readout pulse)
    assert pair[0] > pair[1]
    # same order of magnitude as the symmetric readout_error median, which is a separate figure
    assert 0.5 < (pair[0] + pair[1]) / 2 / (1 - dev.fidelity_readout) < 2


def test_readout_flips_fallback_and_absence():
    novera = D.get("rigetti_novera")
    if novera.fidelity_readout is not None:
        e = 1 - novera.fidelity_readout
        assert novera.readout_flips() == (e, e)
    unpublished = [d for d in D.unique() if d.fidelity_readout is None and d.readout_p0_given_1 is None]
    assert unpublished and all(d.readout_flips() is None for d in unpublished)
    with pytest.raises(ValueError, match="no readout error"):
        Dn.device_readout(unpublished[0], 1)


def test_device_rejects_half_or_impossible_pair():
    import dataclasses
    base = D.get("ibm_heron_r3")
    with pytest.raises(ValueError, match="go together"):
        dataclasses.replace(base, readout_p1_given_0=None)
    with pytest.raises(ValueError, match="< 1"):
        dataclasses.replace(base, readout_p0_given_1=0.6, readout_p1_given_0=0.5)
    with pytest.raises(ValueError, match=">= 0"):
        dataclasses.replace(base, readout_p0_given_1=-0.1)


def test_readout_matrix_is_aer_convention():
    m = Dn.readout_matrix(0.02, 0.01)
    # rows: prepared 0 / 1; columns: recorded 0 / 1 (qiskit_aer.noise.ReadoutError)
    assert m == [[0.99, 0.01], [0.02, 0.98]]
    assert all(sum(row) == pytest.approx(1.0) for row in m)
    with pytest.raises(ValueError):
        Dn.readout_matrix(0.5, 0.5)
    with pytest.raises(ValueError):
        Dn.readout_matrix(-0.01, 0.1)


def kron_apply(probs, mats):
    """Reference: the full 2**n x 2**n Kronecker product, qubit 0 the lowest bit."""
    n = len(mats)
    out = [0.0] * (1 << n)
    for i, p in enumerate(probs):
        for j in range(1 << n):
            w = 1.0
            for q, m in enumerate(mats):
                w *= m[(i >> q) & 1][(j >> q) & 1]
            out[j] += p * w
    return out


def test_apply_readout_equals_kronecker_product():
    mats = [Dn.readout_matrix(0.02, 0.01), Dn.readout_matrix(0.05, 0.003),
            Dn.readout_matrix(0.011, 0.0088)]
    p = random_probs(3, 1)
    got = Dn.apply_readout(p, mats)
    assert got == pytest.approx(kron_apply(p, mats), abs=1e-15)
    assert sum(got) == pytest.approx(1.0, abs=1e-15)


def test_apply_readout_basis_states_by_hand():
    mats = [Dn.readout_matrix(0.1, 0.02), Dn.readout_matrix(0.2, 0.05)]
    # prepared |q1 q0> = |10> (index 2): qubit 1 flips to 0 with 0.2, qubit 0 flips to 1 with 0.02
    got = Dn.apply_readout([0, 0, 1, 0], mats)
    assert got == pytest.approx([0.2 * 0.98, 0.2 * 0.02, 0.8 * 0.98, 0.8 * 0.02])


def test_apply_readout_checks_sizes():
    with pytest.raises(ValueError, match="probabilities"):
        Dn.apply_readout([0.5, 0.5], [Dn.readout_matrix(0.01, 0.01)] * 2)


def test_mitigation_inverts_readout_exactly():
    mats = [Dn.readout_matrix(*PUBLISHED[k]) for k in sorted(PUBLISHED)]
    p = random_probs(4, 7)
    noisy = Dn.apply_readout(p, mats)
    assert noisy != pytest.approx(p, abs=1e-6)
    assert Dn.mitigate_readout(noisy, mats) == pytest.approx(p, abs=1e-14)


def test_mitigation_of_sampled_frequencies_can_go_negative():
    mats = [Dn.readout_matrix(0.05, 0.05)]
    # a perfect |0> sampled with no flips is "too good" for a 5 % readout error
    assert Dn.mitigate_readout([1.0, 0.0], mats)[1] < 0


def test_mitigation_rejects_singular_matrix():
    with pytest.raises(ValueError, match="invertible"):
        Dn.mitigate_readout([0.5, 0.5], [[[0.5, 0.5], [0.5, 0.5]]])


def test_density_matrix_measured_probabilities():
    dm = Dn.DensityMatrix(2)
    mats = Dn.device_readout(D.get("ibm_nighthawk_r2"), 2)
    p01, p10 = PUBLISHED["ibm_nighthawk_r2"]
    got = dm.measured_probabilities(mats)
    assert got == pytest.approx([(1 - p10) ** 2, p10 * (1 - p10), p10 * (1 - p10), p10 ** 2])


def test_noisy_probabilities_chains_readout_on_the_device_model():
    dev = D.get("ibm_heron_r3")
    c = Circuit(2).x(0).x(1)
    dm = Dn.run(c, dev, during_gates=True, gate_errors=True)
    expected = Dn.apply_readout(dm.probabilities(), Dn.device_readout(dev, 2))
    got = Dn.noisy_probabilities(c, dev)
    assert got == pytest.approx(expected, abs=1e-15)
    # |11> is read worse than the state alone gives, mostly through P(0|1)
    assert got[3] < dm.probabilities()[3]
    p01 = PUBLISHED["ibm_heron_r3"][0]
    assert got[3] == pytest.approx(dm.probabilities()[3] * (1 - p01) ** 2, rel=1e-2)


PROPS = {
    "backend_name": "fake_two", "last_update_date": "2026-11-22T06:00:00+02:00",
    "qubits": [
        [{"name": "readout_error", "value": 0.015, "unit": ""},
         {"name": "prob_meas0_prep1", "value": 0.02, "unit": ""},
         {"name": "prob_meas1_prep0", "value": 0.01, "unit": ""}],
        [{"name": "readout_error", "value": 0.005, "unit": ""},
         {"name": "prob_meas0_prep1", "value": 0.008, "unit": ""},
         {"name": "prob_meas1_prep0", "value": 0.004, "unit": ""}],
        [{"name": "readout_error", "value": 0.03, "unit": ""}],
    ],
    "gates": [],
}


def test_calibration_reads_the_pair_and_its_medians():
    cal = C.from_properties(PROPS)
    assert cal.p0_given_1 == {0: 0.02, 1: 0.008}      # qubit 2 reports no pair
    assert cal.p1_given_0 == {0: 0.01, 1: 0.004}
    m = cal.medians()
    assert m["p0_given_1"] == pytest.approx(0.014) and m["p1_given_0"] == pytest.approx(0.007)
    report = C.report(cal)
    assert "P(0|1)" in report and "P(1|0)" in report


def test_apply_copies_pair_or_drops_a_stale_one():
    dev = D.get("ibm_heron_r3")
    fresh = C.apply(dev, C.from_properties(PROPS))
    assert fresh.readout_flips() == pytest.approx((0.014, 0.007))
    symmetric_only = dict(PROPS, qubits=[[{"name": "readout_error", "value": 0.02, "unit": ""}]])
    sym = C.apply(dev, C.from_properties(symmetric_only))
    assert sym.readout_p0_given_1 is None
    assert sym.readout_flips() == pytest.approx((0.02, 0.02))
    empty = C.apply(dev, C.from_properties({"qubits": [], "gates": []}))
    assert empty.readout_flips() == dev.readout_flips()

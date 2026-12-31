"""Moment-wise ZNE scaling checked against Mitiq 1.2.0: layer folding and identity insertion.

Sources. Grok's report on Mitiq's layer scaling (grok-research PR #166,
``investigacion/eze-os/2027-01-02-zne-escalado.md``), checked by Claude against the PyPI wheel
of Mitiq 1.2.0 (2026-12-21): ``mitiq/zne/scaling/layer_scaling.py`` (``layer_folding``,
``get_layer_folding``: ``num_folds = (scale_factor - 1) // 2``) and
``mitiq/zne/scaling/identity_insertion.py`` (``_calculate_id_layers``: ``int(scale_factor - 1)``
uniform layers, ``int(depth * (scale_factor - 1 - uniform))`` partial layers placed with
``random.sample``; identity layer on ``all_qubits()``; scale factor below 1 refused).

Reference values below were produced on 2026-12-31 by Mitiq 1.2.0 itself (cirq-core 1.8.0) on
the circuit of :func:`sample` built with Cirq's default ``EARLIEST`` insertion: its moments,
``layer_folding(c, [1, 0, 2, 0, 1])``, ``get_layer_folding(2)(c, 5)``,
``get_layer_folding(0)(c, 4)``, ``_calculate_id_layers`` and ``insert_id_layers(c, 2.6)`` after
``random.seed(0)`` and ``random.seed(7)``. All matched exactly.
"""
import random

import pytest

from ezeos import devices as D
from ezeos import gates as G
from ezeos import zne as Z
from ezeos.circuit import Circuit

from test_zne import bell_like, sample


def names(layer):
    return sorted((i.name, i.qubits) for i in layer)


def chunks(circuit, sizes):
    """The emitted gates cut into Mitiq's moment sizes (ezeos circuits are flat lists, so
    re-layering would let an ``id`` slide into an idle slot of an earlier moment)."""
    gates = [i for i in circuit if i.name not in ("measure", "barrier")]
    assert len(gates) == sum(sizes)
    out, k = [], 0
    for n in sizes:
        out.append(gates[k:k + n])
        k += n
    return out


# Mitiq 1.2.0: [[sorted (gate, qubits)] per moment] of the sample circuit
MOMENTS = [[("h", (0,)), ("s", (2,))], [("cx", (0, 1))], [("rz", (1,)), ("t", (0,))],
           [("cz", (1, 2))], [("rx", (2,))]]


def test_moments_equal_cirq_earliest():
    assert [names(m) for m in Z.moments(sample())] == [sorted(m) for m in MOMENTS]


def test_layer_folding_equals_mitiq():
    out = Z.moments(Z.layer_folding(sample(), [1, 0, 2, 0, 1]))
    m0, inv0 = [("h", (0,)), ("s", (2,))], [("h", (0,)), ("sdg", (2,))]
    m2, inv2 = [("rz", (1,)), ("t", (0,))], [("rz", (1,)), ("tdg", (0,))]
    m4 = [("rx", (2,))]
    assert [names(m) for m in out] == [
        m0, inv0, m0, [("cx", (0, 1))], m2, sorted(inv2), m2, sorted(inv2), m2,
        [("cz", (1, 2))], m4, m4, m4]
    # the inverse moment really inverts: rz(0.3) -> rz(-0.3), rx(-0.7) -> rx(0.7)
    rz = [i.params[0] for m in out for i in m if i.name == "rz"]
    assert rz == pytest.approx([0.3, -0.3, 0.3, -0.3, 0.3])
    rx = [i.params[0] for m in out for i in m if i.name == "rx"]
    assert rx == pytest.approx([-0.7, 0.7, -0.7])


def test_fold_layer_equals_get_layer_folding():
    out5 = [names(m) for m in Z.moments(Z.fold_layer(sample(), 2, 5))]
    assert len(out5) == 9 and [len(m) for m in out5] == [2, 1, 2, 2, 2, 2, 2, 1, 1]
    assert out5[3] == sorted([("rz", (1,)), ("tdg", (0,))])
    # (4 - 1) // 2 = 1 fold: a scale of 4 behaves like 3
    out4 = Z.moments(Z.fold_layer(sample(), 0, 4))
    assert [len(m) for m in out4] == [2, 2, 2, 1, 2, 1, 1]
    assert names(out4[1]) == [("h", (0,)), ("sdg", (2,))]
    assert ([names(m) for m in Z.moments(Z.fold_layer(sample(), 1, 1))]
            == [sorted(m) for m in MOMENTS])
    with pytest.raises(ValueError):
        Z.fold_layer(sample(), 5, 3)
    with pytest.raises(ValueError):
        Z.fold_layer(sample(), 0, 0.5)
    with pytest.raises(ValueError):
        Z.layer_folding(sample(), [1, 0])
    with pytest.raises(ValueError):
        Z.layer_folding(sample(), [0, 0, -1, 0, 0])


@pytest.mark.parametrize("depth,scale,expected", [
    (5, 1.0, (0, 0)), (5, 2.0, (1, 0)), (5, 2.6, (1, 3)), (5, 3.5, (2, 2)),
    (7, 1.3, (0, 2)), (4, 4.99, (3, 3))])
def test_id_layer_counts_equal_mitiq(depth, scale, expected):
    assert Z.id_layer_counts(depth, scale) == expected


def test_id_layer_counts_refuse_scales_below_one():
    with pytest.raises(ValueError):
        Z.id_layer_counts(5, 0.9)


# insert_id_layers(c, 2.6) after random.seed(seed): sizes of the 13 moments and which are id
ID_REF = {
    0: ([2, 3, 3, 1, 3, 2, 3, 1, 3, 3, 1, 3, 3],
        [False, True, True, False, True, False, True, False, True, True, False, True, True]),
    7: ([2, 3, 1, 3, 3, 2, 3, 3, 1, 3, 3, 1, 3],
        [False, True, False, True, True, False, True, True, False, True, True, False, True]),
}


@pytest.mark.parametrize("seed", sorted(ID_REF))
def test_insert_id_layers_equals_mitiq(seed):
    sizes, is_id = ID_REF[seed]
    out = chunks(Z.insert_id_layers(sample(), 2.6, seed=seed), sizes)
    assert [all(i.name == "id" for i in m) for m in out] == is_id
    # same moments as Mitiq's module-level random.sample after random.seed(seed)
    random.seed(seed)
    picked = random.sample(range(5), 3)
    explicit = Z.insert_id_layers(sample(), 2.6, extra=picked)
    assert explicit.instructions == Z.insert_id_layers(sample(), 2.6, seed=seed).instructions


def test_insert_id_layers_uses_only_the_used_qubits_and_keeps_measurements():
    c = Circuit(3)
    c.h(0); c.cx(0, 2)
    out = chunks(Z.insert_id_layers(c, 2.0), [1, 2, 1, 2])
    # Mitiq: [[H 0], [I 0, I 2], [CNOT 0 2], [I 0, I 2]]
    assert [names(m) for m in out] == [[("h", (0,))], [("id", (0,)), ("id", (2,))],
                                       [("cx", (0, 2))], [("id", (0,)), ("id", (2,))]]
    m = sample()
    m.measure_all()
    scaled = Z.insert_id_layers(m, 2.0)
    assert [i.name for i in scaled.instructions[-3:]] == ["measure"] * 3
    assert sum(1 for i in scaled if i.name == "id") == 5 * 3
    with pytest.raises(ValueError):
        Z.insert_id_layers(sample(), 2.6, extra=[0, 1])  # 3 moments are needed
    with pytest.raises(ValueError):
        Z.insert_id_layers(sample(), 2.6, extra=[0, 1, 9])


@pytest.mark.parametrize("make", [
    lambda c: Z.layer_folding(c, [1, 2, 0, 1, 3]),
    lambda c: Z.fold_layer(c, 3, 7),
    lambda c: Z.insert_id_layers(c, 3.4, seed=1)])
def test_moment_scaling_keeps_the_exact_unitary(make):
    c = sample()
    assert G.allclose(make(c).to_matrix(), c.to_matrix(), 1e-12)


@pytest.mark.parametrize("folding", ["identity", "layer"])
def test_zne_with_moment_scaling_on_heron(folding):
    dev = D.get("ibm_system_two_heron")
    r = Z.zne(bell_like(), dev, [0, 1], extrapolator="linear", folding=folding, seed=2,
              virtual=["rz"], layer_index=1)
    assert r.ideal == pytest.approx(-1.0, abs=1e-12)
    assert abs(r.values[0]) > abs(r.values[1]) > abs(r.values[2])
    # only part of the noise is scaled (one moment, or idling without extra gates on the
    # 2q layer), so the extrapolated value improves on the raw one without reaching the ideal
    assert abs(r.zero_noise - r.ideal) < abs(r.unmitigated - r.ideal)

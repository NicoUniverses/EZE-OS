"""Pauli twirling: tables checked against the exact unitaries, IBM's TwirlingOptions rules.

Source. Grok's twirling / dynamical-decoupling report (grok-research PR #162,
``investigacion/eze-os/2027-01-01-twirling-dd.md``), re-read by Claude on 2026-12-30 in the
PyPI wheel of qiskit-ibm-runtime 0.53.0 (``qiskit_ibm_runtime/options/twirling_options.py``):
defaults of ``enable_gates`` / ``enable_measure`` per primitive and resilience level, the
``"auto"`` rules of ``num_randomizations`` / ``shots_per_randomization`` and the four
``strategy`` values with default ``"active-accum"``.
"""
import math
import random

import pytest

from ezeos import density
from ezeos import devices as D
from ezeos import gates as G
from ezeos import timing
from ezeos import twirling as T
from ezeos.circuit import Circuit

CLIFFORDS = [("cx", ()), ("cz", ()), ("cy", ()), ("swap", ()), ("iswap", ()), ("ecr", ()),
             ("rzz", (math.pi / 2,))]


def gate_matrix(name, params=()):
    return Circuit(2).append(name, [0, 1], params).to_matrix()


@pytest.mark.parametrize("name,params", CLIFFORDS)
def test_table_conjugates_every_pauli(name, params):
    table = T.twirl_table(name, params)
    g = gate_matrix(name, params)
    assert sorted(table) == T.pauli_labels(2)
    assert sorted(table.values()) == T.pauli_labels(2)  # a permutation of the Paulis
    for before, after in table.items():
        p = [list(r) for r in T.pauli_matrix(before)]
        q = [list(r) for r in T.pauli_matrix(after)]
        # Q = G P G^dg up to a sign, from the matrices alone
        assert G.equal_up_to_phase(G.matmul(G.matmul(g, p), G.dagger(g)), q)


def test_cx_rules_are_the_textbook_ones():
    t = T.twirl_table("cx")
    # X on the control spreads to the target, Z on the target spreads to the control
    assert (t["XI"], t["IX"], t["ZI"], t["IZ"]) == ("XX", "IX", "ZI", "ZZ")
    assert T.twirl_table("cz")["XI"] == "XZ"
    assert T.twirl_table("swap")["XZ"] == "ZX"


def test_non_clifford_gates_are_refused():
    for name, params in [("rzz", (0.3,)), ("cp", (0.5,)), ("crz", (1.0,))]:
        with pytest.raises(ValueError, match="not a Clifford"):
            T.twirl_table(name, params)
    with pytest.raises(ValueError, match="2-qubit"):
        T.twirl_table("h")
    c = Circuit(2).rzz(0.3, 0, 1).cz(0, 1)
    assert [T.is_twirlable(i) for i in c] == [False, True]


def mixed():
    c = Circuit(4)
    c.h(0); c.cx(0, 1); c.t(2); c.cz(1, 2); c.rx(0.3, 1); c.append("ecr", [0, 1])
    c.barrier(); c.iswap(1, 2); c.s(0); c.rzz(0.3, 0, 2); c.cy(2, 3); c.sx(3)
    return c


@pytest.mark.parametrize("strategy", T.STRATEGIES)
@pytest.mark.parametrize("seed", [0, 1, 7])
def test_twirled_circuit_has_the_same_unitary(strategy, seed):
    c = mixed()
    tw = T.twirl(c, seed=seed, strategy=strategy, enable_measure=False)
    assert G.equal_up_to_phase(tw.circuit.to_matrix(), c.to_matrix())
    assert all(tw.circuit.instructions[k].name in ("x", "y", "z") for k in tw.instant)
    # removing the inserted Paulis gives the original gates back (layer by layer)
    kept = [i for k, i in enumerate(tw.circuit) if k not in tw.instant and i.name != "barrier"]
    assert sorted(map(repr, kept)) == sorted(repr(i) for i in c if i.name != "barrier")


def test_strategies_pick_the_documented_qubits():
    c = Circuit(4)
    c.cx(0, 1); c.cx(1, 2)
    assert T.twirled_qubits(c, "active") == [(0, 1), (1, 2)]
    assert T.twirled_qubits(c, "active-accum") == [(0, 1), (0, 1, 2)]
    assert T.twirled_qubits(c, "active-circuit") == [(0, 1, 2), (0, 1, 2)]
    assert T.twirled_qubits(c, "all") == [(0, 1, 2, 3), (0, 1, 2, 3)]
    assert T.twirled_qubits(Circuit(2).h(0).rzz(0.3, 0, 1)) == []
    with pytest.raises(ValueError):
        T.twirl(c, strategy="every")


def test_idle_paulis_bracket_the_layer():
    c = Circuit(3).cx(0, 1)
    tw = T.twirl(c, seed=5, strategy="all", enable_measure=False)
    names = [i.name for i in tw.circuit]
    first, second = [k for k, n in enumerate(names) if n == "barrier"]
    idle = [tw.circuit.instructions[k] for k in tw.instant
            if tw.circuit.instructions[k].qubits == (2,)]
    # qubit 2 gets the same Pauli before and after the boxed CX (or none at all)
    assert len(idle) in (0, 2)
    if idle:
        assert idle[0].name == idle[1].name
        ks = [k for k in tw.instant if tw.circuit.instructions[k].qubits == (2,)]
        assert ks[0] < names.index("cx") < second < ks[1]
    assert first < names.index("cx") < second


def test_twirling_makes_a_coherent_error_a_pauli_channel():
    # CX followed by a coherent over-rotation; the twirled error is the average of Q E Q^dg
    g = gate_matrix("cx")
    noisy = Circuit(2).cx(0, 1).rx(0.2, 0).rzz(0.1, 0, 1)
    error = G.matmul(noisy.to_matrix(), G.dagger(g))
    raw = T.pauli_transfer_matrix([error])
    labels = T.pauli_labels(2)
    assert max(abs(raw[i][j]) for i in range(16) for j in range(16) if i != j) > 0.05
    effective = []
    for before, after in T.twirl_table("cx").items():
        c = Circuit(2)
        for p, q in zip(before, (0, 1)):
            if p != "I":
                c.append(p.lower(), [q])
        c.extend(noisy)
        for p, q in zip(after, (0, 1)):
            if p != "I":
                c.append(p.lower(), [q])
        effective.append(G.matmul(c.to_matrix(), G.dagger(g)))
    ptm = T.pauli_transfer_matrix(effective)
    for i in range(16):
        for j in range(16):
            if i != j:
                assert abs(ptm[i][j]) < 1e-12, (labels[i], labels[j])
        assert ptm[i][i] == pytest.approx(raw[i][i], abs=1e-12)  # the diagonal is kept
    assert ptm[0][0] == pytest.approx(1.0)


def test_pauli_transfer_matrix_basics():
    ident = T.pauli_transfer_matrix([G.identity(2)])
    assert ident == [[1.0, 0, 0, 0], [0, 1.0, 0, 0], [0, 0, 1.0, 0], [0, 0, 0, 1.0]]
    x = [list(r) for r in T.pauli_matrix("X")]
    flip = T.pauli_transfer_matrix([G.identity(2), x], [0.75, 0.25])
    assert [flip[i][i] for i in range(4)] == pytest.approx([1.0, 1.0, 0.5, 0.5])
    with pytest.raises(ValueError):
        T.pauli_transfer_matrix([G.identity(2)], [0.5])
    with pytest.raises(ValueError):
        T.pauli_matrix("XA")


def test_measurement_twirl_and_untwirl():
    c = Circuit(3).h(0).cx(0, 1)
    c.measure_all()
    flips_seen = set()
    for seed in range(20):
        tw = T.twirl(c, seed=seed, enable_gates=False)
        tail = tw.circuit.instructions[-3:]
        assert [i.name for i in tail] == ["measure"] * 3
        xs = [tw.circuit.instructions[k].qubits[0] for k in tw.instant
              if tw.circuit.instructions[k].name == "x"]
        assert sorted(xs) == list(tw.flips)
        flips_seen.add(tw.flips)
    assert len(flips_seen) > 4
    assert T.untwirl_counts({"001": 10, "110": 5}, [0, 2]) == {"100": 10, "011": 5}
    assert T.untwirl_counts({"00": 1, "01": 2}, [1]) == {"10": 1, "11": 2}
    assert T.untwirl_probabilities([0.1, 0.2, 0.3, 0.4], [1]) == [0.3, 0.4, 0.1, 0.2]
    with pytest.raises(ValueError):
        T.untwirl_counts({"0": 1}, [3])
    with pytest.raises(ValueError):
        T.twirl(Circuit(1).measure(0).x(0))


def test_measurement_twirling_symmetrizes_readout():
    p01, p10 = 0.011474609375, 0.0087890625  # Heron r2 medians (P(0|1), P(1|0))
    m = [density.readout_matrix(p01, p10)]
    for state in ([1.0, 0.0], [0.0, 1.0]):
        plain = density.apply_readout(state, m)
        flipped_state = T.untwirl_probabilities(state, [0])  # X before the measurement
        flipped = T.untwirl_probabilities(density.apply_readout(flipped_state, m), [0])
        avg = [(a + b) / 2 for a, b in zip(plain, flipped)]
        wrong = avg[1] if state[0] else avg[0]
        assert wrong == pytest.approx((p01 + p10) / 2, abs=1e-15)


def test_options_follow_ibm_defaults():
    o = T.TwirlingOptions()
    assert o.strategy == "active-accum"
    assert o.resolved() == (False, True)  # Estimator, default resilience level 1
    assert o.resolved(resilience_level=0) == (False, False)
    assert o.resolved(resilience_level=2) == (True, True)
    assert o.resolved("sampler") == (False, False)
    assert T.TwirlingOptions(enable_gates=True).resolved(resilience_level=0) == (True, False)
    with pytest.raises(ValueError):
        o.resolved(resilience_level=3)
    with pytest.raises(ValueError):
        o.resolved("sampler", resilience_level=1)
    with pytest.raises(ValueError):
        o.resolved("runtime")


def test_auto_randomizations():
    o = T.TwirlingOptions()
    assert o.randomizations(4096) == (32, 128)  # max(64, ceil(4096 / 32)) = 128
    assert o.randomizations(1000) == (16, 64)  # 16 * 64 = 1024 > 1000 shots
    assert o.randomizations(10_000) == (32, 313)
    assert o.randomizations(100, pec=True) == (2, 64)
    assert T.TwirlingOptions(num_randomizations=10).randomizations(1000) == (10, 100)
    assert T.TwirlingOptions(shots_per_randomization=300).randomizations(1000) == (4, 300)
    assert T.TwirlingOptions(num_randomizations=3,
                             shots_per_randomization=7).randomizations(1000) == (3, 7)
    for bad in ({"num_randomizations": 0}, {"shots_per_randomization": "many"},
                {"strategy": "random"}):
        with pytest.raises(ValueError):
            T.TwirlingOptions(**bad)
    with pytest.raises(ValueError):
        o.randomizations(0)


def bell_like():
    c = Circuit(2)
    c.sx(0); c.cz(0, 1); c.sx(1); c.rz(0.3, 1); c.cz(0, 1); c.sx(0)
    return c


def test_instant_instructions_take_no_time_and_no_error():
    dev = D.get("ibm_system_two_heron")
    c = bell_like()
    padded = Circuit(2)
    padded.x(0); padded.x(0)
    padded.extend(c)
    inst = [0, 1]
    assert (timing.schedule(padded, dev, ["rz"], instant=inst).duration
            == timing.schedule(c, dev, ["rz"]).duration)
    a = density.run(c, dev, ["rz"], during_gates=True, gate_errors=True)
    b = density.run(padded, dev, ["rz"], during_gates=True, gate_errors=True, instant=inst)
    assert b.probabilities() == pytest.approx(a.probabilities(), abs=1e-15)
    with pytest.raises(ValueError):  # y is not native on Heron unless it is instant
        timing.schedule(Circuit(1).y(0), dev)
    timing.schedule(Circuit(1).y(0), dev, instant=[0])


def test_twirled_expectation_on_heron():
    dev = D.get("ibm_system_two_heron")
    c = bell_like()
    off = T.twirled_expectation(c, dev, [0, 1], num_randomizations=1, virtual=["rz"],
                                enable_gates=False, enable_measure=False)
    from ezeos.zne import z_expectation
    probs = density.noisy_probabilities(c, dev, ["rz"])
    assert off == pytest.approx(z_expectation(probs, [0, 1]), abs=1e-15)
    ideal = T.twirled_expectation(c, dev, [0, 1], num_randomizations=1, virtual=["rz"],
                                  enable_gates=False, enable_measure=False, readout=False,
                                  during_gates=False)
    on = T.twirled_expectation(c, dev, [0, 1], num_randomizations=8, seed=2, virtual=["rz"])
    # twirling keeps the observable: the noisy value stays next to the untwirled one
    assert on == pytest.approx(off, abs=5e-3)
    assert abs(on) < abs(ideal) <= 1.0
    with pytest.raises(ValueError):
        T.twirled_circuits(c, 0)

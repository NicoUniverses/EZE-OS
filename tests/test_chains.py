"""Chain strength, chain embedding and majority-vote unembedding (ezeos.chains, 0.4.16).

Reference values are the docstring examples of dwave-system 1.37.0 (chain_strength.py and
chain_breaks.py); embed_ising was also compared term by term with EmbeddedStructure.embed_bqm.
"""
import itertools
import math

import pytest

from ezeos import chains as C
from ezeos.annealing import QUBO


def _k5():
    q = QUBO()
    for i in range(5):            # np.triu(np.ones((5, 5))): diagonal and every pair at 1.0
        q.add(i, None, 1.0)
        for j in range(i + 1, 5):
            q.add(i, j, 1.0)
    return q


def test_uniform_torque_compensation_matches_ocean_docstring_example():
    # Ocean docstring: K5, prefactor 3 -> sampleset.info chain_strength 1.5 (computed on J = Q/4)
    assert C.uniform_torque_compensation(_k5(), prefactor=3) == pytest.approx(1.5)
    # the raw function on the BINARY model: rms 1, average degree 4
    assert C.uniform_torque_compensation(_k5(), prefactor=3, vartype="BINARY") == pytest.approx(6.0)
    assert C.uniform_torque_compensation(_k5()) == pytest.approx(1.414 * 0.25 * 2)
    assert C.DEFAULT_PREFACTOR == 1.414 and C.RECOMMENDED_PREFACTORS == (0.5, 2.0)


def test_uniform_torque_compensation_counts_isolated_variables_in_the_degree():
    q = QUBO().add(0, 1, 2.0).add(2, None, 1.0)   # 3 variables, 1 interaction: avg degree 2/3
    assert C.uniform_torque_compensation(q, 1.0, "BINARY") == pytest.approx(2.0 * math.sqrt(2 / 3))


def test_no_interactions_gives_one():
    q = QUBO().add(0, None, -3.0)
    assert C.uniform_torque_compensation(q) == 1.0 and C.scaled(q) == 1.0


def test_scaled_matches_ocean_docstring_example():
    # Ocean: BQM({'a': -1.7, 'b': 1.2}, {('a', 'b'): 0.5}, SPIN), prefactor 2 -> 3.4
    h, J = {0: -1.7, 1: 1.2}, {(0, 1): 0.5}
    q = QUBO()                    # the QUBO whose Ising form (x = (1 - s)/2) is that h, J
    q.add(0, 1, 4 * 0.5).add(0, None, -2 * (-1.7) - 2 * 0.5).add(1, None, -2 * 1.2 - 2 * 0.5)
    hh, JJ, _ = q.to_ising()
    assert hh == pytest.approx(h) and JJ == pytest.approx(J)
    assert C.scaled(q, prefactor=2) == pytest.approx(3.4)
    assert C.scaled(q, vartype="BINARY") == pytest.approx(3.4)
    with pytest.raises(ValueError):
        C.scaled(q, vartype="ising")


def test_majority_vote_matches_ocean_docstring_example():
    emb = {0: (0, 1), 1: (2, 3, 4)}
    s1 = dict(enumerate([1, 1, 0, 0, 1]))
    s2 = dict(enumerate([1, 1, 1, 0, 1]))
    assert C.majority_vote(s1, emb) == {0: 1, 1: 0}
    assert C.majority_vote(s2, emb) == {0: 1, 1: 1}
    assert C.broken_chains(s1, emb) == [1]


def test_majority_vote_ties_go_to_plus_one_and_one():
    emb = {0: (0, 1)}
    assert C.majority_vote({0: 1, 1: -1}, emb) == {0: 1}
    assert C.majority_vote({0: 1, 1: 0}, emb) == {0: 1}
    assert C.majority_vote({0: -1, 1: -1}, emb) == {0: -1}


# Triangle on a 4-qubit target: variable 0 is the chain (0, 1).
EMB = {0: (0, 1), 1: (2,), 2: (3,)}
TARGET = [(0, 1), (1, 2), (2, 3), (3, 0), (0, 2)]
H = {0: 0.3, 1: -0.5, 2: 0.2}
J = {(0, 1): 1.0, (1, 2): -0.7, (0, 2): 0.4}


def _energy(h, j, off, s):
    return off + sum(b * s[v] for v, b in h.items()) + sum(b * s[a] * s[c] for (a, c), b in j.items())


def test_embed_ising_terms_as_embed_bqm():
    th, tJ, off = C.embed_ising(H, J, EMB, TARGET, 2.0, offset=0.1)
    assert th == pytest.approx({0: 0.15, 1: 0.15, 2: -0.5, 3: 0.2})
    # (0,1) chain edge; J01 split over (1,2) and (0,2); J02 on (3,0); J12 on (2,3)
    assert tJ == pytest.approx({(0, 1): -2.0, (1, 2): 0.5, (0, 2): 0.5, (0, 3): 0.4, (2, 3): -0.7})
    assert off == pytest.approx(2.1)


def test_embedded_ground_state_is_the_logical_one():
    th, tJ, off = C.embed_ising(H, J, EMB, TARGET, C.uniform_torque_compensation(QUBO().add(0, 1)))
    best = min(itertools.product((-1, 1), repeat=4),
               key=lambda s: _energy(th, tJ, off, dict(enumerate(s))))
    phys = dict(enumerate(best))
    assert C.broken_chains(phys, EMB) == []
    logical = C.majority_vote(phys, EMB)
    ground = min(itertools.product((-1, 1), repeat=3), key=lambda s: _energy(H, J, 0.0, dict(enumerate(s))))
    assert logical == dict(enumerate(ground))
    # intact chains cost nothing: embedded energy equals the logical energy
    for s in itertools.product((-1, 1), repeat=3):
        x = {0: s[0], 1: s[0], 2: s[1], 3: s[2]}
        assert _energy(th, tJ, off, x) == pytest.approx(_energy(H, J, 0.0, dict(enumerate(s))))


def test_embed_ising_rejects_bad_embeddings():
    with pytest.raises(ValueError):
        C.embed_ising(H, J, {0: (0,), 1: (0,), 2: (3,)}, TARGET, 1.0)
    with pytest.raises(ValueError):
        C.embed_ising(H, J, {0: (), 1: (2,), 2: (3,)}, TARGET, 1.0)
    with pytest.raises(ValueError):
        C.embed_ising(H, {(1, 2): 1.0}, {1: (0,), 2: (9,)}, TARGET, 1.0)
    with pytest.raises(KeyError):
        C.embed_ising(H, {(1, 5): 1.0}, EMB, TARGET, 1.0)

"""Chain strength, chain embedding and unembedding for annealers, as D-Wave Ocean does it (0.4.16).

A minor embedding (``ezeos.zephyr`` / ``ezeos.pegasus``) maps each logical variable to a chain of
physical qubits. To run a problem on those qubits Ocean ties each chain together with a
ferromagnetic coupling of size ``chain_strength``, spreads the logical biases over the chain, and
after sampling turns each chain back into one value. This module reproduces those three steps
from ``dwave-system`` 1.37.0 (PyPI wheel, read 2026-12-25; Grok's report in grok-research PR #147):

- ``uniform_torque_compensation(bqm, embedding=None, prefactor=1.414)`` in
  ``dwave/embedding/chain_strength.py``: ``prefactor * rms * sqrt(avg_degree)`` with ``rms`` the
  root mean square of the quadratic biases and ``avg_degree`` the mean number of neighbours per
  variable; 1 when there are no interactions. Its docstring: "For non-pathological problems, the
  recommended range of prefactors to try is [0.5, 2]". ``EmbeddingComposite.sample`` embeds with
  ``smear_vartype=dimod.SPIN``, so the default chain strength of a QUBO is computed on its Ising
  form (J = Q/4): the docstring example of K5 with all biases 1 and prefactor 3 gives 1.5.
- ``scaled(bqm, embedding=None, prefactor=1.0)``: ``prefactor`` times the largest absolute bias.
- ``EmbeddedStructure.embed_bqm`` (``dwave/embedding/transforms.py``), SPIN smearing: each linear
  bias is divided equally over its chain, every target edge inside a chain gets ``-strength`` and
  the offset grows by ``strength`` per chain edge (so intact chains cost nothing), and each
  logical coupling is divided equally over all target edges between the two chains.
- ``majority_vote(samples, chains)`` (``dwave/embedding/chain_breaks.py``), Ocean's default chain
  break method: spin chains take ``+1`` when the sum is ``>= 0``, binary chains take 1 when the
  sum is ``>= len(chain) / 2``, so ties go to +1 / 1.

EZE OS writes its Ising form with x = (1 - s)/2 (``QUBO.to_ising``) and dimod with x = (1 + s)/2;
the two differ only in the sign of h, which changes neither formula.
"""
from __future__ import annotations

import math
from typing import Dict, Iterable, List, Mapping, Sequence, Tuple

from .annealing import QUBO

Edge = Tuple[int, int]
DEFAULT_PREFACTOR = 1.414
RECOMMENDED_PREFACTORS = (0.5, 2.0)


def _ising_or_binary(qubo: QUBO, vartype: str) -> Tuple[Dict[int, float], Dict[Edge, float]]:
    if vartype == "SPIN":
        h, J, _ = qubo.to_ising()
        return h, J
    if vartype == "BINARY":
        return dict(qubo.linear), dict(qubo.quadratic)
    raise ValueError(f"vartype must be 'SPIN' or 'BINARY', got '{vartype}'")


def uniform_torque_compensation(qubo: QUBO, prefactor: float = DEFAULT_PREFACTOR,
                                vartype: str = "SPIN") -> float:
    """Ocean's default chain strength. ``vartype="SPIN"`` is what EmbeddingComposite uses."""
    _, quad = _ising_or_binary(qubo, vartype)
    if not quad:
        return 1.0
    rms = math.sqrt(sum(j * j for j in quad.values()) / len(quad))
    avg_degree = 2 * len(quad) / len(qubo.variables)
    return prefactor * rms * math.sqrt(avg_degree)


def scaled(qubo: QUBO, prefactor: float = 1.0, vartype: str = "SPIN") -> float:
    """Chain strength equal to ``prefactor`` times the largest absolute bias."""
    lin, quad = _ising_or_binary(qubo, vartype)
    if not quad:
        return 1.0
    return prefactor * max(abs(b) for b in (*lin.values(), *quad.values()))


def embed_ising(h: Mapping[int, float], J: Mapping[Edge, float], embedding: Mapping[int, Sequence[int]],
                target_edges: Iterable[Edge], chain_strength: float,
                offset: float = 0.0) -> Tuple[Dict[int, float], Dict[Edge, float], float]:
    """Embed an Ising problem on the target graph the way ``embed_bqm`` does with SPIN smearing."""
    owner: Dict[int, int] = {}
    for v, chain in embedding.items():
        if not chain:
            raise ValueError(f"variable {v} has an empty chain")
        for q in chain:
            if q in owner:
                raise ValueError(f"qubit {q} is in the chains of {owner[q]} and {v}")
            owner[q] = v
    chain_edges: Dict[int, List[Edge]] = {v: [] for v in embedding}
    between: Dict[Tuple[int, int], List[Edge]] = {}
    for p, q in target_edges:
        if p in owner and q in owner:
            u, v = owner[p], owner[q]
            if u == v:
                chain_edges[u].append((p, q))
            else:
                key, edge = ((u, v), (p, q)) if u < v else ((v, u), (q, p))
                between.setdefault(key, []).append(edge)
    th: Dict[int, float] = {}
    tJ: Dict[Edge, float] = {}
    for v, chain in embedding.items():
        bias = h.get(v, 0.0) / len(chain)
        for q in chain:
            th[q] = th.get(q, 0.0) + bias
        for p, q in chain_edges[v]:
            key = (min(p, q), max(p, q))
            tJ[key] = tJ.get(key, 0.0) - chain_strength
            offset += chain_strength
    for (u, v), bias in J.items():
        if u not in embedding or v not in embedding:
            raise KeyError(f"coupling ({u}, {v}) has a variable with no chain")
        edges = between.get((min(u, v), max(u, v)), [])
        if not edges:
            raise ValueError(f"no target edge between the chains of {u} and {v}")
        for p, q in edges:
            key = (min(p, q), max(p, q))
            tJ[key] = tJ.get(key, 0.0) + bias / len(edges)
    return th, tJ, offset


def majority_vote(sample: Mapping[int, int], embedding: Mapping[int, Sequence[int]]) -> Dict[int, int]:
    """One logical value per chain; spin if every value is non-zero, else binary (as Ocean)."""
    spin = all(sample[q] != 0 for chain in embedding.values() for q in chain)
    out: Dict[int, int] = {}
    for v, chain in embedding.items():
        total = sum(sample[q] for q in chain)
        out[v] = (1 if total >= 0 else -1) if spin else int(total >= len(chain) / 2)
    return out


def broken_chains(sample: Mapping[int, int], embedding: Mapping[int, Sequence[int]]) -> List[int]:
    """Logical variables whose chain qubits do not all agree in ``sample``."""
    return [v for v, chain in embedding.items() if len({sample[q] for q in chain}) > 1]

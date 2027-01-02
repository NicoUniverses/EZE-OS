"""Layerwise Richardson extrapolation (LRE), as in Mitiq 1.2.0's ``mitiq.lre``.

LRE (Russo and Mari, arXiv:2402.04000, the ``Russo_2024_LRE`` that Mitiq cites) amplifies the
noise of each layer of a circuit separately and fits a multivariate polynomial of total degree
``d`` in the ``l`` per-layer scale factors; its value at zero noise is a fixed linear
combination of the measured values. Every rule here follows the PyPI wheel of Mitiq 1.2.0
(2026-12-21):

- :func:`chunks` is ``_get_chunks`` (``multivariate_scaling/layerwise_folding.py``): the
  moments of the body (terminal measurements left out) are cut into ``num_chunks`` groups of
  ``divmod(num_layers, num_chunks)`` sizes, the first ``m`` one moment longer; ``None`` means
  one chunk per moment, fewer than 1 or more than the number of moments is refused;
- :func:`folding_patterns` is ``_folding_patterns``: for ``total`` in ``0..degree``,
  ``combinations_with_replacement(range(num_layers), total)``;
- :func:`scale_factor_vectors` is ``get_scale_factor_vectors``: every chunk at 1, plus
  ``2 * fold_multiplier`` for each time its index appears in the pattern;
- :func:`monomial_exponents` is ``_full_monomial_basis_term_exponents``
  (``inference/multivariate_richardson.py``), graded and then ordered by ``term[::-1]``;
- :func:`sample_matrix` evaluates those monomials at the scale factor vectors (one row per
  vector, square);
- :func:`richardson_coefficients` is ``multivariate_richardson_coefficients``: the weights as
  exact fractions, without the matrix, ``slack[d - len(pattern)] * prod(layer[count])`` with
  ``slack = binomials(d + l / (2 k))`` and ``layer = binomials(-1 / (2 k))``
  (``binomials(x)[j] = C(x, j)`` for ``j = 0..d``, ``k = fold_multiplier``), each rounded once
  to a float; a weight past the float range raises ``OverflowError`` as Mitiq does;
- :func:`layer_scaling` is ``_multivariate_layer_scaling``: degree and fold multiplier below 1
  refused, each chunk at scale 1 kept as is and the others folded with the folding method
  (default ``fold_gates_at_random``, Mitiq's default), terminal measurements put back;
- :func:`combine` is ``combine_results``: ``dot(values, weights)``.

The weights are checked in the tests against the first row of the inverse sample matrix
(solved here with the same elimination as :mod:`ezeos.zne`) and against Mitiq's own output.
:func:`lre` runs the scaled circuits on :mod:`ezeos.density` with the device's published
relaxation and gate errors, like :func:`ezeos.zne.zne`.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations_with_replacement
from typing import Iterable, Iterator, List, Optional, Sequence, Tuple

from . import zne as Z
from .circuit import Circuit, Instruction


def _check(degree: int, fold_multiplier: int) -> None:
    if degree < 1:
        raise ValueError("Multinomial degree must be greater than or equal to 1.")
    if fold_multiplier < 1:
        raise ValueError("Fold multiplier must be greater than or equal to 1.")


def chunks(circuit: Circuit, num_chunks: Optional[int] = None) -> List[List[Instruction]]:
    """Mitiq's ``_get_chunks``: the body's moments in ``num_chunks`` nearly equal groups."""
    layers = Z.moments(circuit)
    n = len(layers)
    if num_chunks is None:
        num_chunks = n
    if num_chunks < 1:
        raise ValueError("Number of chunks should be greater than or equal to 1.")
    if num_chunks > n:
        raise ValueError(f"Number of chunks {num_chunks} cannot be greater than the number"
                         f" of layers {n}.")
    k, m = divmod(n, num_chunks)
    out = []
    for i in range(num_chunks):
        group = layers[i * k + min(i, m):(i + 1) * k + min(i + 1, m)]
        out.append([ins for layer in group for ins in layer])
    return out


def folding_patterns(num_layers: int, degree: int) -> Iterator[Tuple[int, ...]]:
    """Mitiq's ``_folding_patterns``: the chunk indices repeated, ``degree`` at most."""
    for total in range(degree + 1):
        yield from combinations_with_replacement(range(num_layers), total)


def scale_factor_vectors(circuit: Circuit, degree: int, fold_multiplier: int,
                         num_chunks: Optional[int] = None) -> List[Tuple[int, ...]]:
    """Mitiq's ``get_scale_factor_vectors``: one scale factor per chunk and circuit."""
    num_layers = len(chunks(circuit, num_chunks))
    step = 2 * fold_multiplier
    vectors = []
    for pattern in folding_patterns(num_layers, degree):
        scales = [1] * num_layers
        for i in pattern:
            scales[i] += step
        vectors.append(tuple(scales))
    return vectors


def monomial_exponents(num_layers: int, degree: int) -> List[Tuple[int, ...]]:
    """Mitiq's ``_full_monomial_basis_term_exponents``: exponents of the monomials up to
    total ``degree``, by degree and then by ``term[::-1]``."""
    if degree < 0:
        return []
    if num_layers == 0:
        return [()]
    out: List[Tuple[int, ...]] = []
    for total in range(degree + 1):
        block = []
        for idx in combinations_with_replacement(range(num_layers - 1, -1, -1), total):
            term = [0] * num_layers
            for i in idx:
                term[i] += 1
            block.append(tuple(term))
        out.extend(reversed(block))
    return out


def sample_matrix(circuit: Circuit, degree: int, fold_multiplier: int,
                  num_chunks: Optional[int] = None) -> List[List[int]]:
    """Mitiq's ``sample_matrix``: row ``i`` is every monomial at scale factor vector ``i``."""
    _check(degree, fold_multiplier)
    vectors = scale_factor_vectors(circuit, degree, fold_multiplier, num_chunks)
    exps = monomial_exponents(len(vectors[0]), degree)
    rows = []
    for v in vectors:
        row = []
        for e in exps:
            value = 1
            for base, p in zip(v, e):
                value *= base ** p
            row.append(value)
        rows.append(row)
    assert len(rows) == len(exps)
    return rows


def _binomials(x: Fraction, degree: int) -> List[Fraction]:
    values = [Fraction(1)]
    for k in range(degree):
        values.append(values[-1] * (x - k) / (k + 1))
    return values


def richardson_coefficients(circuit: Circuit, degree: int, fold_multiplier: int,
                            num_chunks: Optional[int] = None) -> List[float]:
    """Mitiq's ``multivariate_richardson_coefficients``: the zero-noise weights, in the order
    of :func:`scale_factor_vectors`; they add up to 1."""
    _check(degree, fold_multiplier)
    num_layers = len(chunks(circuit, num_chunks))
    inverse_step = Fraction(1, 2) / Fraction(fold_multiplier)
    slack = _binomials(degree + num_layers * inverse_step, degree)
    layer = _binomials(-inverse_step, degree)
    out = []
    for pattern in folding_patterns(num_layers, degree):
        weight = slack[degree - len(pattern)]
        for count in Counter(pattern).values():
            weight *= layer[count]
        try:
            out.append(float(weight))
        except OverflowError as exc:
            raise OverflowError("LRE coefficient exceeds float range. Reduce the degree.") from exc
    return out


def _fold(body: Circuit, scale: int, folding: str, seed: Optional[int]) -> Circuit:
    if folding == "random":
        return Z.fold_gates_at_random(body, scale, seed=seed)
    if folding == "global":
        return Z.fold_global(body, scale)
    raise ValueError(f"unknown folding {folding!r}")


def layer_scaling(circuit: Circuit, degree: int, fold_multiplier: int,
                  num_chunks: Optional[int] = None, folding: str = "random",
                  seed: Optional[int] = None) -> List[Circuit]:
    """Mitiq's ``multivariate_layer_scaling``: one circuit per scale factor vector, each chunk
    folded on its own (``folding``: ``random`` for ``fold_gates_at_random``, the default, or
    ``global`` for ``fold_global``). Scale factors are odd integers, so both foldings give
    ``G (G^dg G)^n`` with no random choice left."""
    _check(degree, fold_multiplier)
    _, tail = Z._split(circuit)
    parts = chunks(circuit, num_chunks)
    out = []
    for vector in scale_factor_vectors(circuit, degree, fold_multiplier, num_chunks):
        body: List[Instruction] = []
        for part, scale in zip(parts, vector):
            if scale == 1:
                body += part
            else:
                sub = Circuit(circuit.num_qubits)
                for ins in part:
                    sub.append(ins.name, ins.qubits, ins.params)
                body += list(_fold(sub, scale, folding, seed).instructions)
        name = "_lre" + "_".join(str(s) for s in vector)
        out.append(Z._rebuild(circuit, body, tail, name))
    return out


def combine(values: Sequence[float], circuit: Circuit, degree: int, fold_multiplier: int,
            num_chunks: Optional[int] = None) -> float:
    """Mitiq's ``combine_results``: the weighted sum of the scaled circuits' values."""
    weights = richardson_coefficients(circuit, degree, fold_multiplier, num_chunks)
    if len(values) != len(weights):
        raise ValueError(f"{len(weights)} values are needed, got {len(values)}")
    return sum(v * w for v, w in zip(values, weights))


@dataclass
class LreResult:
    vectors: Tuple[Tuple[int, ...], ...]
    values: Tuple[float, ...]
    weights: Tuple[float, ...]
    zero_noise: float
    ideal: float

    @property
    def unmitigated(self) -> float:
        """The value of the circuit at scale 1 (the first vector)."""
        return self.values[0]


def lre(circuit: Circuit, device, qubits: Sequence[int], degree: int = 1,
        fold_multiplier: int = 1, num_chunks: Optional[int] = None, folding: str = "random",
        seed: Optional[int] = None, virtual: Iterable[str] = (), during_gates: bool = True,
        readout: bool = False) -> LreResult:
    """LRE estimate of ``<Z...Z>`` on ``qubits`` for a native ``circuit`` on ``device``.

    ``degree`` and ``fold_multiplier`` have no default in Mitiq's ``execute_with_lre``; 1 and 1
    here are the smallest valid values (``l + 1`` circuits at scales 1 and 3)."""
    from . import density
    from .timing import schedule

    virt = tuple(virtual)
    schedule(circuit, device, virt)  # the unfolded circuit must be native
    body = circuit.remove_final_measurements()
    vectors = scale_factor_vectors(body, degree, fold_multiplier, num_chunks)
    weights = richardson_coefficients(body, degree, fold_multiplier, num_chunks)
    values = []
    for scaled in layer_scaling(body, degree, fold_multiplier, num_chunks, folding, seed):
        dm = density.run(scaled, device, virt, during_gates=during_gates, gate_errors=True,
                         check_native=False)
        idx = [dm.qubits.index(q) for q in qubits]
        probs = (dm.measured_probabilities(density.device_readout(device, dm.num_qubits))
                 if readout else dm.probabilities())
        values.append(Z.z_expectation(probs, idx))
    ideal_dm = density.run(body)
    ideal = Z.z_expectation(ideal_dm.probabilities(), [ideal_dm.qubits.index(q) for q in qubits])
    zero = sum(v * w for v, w in zip(values, weights))
    return LreResult(tuple(vectors), tuple(values), tuple(weights), zero, ideal)


def report(result: LreResult) -> str:
    lines = [f"{'scales':>16}  {'<Z>':>10}  {'weight':>10}"]
    for v, y, w in zip(result.vectors, result.values, result.weights):
        lines.append(f"{','.join(map(str, v)):>16}  {y:>10.6f}  {w:>10.6f}")
    lines.append(f"LRE at 0: {result.zero_noise:.6f}  (ideal {result.ideal:.6f}, "
                 f"unmitigated {result.unmitigated:.6f})")
    return "\n".join(lines)

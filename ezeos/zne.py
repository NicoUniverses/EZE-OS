"""Zero-noise extrapolation (ZNE): unitary folding and the published extrapolators.

ZNE runs the same circuit at several amplified noise levels and extrapolates the measured
expectation value back to zero noise. Both halves follow Mitiq 1.2.0 (PyPI, 2026-12-21),
``mitiq.zne.scaling.folding`` and ``mitiq.zne.inference``:

- :func:`fold_global` is Mitiq's ``fold_global``: ``U -> U (U^dg U)^n`` with
  ``n, f = divmod(scale - 1, 2)``, then the last ``round(f * len / 2)`` gates folded once more
  (their inverse in reverse order, then the gates again);
- :func:`fold_gates_at_random` is Mitiq's ``fold_gates_at_random``: every gate is folded
  ``int((scale - 1) / 2)`` times (``G -> G (G^dg G)^k``) and, in a random order, extra
  single folds are added while they bring the total weight closer to ``scale`` times the
  original weight (``_create_fold_mask``). Weights default to Mitiq's ``0.99 ** n`` for an
  ``n``-qubit gate; a gate of weight 0 is never folded, which is how
  :func:`two_qubit_weights` reproduces IBM's 2-qubit-only gate folding.

Moment-wise scaling, from ``mitiq.zne.scaling.layer_scaling`` and ``identity_insertion``:

- :func:`layer_folding` folds chosen moments (``L -> L (L^dg L)^k``) and :func:`fold_layer`
  is ``get_layer_folding``: one moment folded ``(scale - 1) // 2`` times;
- :func:`insert_id_layers` scales by idling: ``int(scale - 1)`` layers of ``id`` after every
  moment, and one more after ``int(depth * (scale - 1 - int(scale - 1)))`` moments picked at
  random (:func:`id_layer_counts`).

Folding leaves the unitary unchanged (each inserted pair is ``G^dg G = I``); both functions
keep terminal measurements at the end and refuse resets and mid-circuit measurements, as
Mitiq does. A scale factor below 1 is refused.

Extrapolators, all on ``(scale factor, value)`` pairs:

- :func:`richardson`: the polynomial of degree ``len - 1`` through every point, evaluated at 0
  (Mitiq's ``RichardsonFactory``: ``PolyFactory`` with ``order = len(scale_factors) - 1``);
- :func:`polynomial`: least-squares polynomial of a given degree, value at 0 (``PolyFactory``);
  :func:`linear` is degree 1 (``LinearFactory``);
- :func:`exponential`: ``y = a + s * exp(z0 + z1 x)`` with a known asymptote ``a``, fitted
  on ``log(s (y - a))`` with weights ``sqrt(|s (y - a)|)``, as Mitiq's ``ExpFactory`` does
  when the asymptote is given (``PolyExpFactory``, order 1, case 3). With ``a = 0`` this is
  the model of IBM's ``"exponential"`` extrapolator, ``f(x) = A exp(-x / tau)``. The fit with
  an unknown asymptote (a non-linear least-squares fit in Mitiq) is not implemented.

IBM's defaults from ``ZneOptions`` in qiskit-ibm-runtime 0.53.0 are kept in
:data:`IBM_NOISE_FACTORS` and :data:`IBM_EXTRAPOLATORS`.

:func:`zne` runs a native circuit through :mod:`ezeos.density` with the device's published
relaxation and gate errors at each scale factor and extrapolates ``<Z...Z>`` on the chosen
qubits. Inverses of native gates are not always native (``sxdg`` on IBM): folded circuits are
simulated with each inserted gate timed like the gate it undoes.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Callable, Iterable, List, Optional, Sequence, Tuple

from .circuit import Circuit, Instruction, _inverse_of

# ZneOptions defaults, qiskit-ibm-runtime 0.53.0 (options/zne_options.py)
IBM_NOISE_FACTORS: Tuple[float, ...] = (1.0, 3.0, 5.0)
IBM_EXTRAPOLATORS: Tuple[str, ...] = ("exponential", "linear")
IBM_AMPLIFIER = "gate_folding"

# mitiq.zne.inference.ExpFactory.extrapolate default
EXP_EPS = 1.0e-6


# ----------------------------------------------------------------------
# folding
# ----------------------------------------------------------------------
def _split(circuit: Circuit) -> Tuple[List[Instruction], List[Instruction]]:
    """Body instructions and the terminal measurements (Mitiq's ``_pop_measurements``)."""
    body = list(circuit.instructions)
    tail: List[Instruction] = []
    while body and body[-1].name in ("measure", "barrier"):
        tail.insert(0, body.pop())
    for ins in body:
        if ins.name == "reset":
            raise ValueError("cannot fold a circuit with reset")
        if ins.name == "measure":
            raise ValueError("cannot fold a circuit with mid-circuit measurements")
    return body, tail


def _check_scale(scale_factor: float) -> None:
    if not scale_factor >= 1:
        raise ValueError(f"the scale factor must be a real number >= 1, got {scale_factor}")


def _inverse(ins: Instruction) -> Instruction:
    name, params = _inverse_of(ins.name, ins.params)
    return Instruction(name, ins.qubits, params)


def _rebuild(circuit: Circuit, body: Iterable[Instruction], tail: Iterable[Instruction],
             suffix: str) -> Circuit:
    out = Circuit(circuit.num_qubits, circuit.num_clbits, circuit.name + suffix,
                  metadata=dict(circuit.metadata))
    for ins in list(body) + list(tail):
        out.append(ins.name, ins.qubits, ins.params, ins.clbits)
    return out


def fold_global(circuit: Circuit, scale_factor: float) -> Circuit:
    """Mitiq's ``fold_global``: ``U (U^dg U)^n`` plus a partial fold of the last gates."""
    _check_scale(scale_factor)
    body, tail = _split(circuit)
    gates = [ins for ins in body if ins.name != "barrier"]
    num_global, fraction = divmod(scale_factor - 1, 2)
    inverse = [_inverse(ins) for ins in reversed(gates)]
    folded = list(body)
    for _ in range(int(num_global)):
        folded += inverse + gates
    num_to_fold = int(round(fraction * len(gates) / 2))
    if num_to_fold > 0:
        last = gates[-num_to_fold:]
        folded += [_inverse(ins) for ins in reversed(last)] + last
    return _rebuild(circuit, folded, tail, f"_fold{scale_factor:g}")


def default_weights(circuit: Circuit) -> List[float]:
    """Mitiq's ``_default_weight``: ``0.99 ** n`` for each ``n``-qubit gate of the body."""
    body, _ = _split(circuit)
    return [0.99 ** len(ins.qubits) for ins in body if ins.name != "barrier"]


def two_qubit_weights(circuit: Circuit) -> List[float]:
    """Weight 1 for 2-qubit gates and 0 for the rest: only 2-qubit gates get folded, as in
    IBM's ``"gate_folding"`` amplifier (Mitiq: ``fidelities={"single": 1.0}``)."""
    body, _ = _split(circuit)
    return [1.0 if len(ins.qubits) == 2 else 0.0 for ins in body if ins.name != "barrier"]


def fold_mask(weights: Sequence[float], scale_factor: float,
              order: Optional[Sequence[int]] = None, seed: Optional[int] = None) -> List[int]:
    """How many extra ``G^dg G`` pairs follow each gate (Mitiq's ``_create_fold_mask``).

    ``order`` is the random order in which extra folds are tried; when it is omitted it is a
    shuffle of ``range(len(weights))`` by ``random.Random(seed)`` (Mitiq shuffles with
    ``numpy.random.RandomState(seed)``, so the same seed gives a different order here; pass
    ``order`` to reproduce Mitiq exactly)."""
    _check_scale(scale_factor)
    uniform = int((scale_factor - 1.0) / 2.0)
    odd = 2 * uniform + 1
    mask = [0 if math.isclose(w, 0.0, abs_tol=1e-8) else uniform for w in weights]
    if math.isclose(odd, scale_factor, rel_tol=1e-5, abs_tol=1e-8):
        return mask
    if order is None:
        order = list(range(len(weights)))
        random.Random(seed).shuffle(order)
    elif sorted(order) != list(range(len(weights))):
        raise ValueError("order must be a permutation of the gate indices")
    total = sum(weights)
    out_weight = odd * total
    error = abs(out_weight - scale_factor * total)
    for j in order:
        if math.isclose(weights[j], 0.0, abs_tol=1e-8):
            continue
        new_weight = out_weight + 2 * weights[j]
        new_error = abs(new_weight - scale_factor * total)
        if new_error >= error:
            break
        error, out_weight = new_error, new_weight
        mask[j] += 1
    return mask


def apply_fold_mask(circuit: Circuit, mask: Sequence[int]) -> Circuit:
    """Insert ``mask[j]`` copies of ``G_j^dg G_j`` right after the ``j``-th gate."""
    body, tail = _split(circuit)
    num_gates = sum(1 for ins in body if ins.name != "barrier")
    if len(mask) != num_gates:
        raise ValueError(f"the circuit has {num_gates} gates but the mask has {len(mask)}")
    folded: List[Instruction] = []
    j = 0
    for ins in body:
        folded.append(ins)
        if ins.name == "barrier":
            continue
        folded += [_inverse(ins), ins] * int(mask[j])
        j += 1
    return _rebuild(circuit, folded, tail, "_folded")


def fold_gates_at_random(circuit: Circuit, scale_factor: float, seed: Optional[int] = None,
                         weights: Optional[Sequence[float]] = None,
                         order: Optional[Sequence[int]] = None) -> Circuit:
    """Mitiq's ``fold_gates_at_random`` (weights default to :func:`default_weights`)."""
    w = list(weights) if weights is not None else default_weights(circuit)
    return apply_fold_mask(circuit, fold_mask(w, scale_factor, order, seed))


# ----------------------------------------------------------------------
# layer folding and identity insertion (moment-wise scaling)
# ----------------------------------------------------------------------
def moments(circuit: Circuit) -> List[List[Instruction]]:
    """The body's moments: each gate in the earliest layer after the last one that uses any
    of its qubits (Cirq's ``EARLIEST`` insertion, the layering Mitiq folds). Barriers and the
    terminal measurements are left out."""
    body, _ = _split(circuit)
    tmp = Circuit(circuit.num_qubits)
    for ins in body:
        if ins.name != "barrier":
            tmp.append(ins.name, ins.qubits, ins.params)
    return tmp.layers()


def layer_folding(circuit: Circuit, layers_to_fold: Sequence[int]) -> Circuit:
    """Mitiq's ``layer_folding``: after moment ``i`` insert ``layers_to_fold[i]`` copies of
    (its inverse moment, the moment again). Terminal measurements stay at the end."""
    layers = moments(circuit)
    if len(layers_to_fold) != len(layers):
        raise ValueError(f"the circuit has {len(layers)} moments but {len(layers_to_fold)} "
                         "fold counts were given")
    _, tail = _split(circuit)
    out: List[Instruction] = []
    for layer, n in zip(layers, layers_to_fold):
        if n < 0:
            raise ValueError("fold counts must be >= 0")
        out += layer
        out += ([_inverse(ins) for ins in layer] + layer) * int(n)
    return _rebuild(circuit, out, tail, "_layerfold")


def fold_layer(circuit: Circuit, layer_index: int, scale_factor: float) -> Circuit:
    """Mitiq's ``get_layer_folding(layer_index)``: fold one moment ``(scale - 1) // 2`` times,
    so a scale of 4 folds it once, like 3."""
    _check_scale(scale_factor)
    n = len(moments(circuit))
    if not 0 <= layer_index < n:
        raise ValueError(f"layer {layer_index} out of range for {n} moments")
    folds = [0] * n
    folds[layer_index] = int((scale_factor - 1) // 2)
    return layer_folding(circuit, folds)


def id_layer_counts(depth: int, scale_factor: float) -> Tuple[int, int]:
    """Mitiq's ``_calculate_id_layers``: ``(uniform, partial)`` where ``uniform =
    int(scale - 1)`` identity layers follow every moment and ``partial = int(depth * (scale -
    1 - uniform))`` moments get one more (none when the scale is an integer)."""
    _check_scale(scale_factor)
    uniform = int(scale_factor - 1)
    if math.isclose(uniform + 1, scale_factor, rel_tol=1e-5, abs_tol=1e-8):  # np.isclose
        return uniform, 0
    return uniform, int(depth * (scale_factor - 1 - uniform))


def insert_id_layers(circuit: Circuit, scale_factor: float, seed: Optional[int] = None,
                     extra: Optional[Sequence[int]] = None) -> Circuit:
    """Mitiq's ``insert_id_layers``: after each moment, ``uniform`` layers of ``id`` on every
    qubit the body uses, and one more layer after the moments in ``extra``.

    ``extra`` defaults to ``random.Random(seed).sample(range(depth), partial)``; Mitiq calls
    the module-level ``random.sample``, so after ``random.seed(seed)`` it picks the same
    moments. The unitary is unchanged; the noise grows with the idle time and the error of
    the ``id`` gates (timed and depolarized as 1-qubit gates by :mod:`ezeos.density`).
    The gates come out in Mitiq's order, moment after moment; ezeos circuits have no moment
    boundaries, so the ASAP schedule lets an ``id`` on a qubit that was free in the moment
    before start early, as a Qiskit circuit converted from Mitiq's output would."""
    layers = moments(circuit)
    uniform, partial = id_layer_counts(len(layers), scale_factor)
    if extra is None:
        extra = random.Random(seed).sample(range(len(layers)), partial)
    chosen = set(extra)
    if len(chosen) != partial or not chosen <= set(range(len(layers))):
        raise ValueError(f"extra must name {partial} distinct moments out of {len(layers)}")
    used = sorted({q for layer in layers for ins in layer for q in ins.qubits})
    id_layer = [Instruction("id", (q,)) for q in used]
    _, tail = _split(circuit)
    out: List[Instruction] = []
    for i, layer in enumerate(layers):
        out += layer + id_layer * (uniform + (1 if i in chosen else 0))
    return _rebuild(circuit, out, tail, f"_id{scale_factor:g}")


def noise_scale(circuit: Circuit, folded: Circuit,
                weights: Optional[Callable[[Instruction], float]] = None) -> float:
    """Weighted gate count of ``folded`` over that of ``circuit`` (default weight 1 per gate)."""
    def size(c: Circuit) -> float:
        body, _ = _split(c)
        return sum((weights(i) if weights else 1.0) for i in body if i.name != "barrier")
    return size(folded) / size(circuit)


# ----------------------------------------------------------------------
# extrapolation
# ----------------------------------------------------------------------
def _check_data(xs: Sequence[float], ys: Sequence[float], minimum: int) -> None:
    if len(xs) != len(ys):
        raise ValueError("scale factors and values must have the same length")
    if len(xs) < minimum:
        raise ValueError(f"at least {minimum} data points are needed")


def _solve(a: List[List[float]], b: List[float]) -> List[float]:
    """Gaussian elimination with partial pivoting."""
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[piv][col]) < 1e-300:
            raise ValueError("singular fit: repeated scale factors?")
        m[col], m[piv] = m[piv], m[col]
        for r in range(col + 1, n):
            f = m[r][col] / m[col][col]
            for c in range(col, n + 1):
                m[r][c] -= f * m[col][c]
    out = [0.0] * n
    for r in range(n - 1, -1, -1):
        out[r] = (m[r][n] - sum(m[r][c] * out[c] for c in range(r + 1, n))) / m[r][r]
    return out


def polyfit(xs: Sequence[float], ys: Sequence[float], degree: int,
            weights: Optional[Sequence[float]] = None) -> List[float]:
    """Least-squares polynomial coefficients ``[c0, c1, ...]`` (lowest power first); with
    ``weights`` each residual is multiplied by its weight, as in ``numpy.polyfit(w=...)``."""
    _check_data(xs, ys, degree + 1)
    w = list(weights) if weights is not None else [1.0] * len(xs)
    k = degree + 1
    ata = [[sum((wi * wi) * x ** (r + c) for x, wi in zip(xs, w)) for c in range(k)]
           for r in range(k)]
    aty = [sum((wi * wi) * y * x ** r for x, y, wi in zip(xs, ys, w)) for r in range(k)]
    return _solve(ata, aty)


def polynomial(xs: Sequence[float], ys: Sequence[float], degree: int) -> float:
    """Zero-noise value of a least-squares polynomial fit (Mitiq ``PolyFactory``)."""
    if degree > len(xs) - 1:
        raise ValueError("the extrapolation order cannot exceed len(scale_factors) - 1")
    return polyfit(xs, ys, degree)[0]


def linear(xs: Sequence[float], ys: Sequence[float]) -> float:
    """Zero-noise value of a least-squares line (Mitiq ``LinearFactory``)."""
    return polynomial(xs, ys, 1)


def richardson(xs: Sequence[float], ys: Sequence[float]) -> float:
    """Value at 0 of the interpolating polynomial (Mitiq ``RichardsonFactory``), in
    Lagrange form: ``sum_i y_i prod_{j != i} x_j / (x_j - x_i)``."""
    _check_data(xs, ys, 1)
    if len(set(xs)) != len(xs):
        raise ValueError("Richardson extrapolation needs distinct scale factors")
    total = 0.0
    for i, (xi, yi) in enumerate(zip(xs, ys)):
        term = yi
        for j, xj in enumerate(xs):
            if j != i:
                term *= xj / (xj - xi)
        total += term
    return total


def exponential(xs: Sequence[float], ys: Sequence[float], asymptote: float = 0.0,
                eps: float = EXP_EPS) -> float:
    """``a + s exp(z0 + z1 x)`` at ``x = 0`` with known asymptote ``a`` (Mitiq ``ExpFactory``
    with ``asymptote`` given; IBM's ``"exponential"`` model when ``a = 0``)."""
    _check_data(xs, ys, 2)
    intercept = polyfit(xs, ys, 1)[0]  # Mitiq: sign = np.sign(-(asymptote - intercept))
    sign = math.copysign(1.0, intercept - asymptote) if intercept != asymptote else 0.0
    shifted = [max(sign * (y - asymptote), eps) for y in ys]
    z = [math.log(v) for v in shifted]
    coeffs = polyfit(xs, z, 1, weights=[math.sqrt(abs(v)) for v in shifted])
    return asymptote + sign * math.exp(coeffs[0])


def fallback(xs: Sequence[float], ys: Sequence[float]) -> float:
    """IBM's ``"fallback"``: the value at the lowest noise factor, no extrapolation."""
    _check_data(xs, ys, 1)
    return ys[min(range(len(xs)), key=lambda i: xs[i])]


def extrapolate(name: str, xs: Sequence[float], ys: Sequence[float]) -> float:
    """By name: ``richardson``, ``linear``, ``polynomial_degree_k`` (1 <= k <= 7, IBM's names),
    ``exponential`` (asymptote 0) or ``fallback``."""
    if name == "richardson":
        return richardson(xs, ys)
    if name == "linear":
        return linear(xs, ys)
    if name == "exponential":
        return exponential(xs, ys, 0.0)
    if name == "fallback":
        return fallback(xs, ys)
    if name.startswith("polynomial_degree_"):
        k = int(name.rsplit("_", 1)[1])
        if not 1 <= k <= 7:
            raise ValueError("polynomial degree must be between 1 and 7")
        return polynomial(xs, ys, k)
    raise ValueError(f"unknown extrapolator {name!r}")


# ----------------------------------------------------------------------
# running ZNE on the density engine
# ----------------------------------------------------------------------
def z_expectation(probs: Sequence[float], qubits: Sequence[int]) -> float:
    """``<Z_q1 ... Z_qk>`` from outcome probabilities (index ``i``: qubit ``q`` at bit ``q``)."""
    mask = 0
    for q in qubits:
        mask |= 1 << q
    return sum(p * (-1 if bin(i & mask).count("1") % 2 else 1) for i, p in enumerate(probs))


@dataclass
class ZneResult:
    scale_factors: Tuple[float, ...]
    values: Tuple[float, ...]
    extrapolator: str
    zero_noise: float
    ideal: float

    @property
    def unmitigated(self) -> float:
        return fallback(self.scale_factors, self.values)


def zne(circuit: Circuit, device, qubits: Sequence[int],
        scale_factors: Sequence[float] = IBM_NOISE_FACTORS, extrapolator: str = "richardson",
        folding: str = "global", seed: Optional[int] = None, virtual: Iterable[str] = (),
        during_gates: bool = True, readout: bool = False,
        layer_index: int = 0) -> ZneResult:
    """Extrapolated ``<Z...Z>`` on ``qubits`` of a native ``circuit`` on ``device``.

    Each scale factor runs the folded circuit (``folding``: ``global``, ``random``,
    ``random_2q``, ``identity`` for :func:`insert_id_layers` or ``layer`` for
    :func:`fold_layer` on moment ``layer_index``) in :func:`ezeos.density.run` with relaxation and gate errors from the
    published figures; with ``readout`` the device's readout error is applied too. ``ideal``
    is the noiseless value of the same observable."""
    from . import density
    from .timing import schedule

    virt = tuple(virtual)
    schedule(circuit, device, virt)  # the unfolded circuit must be native
    body = circuit.remove_final_measurements()
    values: List[float] = []
    for s in scale_factors:
        if folding == "global":
            folded = fold_global(body, s)
        elif folding == "random":
            folded = fold_gates_at_random(body, s, seed=seed)
        elif folding == "random_2q":
            folded = fold_gates_at_random(body, s, seed=seed, weights=two_qubit_weights(body))
        elif folding == "identity":
            folded = insert_id_layers(body, s, seed=seed)
        elif folding == "layer":
            folded = fold_layer(body, layer_index, s)
        else:
            raise ValueError(f"unknown folding {folding!r}")
        dm = density.run(folded, device, virt, during_gates=during_gates, gate_errors=True,
                         check_native=False)
        idx = [dm.qubits.index(q) for q in qubits]
        probs = (dm.measured_probabilities(density.device_readout(device, dm.num_qubits))
                 if readout else dm.probabilities())
        values.append(z_expectation(probs, idx))
    ideal_dm = density.run(body)
    ideal = z_expectation(ideal_dm.probabilities(), [ideal_dm.qubits.index(q) for q in qubits])
    zero = extrapolate(extrapolator, list(scale_factors), values)
    return ZneResult(tuple(float(s) for s in scale_factors), tuple(values), extrapolator,
                     zero, ideal)


def report(result: ZneResult) -> str:
    lines = [f"{'scale':>7}  {'<Z>':>10}"]
    for s, v in zip(result.scale_factors, result.values):
        lines.append(f"{s:>7g}  {v:>10.6f}")
    lines.append(f"{result.extrapolator} at 0: {result.zero_noise:.6f}  (ideal {result.ideal:.6f}, "
                 f"unmitigated {result.unmitigated:.6f})")
    return "\n".join(lines)

"""Pauli twirling of 2-qubit Clifford gates and of measurements.

Twirling turns the noise of a gate into a Pauli channel, the form that zero-noise
extrapolation and probabilistic error cancellation assume. Before a 2-qubit Clifford ``G``
a random Pauli ``P`` is applied, after it the Pauli ``Q = G P G^dg``; ideally
``Q G P = G`` up to a global phase, so every twirled circuit computes the same unitary, while
the average over random ``P`` of ``Q E Q^dg`` keeps only the Pauli-diagonal part of any
error ``E`` that follows the gate. :func:`twirl_table` finds ``Q`` for each ``P`` from the
exact unitaries and refuses gates that are not Clifford; :func:`pauli_transfer_matrix` is
the check (a twirled channel has a diagonal Pauli transfer matrix).

Measurement twirling applies ``X`` with probability 1/2 before a measurement and flips the
recorded bit back (:func:`untwirl_counts`, :func:`untwirl_probabilities`); averaged over
both cases, an asymmetric readout error becomes symmetric.

The options follow ``TwirlingOptions`` in qiskit-ibm-runtime 0.53.0
(``qiskit_ibm_runtime/options/twirling_options.py`` in the PyPI wheel, sha256
``16cfbfaf...0744``):

- ``enable_gates``: Sampler ``False``; Estimator chosen by resilience level, ``False`` for
  levels 0 and 1 and ``True`` for level 2;
- ``enable_measure``: Sampler ``False``; Estimator ``False`` for level 0 and ``True`` for
  levels 1 and 2 (the Estimator's default ``resilience_level`` is 1);
- ``num_randomizations`` and ``shots_per_randomization`` default to ``"auto"``: with both
  auto, ``shots_per_randomization`` is 64 for PEC and ``max(64, ceil(shots / 32))`` otherwise,
  then ``num_randomizations = ceil(shots / shots_per_randomization)``; with one given, the
  other is ``ceil(shots / given)``. Both must be >= 1;
- ``strategy`` (default ``"active-accum"``) picks the qubits twirled in each layer of
  twirled 2-qubit gates: ``"active"`` the instruction qubits of that layer,
  ``"active-circuit"`` the union of instruction qubits of the whole circuit,
  ``"active-accum"`` that union up to the current twirled layer, ``"all"`` every qubit.

How IBM lays out the layers on hardware is not published there. Here a twirled layer is the
set of twirlable gates in one layer of :meth:`Circuit.layers` (barriers split the circuit
first); its other instructions go just before it, and the twirled gates are boxed between
two barriers on the twirled qubits, so the Paulis of an idle qubit bracket the whole layer.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from functools import lru_cache
from itertools import product
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from . import gates as G
from .circuit import Circuit, Instruction

PAULIS: Tuple[str, ...] = ("I", "X", "Y", "Z")
_GATE = {"I": None, "X": "x", "Y": "y", "Z": "z"}

STRATEGIES: Tuple[str, ...] = ("active", "active-accum", "active-circuit", "all")
DEFAULT_STRATEGY = "active-accum"
PRIMITIVES: Tuple[str, ...] = ("estimator", "sampler")
ESTIMATOR_DEFAULT_RESILIENCE_LEVEL = 1
RESILIENCE_LEVELS: Tuple[int, ...] = (0, 1, 2)
# shots_per_randomization "auto": 64 for PEC, max(64, ceil(shots / 32)) otherwise
AUTO_MIN_SHOTS = 64
AUTO_DIVISOR = 32


# ----------------------------------------------------------------------
# options (qiskit-ibm-runtime 0.53.0 TwirlingOptions; None stands for Unset)
# ----------------------------------------------------------------------
@dataclass
class TwirlingOptions:
    enable_gates: Optional[bool] = None
    enable_measure: Optional[bool] = None
    num_randomizations: object = "auto"
    shots_per_randomization: object = "auto"
    strategy: str = DEFAULT_STRATEGY

    def __post_init__(self) -> None:
        if self.strategy not in STRATEGIES:
            raise ValueError(f"unknown strategy {self.strategy!r}; allowed: {list(STRATEGIES)}")
        for name in ("num_randomizations", "shots_per_randomization"):
            value = getattr(self, name)
            if value != "auto" and not (isinstance(value, int) and value >= 1):
                raise ValueError(f"{name} must be 'auto' or an integer >= 1, got {value!r}")

    def resolved(self, primitive: str = "estimator",
                 resilience_level: Optional[int] = None) -> Tuple[bool, bool]:
        """``(enable_gates, enable_measure)`` after IBM's defaults for unset values."""
        if primitive not in PRIMITIVES:
            raise ValueError(f"primitive must be one of {list(PRIMITIVES)}")
        if primitive == "sampler":
            if resilience_level is not None:
                raise ValueError("the Sampler has no resilience_level")
            gates_default, measure_default = False, False
        else:
            level = (ESTIMATOR_DEFAULT_RESILIENCE_LEVEL if resilience_level is None
                     else resilience_level)
            if level not in RESILIENCE_LEVELS:
                raise ValueError(f"resilience_level must be 0, 1 or 2, got {level}")
            gates_default, measure_default = level == 2, level >= 1
        gates = gates_default if self.enable_gates is None else self.enable_gates
        measure = measure_default if self.enable_measure is None else self.enable_measure
        return gates, measure

    def randomizations(self, shots: int, pec: bool = False) -> Tuple[int, int]:
        """``(num_randomizations, shots_per_randomization)`` for a pub run ``shots`` times."""
        if shots < 1:
            raise ValueError("shots must be >= 1")
        num, per = self.num_randomizations, self.shots_per_randomization
        if num == "auto" and per == "auto":
            per = AUTO_MIN_SHOTS if pec else max(AUTO_MIN_SHOTS, math.ceil(shots / AUTO_DIVISOR))
            num = math.ceil(shots / per)
        elif num == "auto":
            num = math.ceil(shots / per)
        elif per == "auto":
            per = math.ceil(shots / num)
        return int(num), int(per)


# ----------------------------------------------------------------------
# Pauli algebra on circuits
# ----------------------------------------------------------------------
def _pauli_circuit(label: str, qubits: Sequence[int], n: int) -> Circuit:
    c = Circuit(n)
    for p, q in zip(label, qubits):
        if _GATE[p]:
            c.append(_GATE[p], [q])
    return c


@lru_cache(maxsize=None)
def pauli_matrix(label: str) -> Tuple[Tuple[complex, ...], ...]:
    """Matrix of a Pauli string; character ``k`` acts on qubit ``k``."""
    if not label or any(p not in PAULIS for p in label):
        raise ValueError(f"not a Pauli string: {label!r}")
    m = _pauli_circuit(label, range(len(label)), len(label)).to_matrix()
    return tuple(tuple(row) for row in m)


def pauli_labels(num_qubits: int) -> List[str]:
    return ["".join(p) for p in product(PAULIS, repeat=num_qubits)]


@lru_cache(maxsize=None)
def _table(name: str, params: Tuple[float, ...]) -> Optional[Tuple[Tuple[str, str], ...]]:
    gate = Circuit(2).append(name, [0, 1], params)
    target = gate.to_matrix()
    out = []
    for before in pauli_labels(2):
        found = None
        for after in pauli_labels(2):
            c = _pauli_circuit(before, (0, 1), 2)
            c.extend(gate)
            c.extend(_pauli_circuit(after, (0, 1), 2))
            if G.equal_up_to_phase(c.to_matrix(), target):
                found = after
                break
        if found is None:
            return None
        out.append((before, found))
    return tuple(out)


def twirl_table(name: str, params: Sequence[float] = ()) -> Dict[str, str]:
    """``{P: Q}`` for a 2-qubit gate: ``Q G P = G`` up to phase for all 16 Paulis ``P``
    (character 0 on the gate's first qubit). Raises for a gate that is not Clifford."""
    if G.get(name).num_qubits != 2:
        raise ValueError(f"{name} is not a 2-qubit gate")
    table = _table(name.lower(), tuple(float(p) for p in params))
    if table is None:
        raise ValueError(f"{name}{tuple(params) or ''} is not a Clifford gate: it cannot be "
                         "Pauli-twirled")
    return dict(table)


def is_twirlable(ins: Instruction) -> bool:
    """A 2-qubit Clifford gate (the gates ``enable_gates`` twirls)."""
    return (ins.is_gate and len(ins.qubits) == 2
            and _table(ins.name, tuple(ins.params)) is not None)


def pauli_transfer_matrix(unitaries: Sequence[G.Matrix],
                          weights: Optional[Sequence[float]] = None) -> List[List[float]]:
    """``R[i][j] = Tr(P_i L(P_j)) / 2^n`` of the mixed-unitary channel
    ``L(rho) = sum_k w_k U_k rho U_k^dg`` (uniform weights by default), Paulis in the
    order of :func:`pauli_labels`."""
    if not unitaries:
        raise ValueError("no unitaries")
    dim = len(unitaries[0])
    n = dim.bit_length() - 1
    if 1 << n != dim:
        raise ValueError("the matrices must be 2^n x 2^n")
    w = list(weights) if weights is not None else [1.0 / len(unitaries)] * len(unitaries)
    if len(w) != len(unitaries) or abs(sum(w) - 1.0) > 1e-9:
        raise ValueError("weights must match the unitaries and sum to 1")
    labels = pauli_labels(n)
    paulis = [[list(r) for r in pauli_matrix(lab)] for lab in labels]
    out = [[0.0] * len(labels) for _ in labels]
    for u, wk in zip(unitaries, w):
        ud = G.dagger(u)
        for j, pj in enumerate(paulis):
            image = G.matmul(G.matmul(u, pj), ud)
            for i, pi in enumerate(paulis):
                tr = sum(pi[r][c] * image[c][r] for r in range(dim) for c in range(dim))
                out[i][j] += wk * tr.real / dim
    return out


# ----------------------------------------------------------------------
# twirling circuits
# ----------------------------------------------------------------------
@dataclass
class TwirledCircuit:
    """One random twirl. ``instant`` lists the indices of the inserted Paulis (applied as
    perfect, zero-time gates by :func:`ezeos.density.run`); ``flips`` the clbits whose
    measurement was preceded by an inserted ``X``."""

    circuit: Circuit
    instant: Tuple[int, ...] = ()
    flips: Tuple[int, ...] = ()
    layers: List[Tuple[int, ...]] = field(default_factory=list)


def _segments(body: Sequence[Instruction]) -> List[Tuple[List[Instruction], Optional[Instruction]]]:
    out, cur = [], []
    for ins in body:
        if ins.name == "barrier":
            out.append((cur, ins))
            cur = []
        else:
            cur.append(ins)
    out.append((cur, None))
    return out


def twirled_qubits(circuit: Circuit, strategy: str = DEFAULT_STRATEGY) -> List[Tuple[int, ...]]:
    """Qubits twirled in each twirled layer of ``circuit`` under ``strategy``."""
    return twirl(circuit, seed=0, strategy=strategy, enable_measure=False).layers


def twirl(circuit: Circuit, seed: Optional[int] = None, strategy: str = DEFAULT_STRATEGY,
          enable_gates: bool = True, enable_measure: bool = True,
          rng: Optional[random.Random] = None) -> TwirledCircuit:
    """One random Pauli twirl of ``circuit``: equal to it up to a global phase when no
    measurement is twirled, and up to the recorded bit flips otherwise.

    Mid-circuit measurements and resets are refused; terminal measurements stay at the end."""
    from .zne import _split

    if strategy not in STRATEGIES:
        raise ValueError(f"unknown strategy {strategy!r}; allowed: {list(STRATEGIES)}")
    rng = rng or random.Random(seed)
    body, tail = _split(circuit)
    out = Circuit(circuit.num_qubits, circuit.num_clbits, circuit.name + "_twirled",
                  metadata=dict(circuit.metadata))
    instant: List[int] = []
    layers: List[Tuple[int, ...]] = []
    all_used = sorted({q for ins in circuit if ins.name != "barrier" for q in ins.qubits})
    seen: set = set()

    def put_pauli(p: str, q: int) -> None:
        if _GATE[p]:
            instant.append(len(out.instructions))
            out.append(_GATE[p], [q])

    for seg, barrier in _segments(body):
        sub = Circuit(circuit.num_qubits, circuit.num_clbits)
        sub.instructions = list(seg)
        for layer in sub.layers():
            twirled = [i for i in layer if enable_gates and is_twirlable(i)]
            rest = [i for i in layer if not (enable_gates and is_twirlable(i))]
            for ins in rest:
                out.append(ins.name, ins.qubits, ins.params, ins.clbits)
                seen.update(ins.qubits)
            if not twirled:
                continue
            active = sorted({q for i in twirled for q in i.qubits})
            seen.update(active)
            if strategy == "active":
                qs = active
            elif strategy == "active-accum":
                qs = sorted(seen)
            elif strategy == "active-circuit":
                qs = all_used
            else:
                qs = list(range(circuit.num_qubits))
            layers.append(tuple(qs))
            idle = [q for q in qs if q not in active]
            before = {i.qubits: "".join(rng.choice(PAULIS) for _ in range(2)) for i in twirled}
            idle_p = {q: rng.choice(PAULIS) for q in idle}
            out.append("barrier", qs)
            for ins in twirled:
                for p, q in zip(before[ins.qubits], ins.qubits):
                    put_pauli(p, q)
            for q in idle:
                put_pauli(idle_p[q], q)
            for ins in twirled:
                out.append(ins.name, ins.qubits, ins.params, ins.clbits)
            out.append("barrier", qs)
            for ins in twirled:
                after = twirl_table(ins.name, ins.params)[before[ins.qubits]]
                for p, q in zip(after, ins.qubits):
                    put_pauli(p, q)
            for q in idle:
                put_pauli(idle_p[q], q)
        if barrier is not None:
            out.append("barrier", barrier.qubits)
    flips: List[int] = []
    for ins in tail:  # the Xs go before every terminal measurement, so they stay terminal
        if ins.name == "measure" and enable_measure and rng.random() < 0.5:
            put_pauli("X", ins.qubits[0])
            flips.extend(ins.clbits)
    for ins in tail:
        out.append(ins.name, ins.qubits, ins.params, ins.clbits)
    return TwirledCircuit(out, tuple(instant), tuple(sorted(flips)), layers)


def twirled_circuits(circuit: Circuit, num_randomizations: int, seed: Optional[int] = None,
                     strategy: str = DEFAULT_STRATEGY, enable_gates: bool = True,
                     enable_measure: bool = True) -> List[TwirledCircuit]:
    """``num_randomizations`` independent twirls from one seeded generator."""
    if num_randomizations < 1:
        raise ValueError("num_randomizations must be >= 1")
    rng = random.Random(seed)
    return [twirl(circuit, strategy=strategy, enable_gates=enable_gates,
                  enable_measure=enable_measure, rng=rng) for _ in range(num_randomizations)]


def untwirl_counts(counts: Mapping[str, int], flips: Iterable[int]) -> Dict[str, int]:
    """Undo measurement twirling on counts keyed by bitstrings (clbit 0 rightmost)."""
    fl = set(flips)
    out: Dict[str, int] = {}
    for key, n in counts.items():
        bits = list(key)
        for c in fl:
            if c >= len(bits):
                raise ValueError(f"clbit {c} not in bitstring {key!r}")
            k = len(bits) - 1 - c
            bits[k] = "1" if bits[k] == "0" else "0"
        new = "".join(bits)
        out[new] = out.get(new, 0) + n
    return out


def untwirl_probabilities(probs: Sequence[float], flips: Iterable[int]) -> List[float]:
    """Undo measurement twirling on probabilities indexed with qubit ``q`` at bit ``q``."""
    mask = 0
    for q in flips:
        mask |= 1 << q
    if mask >= len(probs):
        raise ValueError("a flipped bit is outside the probability vector")
    return [probs[i ^ mask] for i in range(len(probs))]


# ----------------------------------------------------------------------
# running twirled circuits on the density engine
# ----------------------------------------------------------------------
def twirled_expectation(circuit: Circuit, device, qubits: Sequence[int],
                        num_randomizations: int = 32, seed: Optional[int] = None,
                        strategy: str = DEFAULT_STRATEGY, enable_gates: bool = True,
                        enable_measure: bool = True, readout: bool = True,
                        virtual: Iterable[str] = (), during_gates: bool = True) -> float:
    """Mean ``<Z...Z>`` on ``qubits`` over random twirls of a native ``circuit``, each run in
    :func:`ezeos.density.run` with the device's published relaxation and gate errors (and
    its readout error with ``readout``). The inserted Paulis are perfect and take no time;
    measurement twirling flips the qubits in ``qubits`` with probability 1/2 each."""
    from . import density
    from .zne import z_expectation

    virt = tuple(virtual)
    body = circuit.remove_final_measurements()
    measured = Circuit(body.num_qubits, body.num_clbits, body.name)
    measured.instructions = list(body.instructions)
    for k, q in enumerate(qubits):
        measured.measure(q, k if k < measured.num_clbits else None)
    total = 0.0
    for tw in twirled_circuits(measured, num_randomizations, seed, strategy, enable_gates,
                               enable_measure):
        flipped = {ins.qubits[0] for ins in tw.circuit if ins.name == "measure"
                   and ins.clbits and ins.clbits[0] in tw.flips}
        run_c = tw.circuit.remove_final_measurements()
        inst = [k for k in tw.instant if k < len(run_c.instructions)]
        dm = density.run(run_c, device, virt, during_gates=during_gates, gate_errors=True,
                         check_native=True, instant=inst)
        probs = (dm.measured_probabilities(density.device_readout(device, dm.num_qubits))
                 if readout else dm.probabilities())
        probs = untwirl_probabilities(probs, [dm.qubits.index(q) for q in flipped])
        total += z_expectation(probs, [dm.qubits.index(q) for q in qubits])
    return total / num_randomizations

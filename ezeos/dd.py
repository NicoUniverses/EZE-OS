"""Dynamical decoupling: pulse sequences in the idle gaps of a scheduled circuit.

A qubit that waits idle picks up phase from slow noise and from its neighbours. Dynamical
decoupling (DD) fills each long enough idle gap with pulses whose product is the identity, so
the ideal circuit is unchanged while that phase is echoed away. This module does it the way
qiskit-ibm-runtime 0.53.0 does when ``DynamicalDecouplingOptions.enable`` is set
(``executor/dynamical_decoupling.py`` in the PyPI wheel): schedule the circuit
(``"alap"`` or ``"asap"``), then run Qiskit's ``PadDynamicalDecoupling``
(``qiskit/transpiler/passes/scheduling/padding/dynamical_decoupling.py``, Qiskit 2.6.3, the
release pip resolved for ``qiskit>=2.3.0,<3`` on 2027-01-01) on every idle gap of every qubit.

Sequences (``make_dd_sequence``), with ``-X = RZ(pi) X RZ(-pi)``, ``Y = RZ(pi/2) X RZ(-pi/2)``
and ``-Y = RZ(-pi/2) X RZ(pi/2)`` so only ``x`` and the virtual ``rz`` are needed:

- ``"XX"``:   ``tau/2 - X - tau - X - tau/2``
- ``"XpXm"``: ``tau/2 - X - tau - (-X) - tau/2``
- ``"XY4"``:  ``tau/2 - X - tau - Y - tau - (-X) - tau - (-Y) - tau/2``

The spacing lists the fraction of the slack (gap minus pulse time) before each gate and after the
last one; the gates inside one composite pulse get spacing 0.

Padding, per gap of length ``T`` in units of ``dt``: the gap is left as a plain delay when the
qubit is not decoupled, when ``skip_reset_qubits`` is set and the gap starts at the beginning of
the circuit or right after a reset, or when the slack ``T - sum(pulse lengths)`` is not positive.
Otherwise ``taus = alignment * floor(slack * spacing / alignment)`` and the rest of the slack,
``extra``, goes to the middle interval (``int((len(taus) - 1) / 2)``) rounded down to the
alignment, with what remains added to the last interval (``"middle"``), or half of it rounded
down to the first interval and the rest to the last (``"edges"``). Gaps also run from a qubit's
last operation to the end of the circuit, and a qubit with no operation at all idles for the
whole circuit.

IBM's defaults (``options_models/dynamical_decoupling.py``): ``enable`` False, ``sequence_type``
``"XX"``, ``extra_slack_distribution`` ``"middle"``, ``scheduling_method`` ``"alap"``,
``skip_reset_qubits`` False. Timing of ``ibm_kingston``, ``ibm_pittsburgh`` and ``ibm_phoenix``
(``conf_*.json`` in the same wheel, Grok's report in grok-research PR #167): ``dt`` 4.0 ns and
``pulse_alignment`` 1. Durations in ns are turned into ``dt`` with ``round``, as Qiskit's
``duration_in_dt``.
"""
from __future__ import annotations

import math
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from .circuit import Circuit, Instruction
from .devices import Device
from .timing import Schedule, Slot, gate_duration

SEQUENCE_TYPES: Tuple[str, ...] = ("XX", "XpXm", "XY4")
DISTRIBUTIONS: Tuple[str, ...] = ("middle", "edges")
SCHEDULING_METHODS: Tuple[str, ...] = ("alap", "asap")
DEFAULT_OPTIONS: Dict[str, object] = {
    "enable": False,
    "sequence_type": "XX",
    "extra_slack_distribution": "middle",
    "scheduling_method": "alap",
    "skip_reset_qubits": False,
}
IBM_DT_NS = 4.0
IBM_PULSE_ALIGNMENT = 1

Gate = Tuple[str, Tuple[float, ...]]
_XP: List[Gate] = [("x", ())]
_XM: List[Gate] = [("rz", (math.pi,)), ("x", ()), ("rz", (-math.pi,))]
_YP: List[Gate] = [("rz", (math.pi / 2,)), ("x", ()), ("rz", (-math.pi / 2,))]
_YM: List[Gate] = [("rz", (-math.pi / 2,)), ("x", ()), ("rz", (math.pi / 2,))]
_PULSES = {"XX": [_XP, _XP], "XpXm": [_XP, _XM], "XY4": [_XP, _YP, _XM, _YM]}


def dd_sequence(sequence_type: str = "XX") -> Tuple[List[Gate], List[float]]:
    """Gates and spacing of an IBM DD sequence, as ``make_dd_sequence`` builds them.

    The spacing has one entry more than the gates and sums to 1: half an interval before the
    first pulse, a full one between pulses, half after the last, and 0 inside a composite pulse.
    """
    if sequence_type not in _PULSES:
        raise ValueError(f"unknown sequence_type {sequence_type!r}; use one of {SEQUENCE_TYPES}")
    pulses = _PULSES[sequence_type]
    delay = 1 / len(pulses)
    gates: List[Gate] = []
    spacing: List[float] = []
    for i, pulse in enumerate(pulses):
        spacing.append(delay / 2 if i == 0 else delay)
        spacing.extend([0] * (len(pulse) - 1))
        gates.extend(pulse)
    spacing.append(delay / 2)
    return gates, spacing


def constrained_taus(slack: float, spacing: Sequence[float], alignment: int = 1,
                     distribution: str = "middle") -> List[float]:
    """Delays between the DD pulses for a slack (in ``dt``), as ``PadDynamicalDecoupling._pad``.

    Each interval is ``slack * spacing`` rounded down to a multiple of ``alignment``; the extra
    slack is then placed with ``distribution`` (``"middle"`` or ``"edges"``). The result sums
    to ``slack``.
    """
    if distribution not in DISTRIBUTIONS:
        raise ValueError(f"extra_slack_distribution must be one of {DISTRIBUTIONS}")

    def floor(v: float) -> float:
        return alignment * math.floor(v / alignment)

    taus = [floor(slack * s) for s in spacing]
    extra = slack - sum(taus)
    if distribution == "middle":
        mid = int((len(taus) - 1) / 2)
        to_middle = floor(extra)
        taus[mid] += to_middle
        if extra - to_middle:
            taus[-1] += extra - to_middle
    else:
        to_begin = floor(extra / 2)
        taus[0] += to_begin
        taus[-1] += extra - to_begin
    return taus


def _durations_dt(circuit: Circuit, device: Device, virtual: Iterable[str],
                  readout_ns: Optional[float], dt_ns: float) -> List[int]:
    virt = tuple(virtual)
    return [round(gate_duration(ins, device, virt, readout_ns) / dt_ns) for ins in circuit]


def _asap(circuit: Circuit, durations: Sequence[int], order: Sequence[int]) -> Dict[int, int]:
    clock = [0] * circuit.num_qubits
    start: Dict[int, int] = {}
    for k in order:
        ins = circuit.instructions[k]
        qs = ins.qubits or tuple(range(circuit.num_qubits))
        t0 = max(clock[q] for q in qs)
        for q in qs:
            clock[q] = t0 + durations[k]
        start[k] = t0
    return start


def scheduled_starts(circuit: Circuit, durations: Sequence[int],
                     method: str = "alap") -> List[int]:
    """Start time (in ``dt``) of each instruction, as soon (``"asap"``) or as late (``"alap"``)
    as possible. ALAP is ASAP run backwards from the end of the circuit."""
    if method not in SCHEDULING_METHODS:
        raise ValueError(f"scheduling_method must be one of {SCHEDULING_METHODS}")
    n = len(circuit)
    if method == "asap":
        s = _asap(circuit, durations, range(n))
        return [s[k] for k in range(n)]
    back = _asap(circuit, durations, range(n - 1, -1, -1))
    total = max((back[k] + durations[k] for k in range(n)), default=0)
    return [total - back[k] - durations[k] for k in range(n)]


def pad_dd(circuit: Circuit, device: Device, sequence_type: str = "XX",
           scheduling_method: str = "alap", extra_slack_distribution: str = "middle",
           skip_reset_qubits: bool = False, qubits: Optional[Iterable[int]] = None,
           dt_ns: float = IBM_DT_NS, pulse_alignment: int = IBM_PULSE_ALIGNMENT,
           virtual: Iterable[str] = ("rz",),
           readout_ns: Optional[float] = None) -> Tuple[Circuit, Schedule]:
    """Insert DD sequences in the idle gaps of a native ``circuit`` on ``device``.

    Returns the new circuit, with the DD gates in time order, and its schedule in ns (every slot
    keeps the time Qiskit gives it; the gaps not filled stay idle). ``qubits`` limits DD to those
    qubits (default: all). The defaults are IBM's. The DD gates ``x`` and ``rz`` must be native
    on ``device``; ``rz`` takes zero time when it is in ``virtual``.
    """
    natives = set(device.native_gates)
    if not {"x", "rz"} <= natives:
        raise ValueError(f"DD needs x and rz, native on {device.model}: {sorted(natives)}")
    gates, spacing = dd_sequence(sequence_type)
    if extra_slack_distribution not in DISTRIBUTIONS:
        raise ValueError(f"extra_slack_distribution must be one of {DISTRIBUTIONS}")
    bad = sorted({i.name for i in circuit if i.name not in natives | {"barrier", "reset", "measure"}})
    if bad:
        raise ValueError(f"not native on {device.model}: {bad}; transpile first")
    dur = _durations_dt(circuit, device, virtual, readout_ns, dt_ns)
    starts = scheduled_starts(circuit, dur, scheduling_method)
    total = max((starts[k] + dur[k] for k in range(len(circuit))), default=0)
    virt = tuple(virtual)
    lengths = [round(gate_duration(Instruction(n, (0,), p), device, virt) / dt_ns) for n, p in gates]
    chosen = set(range(circuit.num_qubits)) if qubits is None else set(qubits)

    # events: (start_dt, rank, sub, instruction, duration_dt); a DD gate sorts before the
    # operation that closes its gap, an operation after everything in the gap before it
    events: List[Tuple[int, int, int, int, Instruction, int]] = []
    for k, ins in enumerate(circuit):
        events.append((starts[k], k, 1, 0, ins, dur[k]))

    def fill(q: int, t0: int, t1: int, after_start: bool, rank: int) -> None:
        gap = t1 - t0
        if gap % pulse_alignment:
            raise ValueError(f"gap {gap} dt on qubit {q} is not a multiple of {pulse_alignment}")
        if q not in chosen or (skip_reset_qubits and after_start):
            return
        slack = gap - sum(lengths)
        if slack <= 0:
            return
        taus = constrained_taus(slack, spacing, pulse_alignment, extra_slack_distribution)
        t = t0
        for j in range(max(len(gates), len(taus))):
            if j < len(taus) and taus[j] > 0:
                t += int(taus[j])
            if j < len(gates):
                name, params = gates[j]
                events.append((t, rank, 0, j, Instruction(name, (q,), params), lengths[j]))
                t += lengths[j]

    idle_after = [0] * circuit.num_qubits
    fresh = [True] * circuit.num_qubits
    for k in sorted(range(len(circuit)), key=lambda i: (starts[i], i)):
        ins = circuit.instructions[k]
        for q in ins.qubits or tuple(range(circuit.num_qubits)):
            if starts[k] - idle_after[q] > 0:
                fill(q, idle_after[q], starts[k], fresh[q], k)
            idle_after[q] = starts[k] + dur[k]
            fresh[q] = ins.name == "reset"
    for q in range(circuit.num_qubits):
        if total - idle_after[q] > 0:
            fill(q, idle_after[q], total, fresh[q], len(circuit))

    events.sort(key=lambda e: e[:4])
    out = Circuit(circuit.num_qubits, circuit.num_clbits, f"{circuit.name}_dd",
                  metadata=dict(circuit.metadata))
    sched = Schedule(circuit.num_qubits)
    for i, (t, _, _, _, ins, d) in enumerate(events):
        out.instructions.append(ins)
        sched.slots.append(Slot(i, ins, t * dt_ns, (t + d) * dt_ns))
    return out, sched


def dd_counts(circuit: Circuit, original: Circuit) -> Dict[int, int]:
    """Number of ``x`` pulses DD added on each qubit of ``original``."""
    def xs(c: Circuit) -> List[int]:
        n = [0] * c.num_qubits
        for ins in c:
            if ins.name == "x":
                n[ins.qubits[0]] += 1
        return n
    a, b = xs(circuit), xs(original)
    return {q: a[q] - b[q] for q in range(original.num_qubits) if a[q] != b[q]}

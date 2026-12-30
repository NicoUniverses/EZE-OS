"""Gate-level timing: an as-soon-as-possible schedule built from published gate durations.

The schedule tells how long a (native) circuit keeps each qubit busy and how long
each qubit waits idle. It is the input :mod:`ezeos.density` uses
to apply T1/T2 relaxation, and it already answers "how long does this circuit
take on that chip?" for devices whose vendor publishes typical gate times.

Only published durations are used (``Device.gate_time_1q_ns`` and
``Device.gate_time_2q_ns``); a device without them raises ``ValueError``.
Readout time is not published by most vendors: measurements take the
``readout_ns`` the caller passes, else ``Device.readout_ns`` when the vendor
publishes it, else 0.

:func:`idle_relaxation` turns each qubit's idle time into the T1/T2 decay it
suffers, using the published ``Device.t1_us`` and ``Device.t2_us``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Dict, Iterable, List, Optional, Tuple

from .circuit import Circuit, Instruction
from .devices import Device


@dataclass(frozen=True)
class Slot:
    """One scheduled instruction: index in the circuit, start and end in ns."""

    index: int
    instruction: Instruction
    start: float
    end: float

    @property
    def duration(self) -> float:
        return self.end - self.start


@dataclass
class Schedule:
    num_qubits: int
    slots: List[Slot] = field(default_factory=list)

    @property
    def duration(self) -> float:
        """Total wall time of the circuit in ns (end of the last operation)."""
        return max((s.end for s in self.slots), default=0.0)

    def busy(self) -> Dict[int, float]:
        """Time each qubit spends inside operations, in ns."""
        out = {q: 0.0 for q in range(self.num_qubits)}
        for s in self.slots:
            if s.instruction.name == "barrier":
                continue
            for q in s.instruction.qubits:
                out[q] += s.duration
        return out

    def idle(self, until_end: bool = True) -> Dict[int, float]:
        """Idle time per qubit in ns.

        With ``until_end`` (the default) a qubit idles until the whole circuit ends,
        which is what decoheres it when every qubit is read out at the end. Otherwise
        idling is counted only up to the qubit's own last operation.
        """
        busy = self.busy()
        last = {q: 0.0 for q in range(self.num_qubits)}
        for s in self.slots:
            if s.instruction.name == "barrier":
                continue
            for q in s.instruction.qubits:
                last[q] = max(last[q], s.end)
        horizon = self.duration
        return {q: (horizon if until_end else last[q]) - busy[q] for q in range(self.num_qubits)}

    def on_qubit(self, q: int) -> List[Slot]:
        return [s for s in self.slots if q in s.instruction.qubits and s.instruction.name != "barrier"]


def _readout(device: Device, readout_ns: Optional[float]) -> float:
    if readout_ns is not None:
        return float(readout_ns)
    return float(device.readout_ns) if device.readout_ns is not None else 0.0


def gate_duration(ins: Instruction, device: Device, virtual: Iterable[str] = (),
                  readout_ns: Optional[float] = None) -> float:
    """Duration in ns of one instruction on ``device``.

    Gates named in ``virtual`` (for example frame-change RZ) take zero time; a gate listed in
    ``device.gate_times_ns`` (IBM's ``xslow``) takes its own duration. Measure and
    reset take ``readout_ns``, else the device's published readout time, else 0.
    """
    if ins.name == "barrier":
        return 0.0
    if ins.name in ("measure", "reset"):
        return _readout(device, readout_ns)
    if ins.name in set(virtual):
        return 0.0
    special = dict(device.gate_times_ns)
    if ins.name in special:
        return float(special[ins.name])
    t1q, t2q = device.gate_time_1q_ns, device.gate_time_2q_ns
    if t1q is None or t2q is None:
        raise ValueError(f"{device.model} has no published gate times")
    if len(ins.qubits) == 1:
        return float(t1q)
    if len(ins.qubits) == 2:
        return float(t2q)
    raise ValueError(f"{ins.name} acts on {len(ins.qubits)} qubits; transpile to native gates first")


def schedule(circuit: Circuit, device: Device, virtual: Iterable[str] = (),
             readout_ns: Optional[float] = None, check_native: bool = True,
             instant: Iterable[int] = ()) -> Schedule:
    """As-soon-as-possible schedule of ``circuit`` on ``device``.

    Every instruction starts when all of its qubits are free; a barrier aligns its
    qubits to the latest of them. With ``check_native`` the circuit must already use
    only the device's native gates (run :func:`ezeos.transpile` first). The instructions
    whose indices are in ``instant`` take zero time and skip the native check (the Paulis
    that :mod:`ezeos.twirling` inserts).
    """
    inst = set(instant)
    if check_native:
        allowed = (set(device.native_gates) | {"measure", "barrier", "reset"} | set(virtual)
                   | {name for name, _ in device.gate_times_ns})
        bad = sorted({i.name for k, i in enumerate(circuit)
                      if i.name not in allowed and k not in inst})
        if bad:
            raise ValueError(f"not native on {device.model}: {bad}; transpile first")
    virt = tuple(virtual)
    clock = [0.0] * circuit.num_qubits
    out = Schedule(circuit.num_qubits)
    for k, ins in enumerate(circuit):
        qs = ins.qubits or tuple(range(circuit.num_qubits))
        start = max(clock[q] for q in qs) if qs else 0.0
        end = start + (0.0 if k in inst else gate_duration(ins, device, virt, readout_ns))
        for q in qs:
            clock[q] = end
        out.slots.append(Slot(k, ins, start, end))
    return out


def circuit_duration(circuit: Circuit, device: Device, virtual: Iterable[str] = (),
                     readout_ns: Optional[float] = None) -> float:
    """Wall time in ns of a native circuit on ``device`` (shortcut for ``schedule(...).duration``)."""
    return schedule(circuit, device, virtual, readout_ns).duration


def timed_devices(devices: Optional[Iterable[Device]] = None) -> List[Device]:
    """Catalog devices that publish both 1q and 2q gate times."""
    from .devices import unique

    pool = list(devices) if devices is not None else unique()
    return [d for d in pool if d.gate_time_1q_ns is not None and d.gate_time_2q_ns is not None]


def idle_relaxation(sched: Schedule, device: Device,
                    until_end: bool = True) -> Dict[int, Tuple[float, float]]:
    """T1/T2 decay each qubit suffers while idle in ``sched`` on ``device``.

    Returns ``{qubit: (gamma, coherence)}`` with ``gamma = 1 - exp(-t/T1)``, the
    probability that an excited qubit relaxes to |0>, and ``coherence = exp(-t/T2)``,
    the factor that multiplies the off-diagonal terms of its density matrix, where
    ``t`` is the qubit's idle time. These are the parameters of the thermal-relaxation
    channel (zero temperature) that :mod:`ezeos.density` applies.
    Raises ``ValueError`` when the device has no published T1/T2.
    """
    if not device.has_coherence():
        raise ValueError(f"{device.model} has no published T1/T2")
    t1_ns, t2_ns = device.t1_us * 1e3, device.t2_us * 1e3
    out: Dict[int, Tuple[float, float]] = {}
    for q, t in sched.idle(until_end).items():
        out[q] = (1.0 - math.exp(-t / t1_ns), math.exp(-t / t2_ns))
    return out


def coherent_devices(devices: Optional[Iterable[Device]] = None) -> List[Device]:
    """Catalog devices whose vendor publishes both T1 and T2."""
    from .devices import unique

    pool = list(devices) if devices is not None else unique()
    return [d for d in pool if d.has_coherence()]


def active_qubits(sched: Schedule) -> List[int]:
    """Qubits touched by at least one non-barrier instruction, in ascending order."""
    used = set()
    for s in sched.slots:
        if s.instruction.name != "barrier":
            used.update(s.instruction.qubits)
    return sorted(used)


def timing_report(circuit: Circuit, device: Device, virtual: Iterable[str] = (),
                  readout_ns: Optional[float] = None) -> str:
    """Plain-text timing report of a native circuit on ``device``.

    One header line with the wall time, then one row per active qubit with its busy and
    idle time in ns and, when the vendor publishes T1/T2, the idle relaxation
    ``gamma = 1 - exp(-t/T1)`` and ``coherence = exp(-t/T2)`` from :func:`idle_relaxation`.
    Idle time runs until the end of the circuit (every qubit is read out at the end).
    """
    sched = schedule(circuit, device, virtual, readout_ns)
    virt = ", ".join(sorted(set(virtual))) or "none"
    lines = [f"{device.model}: {sched.duration:.1f} ns wall time, "
             f"1q {device.gate_time_1q_ns:g} ns, 2q {device.gate_time_2q_ns:g} ns, "
             f"readout {_readout(device, readout_ns):g} ns, virtual gates: {virt}"]
    relax = idle_relaxation(sched, device) if device.has_coherence() else None
    head = f"{'qubit':>5} {'busy ns':>9} {'idle ns':>9}"
    if relax is not None:
        head += f" {'gamma':>9} {'coherence':>9}"
        lines.append(f"T1 {device.t1_us:g} us, T2 {device.t2_us:g} us")
    lines.append(head)
    busy, idle = sched.busy(), sched.idle()
    for q in active_qubits(sched):
        row = f"{q:>5} {busy[q]:>9.1f} {idle[q]:>9.1f}"
        if relax is not None:
            gamma, coh = relax[q]
            row += f" {gamma:>9.5f} {coh:>9.5f}"
        lines.append(row)
    if relax is None:
        lines.append("T1/T2 not published: no idle relaxation")
    return "\n".join(lines)

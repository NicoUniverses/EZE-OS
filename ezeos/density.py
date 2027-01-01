"""Density-matrix engine with T1/T2 thermal relaxation on the gate schedule.

A :class:`DensityMatrix` holds the full ``2**n x 2**n`` state, so it can carry the mixed
states that relaxation produces. :meth:`DensityMatrix.thermal_relaxation` applies the
zero-temperature thermal-relaxation channel for a time ``t`` on one qubit:

- the excited population decays by ``exp(-t/T1)`` and the lost part goes to |0>,
- every coherence between |0> and |1> of that qubit is multiplied by ``exp(-t/T2)``.

This is the channel of Qiskit Aer's ``thermal_relaxation_error(t1, t2, time)`` with
``excited_state_population=0`` and needs ``T2 <= 2*T1``, as there.

:func:`run` walks the as-soon-as-possible schedule of :func:`ezeos.timing.schedule` and
relaxes every qubit for each interval it waits idle (and, with ``during_gates``, for the
time it spends inside each gate, applied after the gate as Aer does), then idles all
qubits up to the end of the circuit, the moment they are read out. Without
``during_gates`` the total decay of an idle qubit is the one
:func:`ezeos.timing.idle_relaxation` reports.

With ``gate_errors`` every non-virtual gate is also followed by an n-qubit depolarizing
channel sized from the published median fidelity (``Device.fidelity_1q`` or
``fidelity_2q``, read as an average gate fidelity), as Qiskit Aer's basic device model
does: the depolarizing parameter is chosen so that depolarizing followed by the
relaxation inside the gate has exactly the published average gate fidelity
(:func:`depolarizing_parameter`).

Readout. :func:`readout_matrix` is Aer's ``ReadoutError`` for one qubit: row = prepared bit,
column = recorded bit, built from ``P(0|1)`` and ``P(1|0)`` (``Device.readout_flips()``: IBM's
``prob_meas0_prep1`` / ``prob_meas1_prep0`` when published, else ``1 - fidelity_readout`` for
both, as Aer's ``basic_device_readout_errors``). :func:`apply_readout` turns the exact outcome
probabilities into what the readout records, and :func:`mitigate_readout` undoes it by inverting
each qubit's matrix (tensored readout mitigation; the result can have small negative entries
when it is fed sampled frequencies). :func:`noisy_probabilities` chains the whole device model:
relaxation, gate errors and readout.

Pure Python: the cost grows as ``4**n``, so the engine stops at :data:`MAX_QUBITS`.
"""
from __future__ import annotations

import math
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from . import gates as G
from .circuit import Circuit
from .devices import Device
from .timing import Schedule, schedule

MAX_QUBITS = 8

Matrix = List[List[complex]]


def _apply_vec(vec: List[complex], m: G.Matrix, qubits: Sequence[int]) -> None:
    """Apply ``m`` (qubit 0 of ``m`` is ``qubits[0]``, little-endian) to ``vec`` in place."""
    bits = [1 << q for q in qubits]
    mask = sum(bits)
    size = 1 << len(qubits)
    for base in range(len(vec)):
        if base & mask:
            continue
        idx = []
        for local in range(size):
            i = base
            for p, b in enumerate(bits):
                if local >> p & 1:
                    i |= b
            idx.append(i)
        v = [vec[t] for t in idx]
        for r in range(size):
            row = m[r]
            vec[idx[r]] = sum(row[c] * v[c] for c in range(size))


class DensityMatrix:
    """Density matrix of ``num_qubits`` qubits; basis index bit ``q`` is qubit ``q``."""

    def __init__(self, num_qubits: int, rho: Optional[Matrix] = None):
        if num_qubits < 1:
            raise ValueError("need at least one qubit")
        if num_qubits > MAX_QUBITS:
            raise ValueError(f"{num_qubits} qubits exceeds the density-matrix limit of {MAX_QUBITS}")
        self.num_qubits = num_qubits
        #: physical qubit of each index (set by :func:`run` after :func:`compact`)
        self.qubits: List[int] = list(range(num_qubits))
        dim = 1 << num_qubits
        if rho is None:
            self.rho = [[0j] * dim for _ in range(dim)]
            self.rho[0][0] = 1 + 0j
        else:
            if len(rho) != dim or any(len(r) != dim for r in rho):
                raise ValueError(f"rho must be {dim}x{dim}")
            self.rho = [[complex(x) for x in r] for r in rho]

    @classmethod
    def from_statevector(cls, amplitudes: Sequence[complex]) -> "DensityMatrix":
        """Pure state |psi><psi| from amplitudes (or a :class:`StateVector`)."""
        amp = list(getattr(amplitudes, "amp", amplitudes))
        n = len(amp).bit_length() - 1
        if 1 << n != len(amp):
            raise ValueError("length must be a power of two")
        return cls(n, [[a * b.conjugate() for b in amp] for a in amp])

    @property
    def dim(self) -> int:
        return 1 << self.num_qubits

    def copy(self) -> "DensityMatrix":
        return DensityMatrix(self.num_qubits, self.rho)

    def trace(self) -> complex:
        return sum(self.rho[i][i] for i in range(self.dim))

    def purity(self) -> float:
        """Tr(rho^2): 1 for a pure state, 1/2**n for the maximally mixed one."""
        r = self.rho
        return sum((r[i][j] * r[j][i]).real for i in range(self.dim) for j in range(self.dim))

    def probabilities(self) -> List[float]:
        return [self.rho[i][i].real for i in range(self.dim)]

    def measured_probabilities(self, matrices: Sequence[Matrix]) -> List[float]:
        """Outcome probabilities as recorded through one readout matrix per qubit."""
        return apply_readout(self.probabilities(), matrices)

    def probability_of(self, bitstring: str) -> float:
        """Probability of ``bitstring`` written as in :class:`Result`, qubit 0 rightmost."""
        return self.rho[int(bitstring, 2)][int(bitstring, 2)].real

    def expectation_z(self, qubit: int) -> float:
        bit = 1 << qubit
        return sum((-1.0 if i & bit else 1.0) * self.rho[i][i].real for i in range(self.dim))

    def fidelity(self, amplitudes: Sequence[complex]) -> float:
        """<psi|rho|psi> against a pure state."""
        amp = list(getattr(amplitudes, "amp", amplitudes))
        if len(amp) != self.dim:
            raise ValueError("dimension mismatch")
        r = self.rho
        return sum((amp[i].conjugate() * r[i][j] * amp[j]).real
                   for i in range(self.dim) for j in range(self.dim))

    def bloch(self, qubit: int) -> Tuple[float, float, float]:
        """Bloch vector (x, y, z) of one qubit's reduced state."""
        bit = 1 << qubit
        off = sum(self.rho[i][i | bit] for i in range(self.dim) if not i & bit)
        return (2 * off.real, -2 * off.imag, self.expectation_z(qubit))

    def apply_unitary(self, m: G.Matrix, qubits: Sequence[int]) -> None:
        """rho -> U rho U^dagger with ``U`` acting on ``qubits``."""
        d = self.dim
        cols = [[self.rho[i][j] for i in range(d)] for j in range(d)]
        for c in cols:
            _apply_vec(c, m, qubits)
        conj = [[x.conjugate() for x in row] for row in m]
        rows = [[cols[j][i] for j in range(d)] for i in range(d)]
        for r in rows:
            _apply_vec(r, conj, qubits)
        self.rho = rows

    def apply_kraus(self, kraus: Iterable[G.Matrix], qubits: Sequence[int]) -> None:
        """rho -> sum_k K rho K^dagger (the Kraus operators need not be unitary)."""
        d = self.dim
        total = [[0j] * d for _ in range(d)]
        for k in kraus:
            part = self.copy()
            part.apply_unitary(k, qubits)
            for i in range(d):
                ti, pi = total[i], part.rho[i]
                for j in range(d):
                    ti[j] += pi[j]
        self.rho = total

    def thermal_relaxation(self, qubit: int, t: float, t1: float, t2: float) -> None:
        """Relax ``qubit`` for time ``t`` (same unit as ``t1`` and ``t2``), zero temperature."""
        if t < 0:
            raise ValueError("time must be non-negative")
        if t == 0:
            return
        gamma, coherence = relaxation_parameters(t, t1, t2)
        bit = 1 << qubit
        r = self.rho
        d = self.dim
        for i in range(d):
            for j in range(d):
                a, b = i & bit, j & bit
                if a and b:
                    continue
                if not a and not b:
                    r[i][j] += gamma * r[i | bit][j | bit]
                else:
                    r[i][j] *= coherence
        for i in range(d):
            if i & bit:
                for j in range(d):
                    if j & bit:
                        r[i][j] *= 1.0 - gamma

    def depolarize(self, qubits: Sequence[int], p: float) -> None:
        """rho -> (1 - p) rho + p Tr_q(rho) (x) I/2**n on ``qubits`` (Aer's ``depolarizing_error``).

        ``0 <= p <= 4**n / (4**n - 1)``; ``p = 1`` replaces those qubits by the maximally
        mixed state.
        """
        qs = list(qubits)
        n = len(qs)
        if n == 0 or len(set(qs)) != n or any(not 0 <= q < self.num_qubits for q in qs):
            raise ValueError("depolarize needs distinct qubits of this register")
        top = 4 ** n / (4 ** n - 1)
        if p < 0 or p > top * (1 + 1e-12):
            raise ValueError(f"depolarizing parameter must lie in [0, {top}]")
        if p == 0:
            return
        mask = sum(1 << q for q in qs)
        size = 1 << n
        locs = []
        for local in range(size):
            m = 0
            for k, q in enumerate(qs):
                if local >> k & 1:
                    m |= 1 << q
            locs.append(m)
        r = self.rho
        d = self.dim
        new = [[(1.0 - p) * x for x in row] for row in r]
        for i in range(d):
            if i & mask:
                continue
            for j in range(d):
                if j & mask:
                    continue
                part = sum(r[i | m][j | m] for m in locs) * (p / size)
                for m in locs:
                    new[i | m][j | m] += part
        self.rho = new

    def __repr__(self) -> str:
        return f"DensityMatrix({self.num_qubits} qubits, purity={self.purity():.6f})"


def relaxation_parameters(t: float, t1: float, t2: float) -> Tuple[float, float]:
    """``(gamma, coherence) = (1 - exp(-t/T1), exp(-t/T2))``; checks ``0 < T2 <= 2*T1``."""
    if t1 <= 0 or t2 <= 0:
        raise ValueError("T1 and T2 must be positive")
    if t2 > 2 * t1 * (1 + 1e-12):
        raise ValueError(f"T2 = {t2} exceeds 2*T1 = {2 * t1}: not a physical channel")
    return 1.0 - math.exp(-t / t1), math.exp(-t / t2)


def thermal_relaxation_kraus(t: float, t1: float, t2: float) -> List[G.Matrix]:
    """Kraus operators of the same channel: amplitude damping, then pure dephasing.

    Pure dephasing supplies the coherence factor ``exp(-t/T2) / sqrt(1 - gamma)`` that
    amplitude damping alone does not; the two commute.
    """
    gamma, coherence = relaxation_parameters(t, t1, t2)
    keep = math.sqrt(1.0 - gamma)
    lam = coherence / keep if keep > 0 else 0.0
    lam = min(1.0, lam)
    p = (1.0 - lam) / 2.0
    a0 = [[1, 0], [0, keep]]
    a1 = [[0, math.sqrt(gamma)], [0, 0]]
    out = []
    for a in (a0, a1):
        out.append([[math.sqrt(1 - p) * x for x in row] for row in a])
        out.append([[math.sqrt(p) * x * s for x in row] for row, s in zip(a, (1, -1))])
    return [[[complex(x) for x in row] for row in k] for k in out]


def average_gate_fidelity(kraus: Sequence[G.Matrix]) -> float:
    """Average gate fidelity of a channel given by Kraus operators on ``n`` qubits.

    Process fidelity ``sum_k |Tr K_k|**2 / d**2``, then ``(d * F_pro + 1) / (d + 1)``.
    """
    d = len(kraus[0])
    f_pro = sum(abs(sum(k[i][i] for i in range(d))) ** 2 for k in kraus) / d ** 2
    return (d * f_pro + 1) / (d + 1)


def relaxation_fidelity(t: float, t1: float, t2: float, num_qubits: int = 1) -> float:
    """Average gate fidelity of ``num_qubits`` qubits each relaxing for ``t``.

    Process fidelities of a tensor product multiply, so one qubit's suffices.
    """
    if t == 0:
        return 1.0
    kraus = thermal_relaxation_kraus(t, t1, t2)
    f1 = average_gate_fidelity(kraus)
    f_pro = ((3 * f1 - 1) / 2) ** num_qubits
    d = 2 ** num_qubits
    return (d * f_pro + 1) / (d + 1)


def depolarizing_parameter(error: float, num_qubits: int, relax_fidelity: float = 1.0) -> float:
    """Depolarizing ``p`` that, followed by relaxation of average fidelity ``relax_fidelity``,
    gives the average gate error ``error`` (``1 - F``); 0 when relaxation alone exceeds it.

    ``p = d (e - r) / (d (1 - r) - 1)`` with ``r = 1 - relax_fidelity``, ``e`` capped at
    ``d / (d + 1)`` and ``p`` at ``4**n / (4**n - 1)``: Qiskit Aer 0.18.4,
    ``noise/device/models.py`` ``_device_depolarizing_error``.
    """
    if num_qubits < 1:
        raise ValueError("need at least one qubit")
    if not 0 <= error <= 1:
        raise ValueError("gate error must lie in [0, 1]")
    relax_infid = 1.0 - relax_fidelity
    if error <= relax_infid:
        return 0.0
    d = 2 ** num_qubits
    error = min(error, d / (d + 1))
    p = d * (error - relax_infid) / (d * relax_fidelity - 1)
    return min(p, 4 ** num_qubits / (4 ** num_qubits - 1))


def gate_fidelities(device: Device, fidelity_1q: Optional[float] = None,
                    fidelity_2q: Optional[float] = None) -> Tuple[float, float]:
    """Published ``(1q, 2q)`` fidelities, or the overrides; raises if one is unpublished."""
    f1 = fidelity_1q if fidelity_1q is not None else device.fidelity_1q
    f2 = fidelity_2q if fidelity_2q is not None else device.fidelity_2q
    missing = [n for n, v in (("fidelity_1q", f1), ("fidelity_2q", f2)) if v is None]
    if missing:
        raise ValueError(f"{device.model} publishes no {' or '.join(missing)}; pass it explicitly")
    for v in (f1, f2):
        if not 0 < v <= 1:
            raise ValueError("a fidelity must lie in (0, 1]")
    return f1, f2


def readout_matrix(p0_given_1: float, p1_given_0: float) -> List[List[float]]:
    """``[[P(0|0), P(1|0)], [P(0|1), P(1|1)]]``: rows are the prepared bit, columns the recorded
    one, as ``qiskit_aer.noise.ReadoutError``. Needs ``P(0|1) + P(1|0) < 1`` to be invertible."""
    if min(p0_given_1, p1_given_0) < 0 or p0_given_1 + p1_given_0 >= 1:
        raise ValueError("readout flips must be >= 0 with P(0|1) + P(1|0) < 1")
    return [[1.0 - p1_given_0, p1_given_0], [p0_given_1, 1.0 - p0_given_1]]


def device_readout(device: Device, num_qubits: int) -> List[List[List[float]]]:
    """The same readout matrix for each of ``num_qubits`` qubits from ``device.readout_flips()``."""
    flips = device.readout_flips()
    if flips is None:
        raise ValueError(f"{device.model} publishes no readout error")
    return [readout_matrix(*flips)] * num_qubits


def _per_qubit(probs: Sequence[float], matrices: Sequence[Sequence[Sequence[float]]]) -> List[float]:
    out = [float(p) for p in probs]
    n = len(matrices)
    if len(out) != 1 << n:
        raise ValueError(f"{len(out)} probabilities for {n} readout matrices")
    for q, m in enumerate(matrices):
        bit = 1 << q
        for i in range(len(out)):
            if i & bit:
                continue
            p0, p1 = out[i], out[i | bit]
            out[i] = p0 * m[0][0] + p1 * m[1][0]
            out[i | bit] = p0 * m[0][1] + p1 * m[1][1]
    return out


def apply_readout(probs: Sequence[float], matrices: Sequence[Sequence[Sequence[float]]]) -> List[float]:
    """Recorded distribution: ``out[j] = sum_i probs[i] * prod_q M_q[bit_q(i)][bit_q(j)]``,
    with qubit ``q`` at bit ``q`` of the index (qubit 0 rightmost in a bitstring)."""
    return _per_qubit(probs, matrices)


def mitigate_readout(probs: Sequence[float], matrices: Sequence[Sequence[Sequence[float]]]) -> List[float]:
    """Undo :func:`apply_readout`: each qubit's matrix is inverted exactly. On exact recorded
    probabilities this returns the true ones; on sampled frequencies entries can go negative."""
    inverses = []
    for m in matrices:
        det = m[0][0] * m[1][1] - m[0][1] * m[1][0]
        if det <= 0:
            raise ValueError("readout matrix is not invertible")
        inverses.append([[m[1][1] / det, -m[0][1] / det], [-m[1][0] / det, m[0][0] / det]])
    return _per_qubit(probs, inverses)


def compact(circuit: Circuit) -> Tuple[Circuit, List[int]]:
    """The circuit restricted to the qubits it uses, and the original index of each.

    A transpiled circuit is as wide as the chip (108 qubits on Cepheus); its schedule
    and its state only involve the qubits that some gate touches.
    """
    used = sorted({q for ins in circuit if ins.name != "barrier" for q in ins.qubits})
    kept = used or [0]
    pos = {q: k for k, q in enumerate(kept)}
    out = Circuit(len(kept), name=circuit.name)
    for ins in circuit:
        if ins.name == "barrier":
            qs = [pos[q] for q in (ins.qubits or kept) if q in pos]
            out.append("barrier", qs or list(range(len(kept))))
        else:
            out.append(ins.name, [pos[q] for q in ins.qubits], ins.params)
    return out, kept


def run(circuit: Circuit, device: Optional[Device] = None, virtual: Iterable[str] = (),
        readout_ns: Optional[float] = None, during_gates: bool = False,
        t1_us: Optional[float] = None, t2_us: Optional[float] = None,
        check_native: bool = True, gate_errors: bool = False,
        fidelity_1q: Optional[float] = None,
        fidelity_2q: Optional[float] = None, instant: Iterable[int] = (),
        sched: Optional[Schedule] = None) -> DensityMatrix:
    """Final density matrix of a native circuit with T1/T2 relaxation from its schedule.

    T1/T2 come from ``t1_us``/``t2_us`` when given, else from the device's published
    values. With no device the circuit runs noiselessly (no schedule). Measurements and
    resets are not modelled: leave them out; every qubit idles until the circuit ends.
    A circuit wider than :data:`MAX_QUBITS` is first reduced with :func:`compact`; the
    result's ``qubits`` then lists the original qubit of each index.

    ``gate_errors`` adds the depolarizing channel after each gate (not after the gates
    named in ``virtual``), from the published fidelities or ``fidelity_1q``/``fidelity_2q``;
    gates on three or more qubits are refused there, as no vendor publishes their fidelity.

    The instructions whose indices are in ``instant`` are applied as perfect, zero-time
    unitaries (no relaxation, no gate error, no native check).

    ``sched`` replaces the as-soon-as-possible schedule with a given one whose slots are the
    instructions of ``circuit`` (the schedule :func:`ezeos.dd.pad_dd` returns); the circuit is
    then run as it is, without :func:`compact`.
    """
    for ins in circuit:
        if ins.name in ("measure", "reset"):
            raise ValueError("density.run() takes a circuit without measure or reset")
    kept = list(range(circuit.num_qubits))
    if sched is not None:
        if [s.instruction for s in sched.slots] != list(circuit):
            raise ValueError("sched does not schedule this circuit")
        if device is None:
            raise ValueError("a schedule needs a device")
    elif circuit.num_qubits > MAX_QUBITS:
        circuit, kept = compact(circuit)
    inst = frozenset(instant)
    fids = None
    if gate_errors:
        if device is None:
            raise ValueError("gate_errors needs a device")
        fids = gate_fidelities(device, fidelity_1q, fidelity_2q)
    dm = _run(circuit, device, virtual, readout_ns, during_gates, t1_us, t2_us, check_native,
              fids, inst, sched)
    dm.qubits = kept
    return dm


def _run(circuit: Circuit, device: Optional[Device], virtual: Iterable[str],
         readout_ns: Optional[float], during_gates: bool, t1_us: Optional[float],
         t2_us: Optional[float], check_native: bool,
         fids: Optional[Tuple[float, float]] = None,
         instant: frozenset = frozenset(),
         given: Optional[Schedule] = None) -> DensityMatrix:
    dm = DensityMatrix(circuit.num_qubits)
    if device is None:
        for ins in circuit:
            if ins.name != "barrier":
                dm.apply_unitary(ins.unitary(), ins.qubits)
        return dm
    t1 = t1_us if t1_us is not None else device.t1_us
    t2 = t2_us if t2_us is not None else device.t2_us
    if t1 is None or t2 is None:
        raise ValueError(f"{device.model} has no published T1/T2; pass t1_us and t2_us")
    t1_ns, t2_ns = t1 * 1e3, t2 * 1e3
    relaxation_parameters(0.0, t1_ns, t2_ns)
    sched = given if given is not None else schedule(circuit, device, virtual, readout_ns,
                                                     check_native, instant)
    virt = set(virtual)
    clock = [0.0] * circuit.num_qubits
    for slot in sorted(sched.slots, key=lambda s: (s.start, s.index)):
        ins = slot.instruction
        if ins.name == "barrier":
            continue
        for q in ins.qubits:
            dm.thermal_relaxation(q, slot.start - clock[q], t1_ns, t2_ns)
        dm.apply_unitary(ins.unitary(), ins.qubits)
        if slot.index in instant:
            continue
        if fids is not None and ins.name not in virt:
            n = len(ins.qubits)
            if n > 2:
                raise ValueError(f"no published fidelity for the {n}-qubit gate {ins.name}")
            relax = (relaxation_fidelity(slot.duration, t1_ns, t2_ns, n)
                     if during_gates else 1.0)
            dm.depolarize(ins.qubits, depolarizing_parameter(1.0 - fids[n - 1], n, relax))
        for q in ins.qubits:
            if during_gates:
                dm.thermal_relaxation(q, slot.duration, t1_ns, t2_ns)
            clock[q] = slot.end
    for q in range(circuit.num_qubits):
        dm.thermal_relaxation(q, sched.duration - clock[q], t1_ns, t2_ns)
    return dm


def idle_fidelity(circuit: Circuit, device: Device, virtual: Iterable[str] = (),
                  during_gates: bool = False) -> float:
    """Fidelity of the relaxed final state against the ideal one (gates are perfect)."""
    from .simulator import statevector

    if circuit.num_qubits > MAX_QUBITS:
        circuit = compact(circuit)[0]
    ideal = statevector(circuit)
    return run(circuit, device, virtual, during_gates=during_gates).fidelity(ideal)


def noisy_fidelity(circuit: Circuit, device: Device, virtual: Iterable[str] = (),
                   during_gates: bool = True) -> float:
    """Fidelity of the final state against the ideal one with relaxation and gate errors
    from the device's published T1/T2 and median 1q/2q fidelities."""
    from .simulator import statevector

    if circuit.num_qubits > MAX_QUBITS:
        circuit = compact(circuit)[0]
    ideal = statevector(circuit)
    dm = run(circuit, device, virtual, during_gates=during_gates, gate_errors=True)
    return dm.fidelity(ideal)


def noisy_probabilities(circuit: Circuit, device: Device, virtual: Iterable[str] = (),
                        during_gates: bool = True) -> List[float]:
    """Outcome probabilities as the device's readout records them, with relaxation, gate errors
    and readout error from the published figures (index ``i``: qubit ``q`` at bit ``q``).
    For a circuit wider than :data:`MAX_QUBITS` the qubits are those of :func:`compact`."""
    dm = run(circuit, device, virtual, during_gates=during_gates, gate_errors=True)
    return dm.measured_probabilities(device_readout(device, dm.num_qubits))

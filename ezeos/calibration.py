"""Calibration snapshots in IBM's BackendProperties format.

IBM publishes per-qubit and per-gate calibration data as a ``BackendProperties``
dictionary: ``backend.properties().to_dict()`` on a live backend, and the
``props_<name>.json`` files shipped with the fake backends of qiskit-ibm-runtime.
This module reads that dictionary without Qiskit, converts every value to the
units EZE OS uses (µs for coherence, ns for durations), summarises it by
median, and can copy the medians onto a catalog :class:`~ezeos.devices.Device`.

Readout asymmetry. Besides ``readout_error`` IBM reports per qubit ``prob_meas0_prep1`` (a qubit
prepared in |1> read as 0) and ``prob_meas1_prep0`` (|0> read as 1). Qiskit Aer 0.18.4 builds its
readout error from that pair when both are present, and from ``readout_error`` for both flips
otherwise (``noise/device/parameters.py``, ``readout_error_values``). In the 0.52.1 / 0.53.0
snapshots ``readout_error`` is the mean of the pair on most but not all qubits (8 of 156 differ on
ibm_kingston), so the pair is kept as reported, never derived from ``readout_error``.

Failed qubits and couplers. IBM's canonical flag is the ``operational`` property of a qubit or a
gate: ``BackendProperties.is_qubit_operational()`` / ``is_gate_operational()`` /
``faulty_qubits()`` / ``faulty_gates()`` in qiskit-ibm-runtime 0.52.1
(``qiskit_ibm_runtime/models/backend_properties.py``, lines 322-352 and 461-473) return
``bool(value)`` and assume ``True`` when the property is missing. The ``props_*.json`` files of
that release carry no ``operational`` entry at all, so for them EZE OS falls back to a heuristic
that is NOT an IBM mechanism: a two-qubit gate reported with ``gate_error >= 1`` fails every time
and is treated as failed. ``operational`` is always read first; the heuristic only covers gates
that have no flag. See ``failure_source()``.
"""
from __future__ import annotations

import dataclasses
import json
import statistics
from dataclasses import dataclass, field
from typing import Dict, List, Mapping, Optional, Tuple

from .devices import Device

_TO_US = {"s": 1e6, "ms": 1e3, "us": 1.0, "µs": 1.0, "ns": 1e-3}
_TO_NS = {"s": 1e9, "ms": 1e6, "us": 1e3, "µs": 1e3, "ns": 1.0}


def _convert(value: float, unit: str, table: Mapping[str, float]) -> float:
    try:
        return float(value) * table[unit]
    except KeyError:
        raise ValueError(f"unknown unit {unit!r}") from None


@dataclass(frozen=True)
class Calibration:
    """One calibration snapshot: qubit figures and gate figures, already in EZE OS units."""
    backend: str
    date: str
    t1_us: Dict[int, float] = field(default_factory=dict)
    t2_us: Dict[int, float] = field(default_factory=dict)
    readout_error: Dict[int, float] = field(default_factory=dict)
    readout_ns: Dict[int, float] = field(default_factory=dict)
    gate_error: Dict[Tuple[str, Tuple[int, ...]], float] = field(default_factory=dict)
    gate_ns: Dict[Tuple[str, Tuple[int, ...]], float] = field(default_factory=dict)
    qubit_operational: Dict[int, bool] = field(default_factory=dict)
    gate_operational: Dict[Tuple[str, Tuple[int, ...]], bool] = field(default_factory=dict)
    # IBM's prob_meas0_prep1 (P(0|1)) and prob_meas1_prep0 (P(1|0)) per qubit
    p0_given_1: Dict[int, float] = field(default_factory=dict)
    p1_given_0: Dict[int, float] = field(default_factory=dict)

    def gate_errors(self, name: str) -> List[float]:
        return [v for (g, _), v in self.gate_error.items() if g == name]

    def gate_lengths(self, name: str) -> List[float]:
        return [v for (g, _), v in self.gate_ns.items() if g == name]

    def couplers(self, gate: str = "cz") -> Dict[Tuple[int, int], float]:
        """Error of each two-qubit coupler, one entry per unordered pair ``(low, high)``.

        IBM lists a symmetric gate such as CZ once per direction; when the two directions differ
        the worse (larger) error is kept, so a coupler never looks better than its worst side.
        """
        out: Dict[Tuple[int, int], float] = {}
        for (g, qubits), err in self.gate_error.items():
            if g != gate or len(qubits) != 2:
                continue
            pair = (min(qubits), max(qubits))
            out[pair] = max(err, out.get(pair, err))
        return out

    def faulty_qubits(self) -> List[int]:
        """Qubits whose ``operational`` flag is false (sorted). Without the flag a qubit counts as
        operational, exactly as ``BackendProperties.is_qubit_operational()`` does."""
        return sorted(q for q, ok in self.qubit_operational.items() if not ok)

    def _flagged_pairs(self, gate: str) -> Dict[Tuple[int, int], bool]:
        """``operational`` per unordered pair; a pair is down if either direction is down."""
        out: Dict[Tuple[int, int], bool] = {}
        for (g, qubits), ok in self.gate_operational.items():
            if g != gate or len(qubits) != 2:
                continue
            pair = (min(qubits), max(qubits))
            out[pair] = ok and out.get(pair, True)
        return out

    def failure_source(self, gate: str = "cz") -> str:
        """Where ``failed_couplers(gate)`` gets its answer: ``"operational"`` when every coupler
        carries IBM's flag, ``"gate_error"`` (the heuristic) when none does, ``"mixed"`` otherwise."""
        flagged = set(self._flagged_pairs(gate))
        pairs = set(self.couplers(gate)) | flagged
        if not flagged:
            return "gate_error"
        return "operational" if flagged >= pairs else "mixed"

    def failed_couplers(self, gate: str = "cz") -> List[Tuple[int, int]]:
        """Couplers that cannot carry a two-qubit gate in this snapshot (sorted).

        A coupler with an ``operational`` flag is failed exactly when the flag is false, whatever its
        error. Only a coupler without the flag falls back to the heuristic ``gate_error >= 1``
        (every application fails); IBM does not define that rule."""
        flags = self._flagged_pairs(gate)
        failed = {pair for pair, ok in flags.items() if not ok}
        failed |= {pair for pair, err in self.couplers(gate).items() if pair not in flags and err >= 1.0}
        return sorted(failed)

    def worst_qubits(self, n: int = 5, by: str = "readout_error") -> List[Tuple[int, float]]:
        """The ``n`` weakest qubits: highest ``readout_error``, or lowest ``t1_us`` / ``t2_us``."""
        if by == "readout_error":
            values, reverse = self.readout_error, True
        elif by in ("t1_us", "t2_us"):
            values, reverse = getattr(self, by), False
        else:
            raise ValueError(f"cannot rank qubits by {by!r}; use readout_error, t1_us or t2_us")
        return sorted(values.items(), key=lambda kv: (-kv[1] if reverse else kv[1], kv[0]))[:max(n, 0)]

    def medians(self, gate_1q: str = "sx", gate_2q: str = "cz") -> Dict[str, Optional[float]]:
        """Median of every figure. Missing data gives ``None``, never a default."""
        def med(values):
            values = list(values)
            return statistics.median(values) if values else None
        return {
            "t1_us": med(self.t1_us.values()),
            "t2_us": med(self.t2_us.values()),
            "readout_error": med(self.readout_error.values()),
            "readout_ns": med(self.readout_ns.values()),
            "p0_given_1": med(self.p0_given_1.values()),
            "p1_given_0": med(self.p1_given_0.values()),
            "error_1q": med(self.gate_errors(gate_1q)),
            "error_2q": med(self.gate_errors(gate_2q)),
            "gate_1q_ns": med(self.gate_lengths(gate_1q)),
            "gate_2q_ns": med(self.gate_lengths(gate_2q)),
        }


def from_properties(props: Mapping) -> Calibration:
    """Parse a BackendProperties dictionary (``backend_name``, ``last_update_date``,
    ``qubits`` as lists of ``{name, value, unit}`` and ``gates`` with ``parameters``)."""
    t1, t2, ro_err, ro_len, q_ok, p01, p10 = {}, {}, {}, {}, {}, {}, {}
    for q, entries in enumerate(props.get("qubits", [])):
        for e in entries:
            name, unit = e.get("name"), e.get("unit", "")
            if name == "T1":
                t1[q] = _convert(e["value"], unit, _TO_US)
            elif name == "T2":
                t2[q] = _convert(e["value"], unit, _TO_US)
            elif name == "readout_error":
                ro_err[q] = float(e["value"])
            elif name == "readout_length":
                ro_len[q] = _convert(e["value"], unit, _TO_NS)
            elif name == "operational":
                q_ok[q] = bool(e["value"])
            elif name == "prob_meas0_prep1":
                p01[q] = float(e["value"])
            elif name == "prob_meas1_prep0":
                p10[q] = float(e["value"])
    g_err, g_len, g_ok = {}, {}, {}
    for g in props.get("gates", []):
        key = (g["gate"], tuple(g["qubits"]))
        for p in g.get("parameters", []):
            if p["name"] == "gate_error":
                g_err[key] = float(p["value"])
            elif p["name"] == "gate_length":
                g_len[key] = _convert(p["value"], p.get("unit", "ns"), _TO_NS)
            elif p["name"] == "operational":
                g_ok[key] = bool(p["value"])
    return Calibration(str(props.get("backend_name", "")), str(props.get("last_update_date", "")),
                       t1, t2, ro_err, ro_len, g_err, g_len, q_ok, g_ok, p01, p10)


def load(path: str) -> Calibration:
    """Read a ``props_<name>.json`` file (or any saved ``properties().to_dict()``)."""
    with open(path, encoding="utf-8") as fh:
        return from_properties(json.load(fh))


def working_device(device: Device, cal: Calibration, gate_2q: str = "cz") -> Device:
    """Copy of ``device`` without the couplers the snapshot reports as failed, nor any coupler that
    touches a faulty qubit, so that :func:`ezeos.transpile.transpile` routes around them. A snapshot that lists a coupler the
    device does not have is rejected: it belongs to another chip or another qubit numbering."""
    edges = device.coupling_map()
    known = {(min(a, b), max(a, b)) for a, b in edges}
    foreign = sorted(set(cal.couplers(gate_2q)) - known)
    if foreign:
        raise ValueError(f"snapshot {cal.backend!r} has couplers not in {device.key!r}: {foreign[:5]}")
    failed = set(cal.failed_couplers(gate_2q))
    bad_qubits = set(cal.faulty_qubits())
    failed |= {p for p in known if p[0] in bad_qubits or p[1] in bad_qubits}
    if not failed:
        return device
    kept = [e for e in edges if (min(e), max(e)) not in failed]
    return dataclasses.replace(device, topology=lambda: list(kept))


_SOURCE_LABEL = {"operational": "IBM 'operational' flag",
                 "gate_error": "heuristic gate_error >= 1, no 'operational' flag",
                 "mixed": "'operational' flag where present, else gate_error >= 1"}


def report(cal: Calibration, gate_1q: str = "sx", gate_2q: str = "cz") -> str:
    """Plain-text summary of a snapshot: medians, failed couplers and weakest qubits."""
    m = cal.medians(gate_1q, gate_2q)
    labels = (("T1 (us)", "t1_us"), ("T2 (us)", "t2_us"), ("readout error", "readout_error"),
              ("readout (ns)", "readout_ns"), ("P(0|1)", "p0_given_1"), ("P(1|0)", "p1_given_0"),
              (f"{gate_1q} error", "error_1q"),
              (f"{gate_2q} error", "error_2q"), (f"{gate_1q} (ns)", "gate_1q_ns"),
              (f"{gate_2q} (ns)", "gate_2q_ns"))
    lines = [f"{cal.backend or '(unnamed)'} calibration of {cal.date or 'unknown date'}",
             f"qubits: {len(cal.t1_us)}, couplers: {len(cal.couplers(gate_2q))}"]
    for label, key in labels:
        value = m[key]
        lines.append(f"  median {label:<16} {'-' if value is None else f'{value:.4g}'}")
    failed = cal.failed_couplers(gate_2q)
    lines.append(f"failed couplers: {', '.join(f'{a}-{b}' for a, b in failed) if failed else 'none'}"
                 f" (from {_SOURCE_LABEL[cal.failure_source(gate_2q)]})")
    faulty = cal.faulty_qubits()
    if faulty:
        lines.append("faulty qubits: " + ", ".join(f"q{q}" for q in faulty))
    worst = cal.worst_qubits(3)
    if worst:
        lines.append("worst readout: " + ", ".join(f"q{q} {e:.3g}" for q, e in worst))
    return "\n".join(lines)


def apply(device: Device, cal: Calibration, gate_1q: str = "sx", gate_2q: str = "cz") -> Device:
    """Copy of ``device`` with the snapshot's medians; fields without data stay as they were."""
    m = cal.medians(gate_1q, gate_2q)
    changes = {}
    for dev_field, key, transform in (
        ("fidelity_1q", "error_1q", lambda e: 1.0 - e),
        ("fidelity_2q", "error_2q", lambda e: 1.0 - e),
        ("fidelity_readout", "readout_error", lambda e: 1.0 - e),
        ("t1_us", "t1_us", float), ("t2_us", "t2_us", float),
        ("readout_ns", "readout_ns", float),
        ("gate_time_1q_ns", "gate_1q_ns", float), ("gate_time_2q_ns", "gate_2q_ns", float),
    ):
        if m[key] is not None:
            changes[dev_field] = transform(m[key])
    # the asymmetry travels as a pair; a snapshot with readout_error but no pair drops the device's
    # old pair, so readout_flips() falls back to the snapshot's own symmetric figure
    if m["p0_given_1"] is not None and m["p1_given_0"] is not None:
        changes["readout_p0_given_1"] = m["p0_given_1"]
        changes["readout_p1_given_0"] = m["p1_given_0"]
    elif m["readout_error"] is not None:
        changes["readout_p0_given_1"] = changes["readout_p1_given_0"] = None
    return dataclasses.replace(device, **changes)

"""Calibration snapshots in IBM's BackendProperties format.

IBM publishes per-qubit and per-gate calibration data as a ``BackendProperties``
dictionary: ``backend.properties().to_dict()`` on a live backend, and the
``props_<name>.json`` files shipped with the fake backends of qiskit-ibm-runtime.
This module reads that dictionary without Qiskit, converts every value to the
units EZE OS uses (µs for coherence, ns for durations), summarises it by
median, and can copy the medians onto a catalog :class:`~ezeos.devices.Device`.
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

    def failed_couplers(self, gate: str = "cz") -> List[Tuple[int, int]]:
        """Couplers whose reported error is 1 or more: every application fails, so none of them
        can carry a two-qubit gate in this snapshot (sorted)."""
        return sorted(pair for pair, err in self.couplers(gate).items() if err >= 1.0)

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
            "error_1q": med(self.gate_errors(gate_1q)),
            "error_2q": med(self.gate_errors(gate_2q)),
            "gate_1q_ns": med(self.gate_lengths(gate_1q)),
            "gate_2q_ns": med(self.gate_lengths(gate_2q)),
        }


def from_properties(props: Mapping) -> Calibration:
    """Parse a BackendProperties dictionary (``backend_name``, ``last_update_date``,
    ``qubits`` as lists of ``{name, value, unit}`` and ``gates`` with ``parameters``)."""
    t1, t2, ro_err, ro_len = {}, {}, {}, {}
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
    g_err, g_len = {}, {}
    for g in props.get("gates", []):
        key = (g["gate"], tuple(g["qubits"]))
        for p in g.get("parameters", []):
            if p["name"] == "gate_error":
                g_err[key] = float(p["value"])
            elif p["name"] == "gate_length":
                g_len[key] = _convert(p["value"], p.get("unit", "ns"), _TO_NS)
    return Calibration(str(props.get("backend_name", "")), str(props.get("last_update_date", "")),
                       t1, t2, ro_err, ro_len, g_err, g_len)


def load(path: str) -> Calibration:
    """Read a ``props_<name>.json`` file (or any saved ``properties().to_dict()``)."""
    with open(path, encoding="utf-8") as fh:
        return from_properties(json.load(fh))


def working_device(device: Device, cal: Calibration, gate_2q: str = "cz") -> Device:
    """Copy of ``device`` without the couplers the snapshot reports as failed, so that
    :func:`ezeos.transpile.transpile` routes around them. A snapshot that lists a coupler the
    device does not have is rejected: it belongs to another chip or another qubit numbering."""
    edges = device.coupling_map()
    known = {(min(a, b), max(a, b)) for a, b in edges}
    foreign = sorted(set(cal.couplers(gate_2q)) - known)
    if foreign:
        raise ValueError(f"snapshot {cal.backend!r} has couplers not in {device.key!r}: {foreign[:5]}")
    failed = set(cal.failed_couplers(gate_2q))
    if not failed:
        return device
    kept = [e for e in edges if (min(e), max(e)) not in failed]
    return dataclasses.replace(device, topology=lambda: list(kept))


def report(cal: Calibration, gate_1q: str = "sx", gate_2q: str = "cz") -> str:
    """Plain-text summary of a snapshot: medians, failed couplers and weakest qubits."""
    m = cal.medians(gate_1q, gate_2q)
    labels = (("T1 (us)", "t1_us"), ("T2 (us)", "t2_us"), ("readout error", "readout_error"),
              ("readout (ns)", "readout_ns"), (f"{gate_1q} error", "error_1q"),
              (f"{gate_2q} error", "error_2q"), (f"{gate_1q} (ns)", "gate_1q_ns"),
              (f"{gate_2q} (ns)", "gate_2q_ns"))
    lines = [f"{cal.backend or '(unnamed)'} calibration of {cal.date or 'unknown date'}",
             f"qubits: {len(cal.t1_us)}, couplers: {len(cal.couplers(gate_2q))}"]
    for label, key in labels:
        value = m[key]
        lines.append(f"  median {label:<16} {'-' if value is None else f'{value:.4g}'}")
    failed = cal.failed_couplers(gate_2q)
    lines.append(f"failed couplers: {', '.join(f'{a}-{b}' for a, b in failed) if failed else 'none'}")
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
    return dataclasses.replace(device, **changes)

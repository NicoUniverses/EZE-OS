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

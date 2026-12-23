"""Pegasus graphs of D-Wave Advantage annealers (step 2 of minor-embedding in the ROADMAP).

Advantage QPUs place a QUBO on a Pegasus lattice P(m) by minor embedding, like the Zephyr
lattice of Advantage2 in :mod:`ezeos.zephyr`. This module builds the ideal lattice with the
same node labels D-Wave uses, so an embedding written here can be checked with
:func:`ezeos.zephyr.verify_embedding` and sent unchanged.

Topology as defined in dwave-graphs 1.3.0, ``dwave/graphs/topologies/pegasus.py``
(``pegasus_graph`` at line 32; Boothby, King, Roy, Lanting, "Next-Generation Topology of
D-Wave Quantum Processors", 2020). A node has the Pegasus index (u, w, k, z):

* u: orientation (0 vertical, 1 horizontal); 0 <= w < m; 0 <= k < 12; 0 <= z < m-1
* linear index ``q = ((u*m + w)*12 + k)*(m-1) + z`` (line 183)
* edges: external (u,w,k,z)~(u,w,k,z+1); odd (u,w,2k,z)~(u,w,2k+1,z); internal
  (0,w0,k0,z0)~(1,w1,k1,z1) when w1 = z0 + [k1 < S0[k0]] and z1 = w0 - [k0 < S1[k1]]
* 24m(m-1) nodes, or 24m(m-1) - 8(m-1) when only the main component (the "fabric",
  ``fabric_only=True``, the default) is kept; maximum degree 15 ("The maximum degree of
  this graph is 15", line 118)
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import product
from typing import Dict, Iterator, List, Sequence, Set, Tuple

from .zephyr import SOLVER_DOCS, Edge

PegasusIndex = Tuple[int, int, int, int]

# The eight preconfigured offset pairs (S0 vertical, S1 horizontal) of dwave-graphs 1.3.0
# ``pegasus_graph(offsets_index=...)``; index 0 is the default and the one D-Wave's own
# ``pegasus_graph(16)`` uses for Advantage.
OFFSETS: Tuple[Tuple[Tuple[int, ...], Tuple[int, ...]], ...] = (
    ((2, 2, 2, 2, 10, 10, 10, 10, 6, 6, 6, 6), (6, 6, 6, 6, 2, 2, 2, 2, 10, 10, 10, 10)),
    ((2, 2, 2, 2, 10, 10, 10, 10, 6, 6, 6, 6), (2, 2, 2, 2, 10, 10, 10, 10, 6, 6, 6, 6)),
    ((2, 2, 2, 2, 10, 10, 10, 10, 6, 6, 6, 6), (10, 10, 10, 10, 6, 6, 6, 6, 2, 2, 2, 2)),
    ((10, 10, 10, 10, 6, 6, 6, 6, 2, 2, 2, 2), (10, 10, 10, 10, 6, 6, 6, 6, 2, 2, 2, 2)),
    ((10, 10, 10, 10, 6, 6, 6, 6, 2, 2, 2, 2), (2, 2, 2, 2, 6, 6, 6, 6, 10, 10, 10, 10)),
    ((6, 6, 2, 2, 2, 2, 10, 10, 10, 10, 6, 6), (6, 6, 2, 2, 2, 2, 10, 10, 10, 10, 6, 6)),
    ((6, 6, 2, 2, 2, 2, 10, 10, 10, 10, 6, 6), (6, 6, 10, 10, 10, 10, 2, 2, 2, 2, 6, 6)),
    ((6,) * 12, (6,) * 12),
)


def _check(m: int) -> None:
    if m < 2:
        raise ValueError(f"Pegasus needs m >= 2 (P(1) has no qubits), got m={m}")


def linear_index(u: int, w: int, k: int, z: int, m: int) -> int:
    """Linear qubit label of a Pegasus index, as D-Wave numbers Advantage qubits."""
    _check(m)
    if not (u in (0, 1) and 0 <= w < m and 0 <= k < 12 and 0 <= z < m - 1):
        raise ValueError(f"({u}, {w}, {k}, {z}) is not a node of P({m})")
    return ((u * m + w) * 12 + k) * (m - 1) + z


def pegasus_index(q: int, m: int) -> PegasusIndex:
    """Inverse of :func:`linear_index`."""
    _check(m)
    if not 0 <= q < 24 * m * (m - 1):
        raise ValueError(f"qubit {q} is outside P({m})")
    q, z = divmod(q, m - 1)
    q, k = divmod(q, 12)
    u, w = divmod(q, m)
    return u, w, k, z


def _fabric_bounds(m: int, offsets_index: int, fabric_only: bool) -> Tuple[Tuple[int, int], Tuple[int, int]]:
    """(start, end) per orientation: k must be >= start[u] in w = 0 and < 12 - end[u] in w = m-1."""
    s0, s1 = OFFSETS[offsets_index]
    if not fabric_only:
        return (0, 0), (0, 0)
    return (min(s1), min(s0)), (12 - max(s1), 12 - max(s0))


def _in_fabric(p: PegasusIndex, m: int, start, end) -> bool:
    u, w, k, _ = p
    if w == 0 and k < start[u]:
        return False
    if w == m - 1 and k >= 12 - end[u]:
        return False
    return True


def _raw_edges(m: int, offsets_index: int) -> Iterator[Tuple[PegasusIndex, PegasusIndex]]:
    s0, s1 = OFFSETS[offsets_index]
    for u, w, k, z in product((0, 1), range(m), range(12), range(m - 2)):
        yield (u, w, k, z), (u, w, k, z + 1)                            # external
    for u, w, k, z in product((0, 1), range(m), range(0, 12, 2), range(m - 1)):
        yield (u, w, k, z), (u, w, k + 1, z)                            # odd
    for w, k0, k1, z in product(range(m), range(12), range(12), range(m - 1)):
        w1, z1 = z + (k1 < s0[k0]), w - (k0 < s1[k1])                   # internal
        if 0 <= w1 < m and 0 <= z1 < m - 1:
            yield (0, w, k0, z), (1, w1, k1, z1)


def pegasus_edges(m: int, fabric_only: bool = True, offsets_index: int = 0) -> List[Edge]:
    """Sorted couplers (q1 < q2) of the ideal Pegasus lattice P(m)."""
    _check(m)
    if not 0 <= offsets_index < len(OFFSETS):
        raise ValueError(f"offsets_index must be 0..{len(OFFSETS) - 1}, got {offsets_index}")
    start, end = _fabric_bounds(m, offsets_index, fabric_only)
    out = set()
    for p, r in _raw_edges(m, offsets_index):
        if _in_fabric(p, m, start, end) and _in_fabric(r, m, start, end):
            a, b = linear_index(*p, m), linear_index(*r, m)
            out.add((min(a, b), max(a, b)))
    return sorted(out)


def pegasus_nodes(m: int, fabric_only: bool = True, offsets_index: int = 0) -> List[int]:
    """Qubits of P(m): all 24m(m-1) labels, or only those of the main component."""
    _check(m)
    start, end = _fabric_bounds(m, offsets_index, fabric_only)
    return [linear_index(*p, m) for p in product((0, 1), range(m), range(12), range(m - 1))
            if _in_fabric(p, m, start, end)]


def node_count(m: int, fabric_only: bool = True) -> int:
    """Formulas of the dwave-graphs docstring, valid for the default offsets."""
    _check(m)
    return 24 * m * (m - 1) - (8 * (m - 1) if fabric_only else 0)


@dataclass(frozen=True)
class PegasusSolver:
    """A D-Wave Advantage solver: ideal fabric and published working-graph size."""

    name: str
    m: int
    working_qubits: int
    working_couplers: int
    read_on: str
    changes: Tuple[Tuple[str, str, str], ...] = ()   # (date, solver version, change) as listed
    source: str = SOLVER_DOCS

    def ideal_qubits(self) -> int:
        return node_count(self.m)

    def ideal_couplers(self) -> int:
        return len(pegasus_edges(self.m))

    def known_removed_qubits(self) -> List[int]:
        """Qubits the change log names as removed; not the full list of missing qubits."""
        out: List[int] = []
        for _, _, change in self.changes:
            if change.startswith("removed qubits "):
                out += [int(q) for q in change[len("removed qubits "):].split(", ")]
        return sorted(out)


# D-Wave Per-QPU Solver Properties (read 2026-12-23): Advantage_system6 is the only Pegasus
# solver listed, "P16", 5612 qubits and 40088 couplers, with this working-graph change log.
SOLVERS: Dict[str, PegasusSolver] = {s.name: s for s in (
    PegasusSolver("Advantage_system6", 16, 5612, 40088, "2026-12-23", (
        ("2026-05-27", "Advantage_system6", "Name change"),
        ("2024-02-28", "Advantage_system6.4", "removed qubits 104, 119"),
        ("2023-10-18", "Advantage_system6.3", "Only couplers removed"),
        ("2023-05-31", "Advantage_system6.2", "removed qubits 727, 742"),
        ("2022-05-12", "Advantage_system6.1", "First solver release"),
    )),
)}


def report(name: str = "Advantage_system6") -> str:
    if name not in SOLVERS:
        raise KeyError(f"unknown solver '{name}'; known: {', '.join(SOLVERS)}")
    s = SOLVERS[name]
    iq, ic = s.ideal_qubits(), s.ideal_couplers()
    lines = [
        f"{s.name}: Pegasus P({s.m}), max degree 15",
        f"  ideal fabric  : {iq} qubits, {ic} couplers",
        f"  working graph : {s.working_qubits} qubits ({s.working_qubits / iq:.1%}), "
        f"{s.working_couplers} couplers ({s.working_couplers / ic:.1%})",
        f"  read on       : {s.read_on}",
        "  change log    :",
        *(f"    {d}  {v}: {c}" for d, v, c in s.changes),
        f"  known removed : {', '.join(map(str, s.known_removed_qubits())) or 'none listed'} "
        f"(of {iq - s.working_qubits} missing; the rest are not listed)",
        f"  source        : {s.source}",
    ]
    return "\n".join(lines)

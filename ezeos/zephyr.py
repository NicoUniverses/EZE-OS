"""Zephyr graphs of D-Wave Advantage2 annealers and a minor-embedding checker.

An annealer has no gate coupling map: a QUBO is placed on the qubit graph by a
minor embedding, where each logical variable becomes a *chain* of physical
qubits. This module builds the ideal Zephyr lattice Z(m, t) and checks that an
embedding is valid on it (step 1 of minor-embedding in the ROADMAP).

Topology as defined in dwave-graphs 1.3.0, ``dwave/graphs/topologies/zephyr/graphs.py``
(``zephyr_graph`` at line 30; Boothby, Raymond, King, "Zephyr Topology of D-Wave
Quantum Processors", 2021). A node has the Zephyr index (u, w, k, j, z):

* u: orientation (0 vertical, 1 horizontal); w: 0 <= w < 2m+1; k: 0 <= k < t;
  j: 0 <= j < 2; z: 0 <= z < m
* linear index ``q = (((u*(2m+1) + w)*t + k)*2 + j)*m + z``
* 4tm(2m+1) nodes; 2t((8t+8)m^2 - 2m - 3) edges for m > 1, 2t(8t+3) for m = 1;
  maximum degree 4t+4 ("degree (20)" for t = 4 in D-Wave's topology docs)

Edges: external (u,w,k,j,z)~(u,w,k,j,z+1); odd (u,w,k,0,z)~(u,w,k,1,z-a) for a in
{0,1}; internal between a vertical and a horizontal qubit whose tiles cross.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import product
from typing import Dict, Iterable, Iterator, List, Mapping, Sequence, Tuple

Edge = Tuple[int, int]
ZephyrIndex = Tuple[int, int, int, int, int]

TOPOLOGY_DOCS = "https://docs.dwavesys.com/docs/latest/c_gs_4.html"
SOLVER_DOCS = ("https://docs.dwavequantum.com/en/latest/_sources/quantum_research/"
               "solver_properties_specific.rst.txt")


def _check(m: int, t: int) -> None:
    if m < 1 or t < 1:
        raise ValueError(f"Zephyr needs m >= 1 and t >= 1, got m={m}, t={t}")


def linear_index(u: int, w: int, k: int, j: int, z: int, m: int, t: int = 4) -> int:
    """Linear qubit label of a Zephyr index, as D-Wave numbers its qubits."""
    if not (u in (0, 1) and 0 <= w < 2 * m + 1 and 0 <= k < t and j in (0, 1) and 0 <= z < m):
        raise ValueError(f"({u}, {w}, {k}, {j}, {z}) is not a node of Z({m}, {t})")
    return (((u * (2 * m + 1) + w) * t + k) * 2 + j) * m + z


def zephyr_index(q: int, m: int, t: int = 4) -> ZephyrIndex:
    """Inverse of :func:`linear_index`."""
    if not 0 <= q < node_count(m, t):
        raise ValueError(f"qubit {q} is outside Z({m}, {t})")
    q, z = divmod(q, m)
    q, j = divmod(q, 2)
    q, k = divmod(q, t)
    u, w = divmod(q, 2 * m + 1)
    return u, w, k, j, z


def node_count(m: int, t: int = 4) -> int:
    _check(m, t)
    return 4 * t * m * (2 * m + 1)


def edge_count(m: int, t: int = 4) -> int:
    _check(m, t)
    if m == 1:
        return 2 * t * (8 * t + 3)
    return 2 * t * ((8 * t + 8) * m * m - 2 * m - 3)


def _raw_edges(m: int, t: int) -> Iterator[Tuple[ZephyrIndex, ZephyrIndex]]:
    M = 2 * m + 1
    for u, w, k, j, z in product((0, 1), range(M), range(t), (0, 1), range(m - 1)):
        yield (u, w, k, j, z), (u, w, k, j, z + 1)                      # external
    for u, w, k, a in product((0, 1), range(M), range(t), (0, 1)):
        for z in range(a, m):
            yield (u, w, k, 0, z), (u, w, k, 1, z - a)                  # odd
    for w, z, h, k, i, j, a, b in product(range(m), range(m), range(t), range(t),
                                          (0, 1), (0, 1), (0, 1), (0, 1)):
        # a vertical qubit in column 2w+1 +/- a meets a horizontal one in row 2z+1 +/- b
        yield (0, 2 * w + 1 + a * (2 * i - 1), k, j, z), (1, 2 * z + 1 + b * (2 * j - 1), h, i, w)


def zephyr_edges(m: int, t: int = 4) -> List[Edge]:
    """Sorted couplers (q1 < q2) of the ideal Zephyr lattice Z(m, t)."""
    _check(m, t)
    out = set()
    for p, r in _raw_edges(m, t):
        a, b = linear_index(*p, m, t), linear_index(*r, m, t)
        out.add((min(a, b), max(a, b)))
    return sorted(out)


def degrees(edges: Iterable[Edge]) -> Dict[int, int]:
    deg: Dict[int, int] = {}
    for a, b in edges:
        deg[a] = deg.get(a, 0) + 1
        deg[b] = deg.get(b, 0) + 1
    return deg


@dataclass(frozen=True)
class ZephyrSolver:
    """A D-Wave Advantage2 solver: ideal lattice and published working-graph size."""

    name: str
    m: int
    t: int
    working_qubits: int
    working_couplers: int
    read_on: str             # date the source was read
    last_change: str = ""    # newest working-graph change listed in the source, when read
    source: str = SOLVER_DOCS

    def ideal_qubits(self) -> int:
        return node_count(self.m, self.t)

    def ideal_couplers(self) -> int:
        return edge_count(self.m, self.t)

    def qubit_yield(self) -> float:
        return self.working_qubits / self.ideal_qubits()

    def coupler_yield(self) -> float:
        return self.working_couplers / self.ideal_couplers()


# D-Wave solver properties page (read 2026-12-21): Advantage2_system1 Zephyr "Z12", 4547 qubits and
# 40938 couplers after the 2026-12-11 change; Advantage2_system2 Z12, 4500 / 40228; Advantage2_system4
# Z6, 1198 / 10463. t = 4 follows from the topology docs ("Z_3 is a graph with 336 nodes" = 4*t*3*7).
# Which qubits are missing is not stored: the page lists only the changes, not the full working graph.
SOLVERS: Dict[str, ZephyrSolver] = {s.name: s for s in (
    ZephyrSolver("Advantage2_system1", 12, 4, 4547, 40938, "2026-12-21", "2026-12-11"),
    ZephyrSolver("Advantage2_system2", 12, 4, 4500, 40228, "2026-12-21"),
    ZephyrSolver("Advantage2_system4", 6, 4, 1198, 10463, "2026-12-21"),
)}


def verify_embedding(embedding: Mapping[int, Sequence[int]], source_edges: Iterable[Edge],
                     target_edges: Iterable[Edge]) -> List[str]:
    """Problems with a minor embedding; an empty list means it is valid.

    ``embedding`` maps each logical variable to its chain of physical qubits. Valid when
    every chain is non-empty, chains are disjoint, each chain is connected in the target
    graph, and every source edge has at least one coupler between the two chains.
    """
    adj: Dict[int, set] = {}
    for a, b in target_edges:
        adj.setdefault(a, set()).add(b)
        adj.setdefault(b, set()).add(a)
    problems: List[str] = []
    owner: Dict[int, int] = {}
    for var, chain in embedding.items():
        if not chain:
            problems.append(f"variable {var}: empty chain")
            continue
        for q in chain:
            if q not in adj:
                problems.append(f"variable {var}: qubit {q} is not in the target graph")
            if q in owner and owner[q] != var:
                problems.append(f"qubit {q} is shared by variables {owner[q]} and {var}")
            owner.setdefault(q, var)
        cells, seen, stack = set(chain), {chain[0]}, [chain[0]]
        while stack:
            for nb in adj.get(stack.pop(), ()):
                if nb in cells and nb not in seen:
                    seen.add(nb)
                    stack.append(nb)
        if seen != cells:
            problems.append(f"variable {var}: chain {sorted(cells)} is not connected")
    for a, b in source_edges:
        if a not in embedding or b not in embedding:
            problems.append(f"edge ({a}, {b}): variable without a chain")
            continue
        if not any(nb in adj.get(q, ()) for q in embedding[a] for nb in embedding[b]):
            problems.append(f"edge ({a}, {b}): no coupler between the two chains")
    return problems


def report(name: str = "Advantage2_system1") -> str:
    if name not in SOLVERS:
        raise KeyError(f"unknown solver '{name}'; known: {', '.join(SOLVERS)}")
    s = SOLVERS[name]
    lines = [
        f"{s.name}: Zephyr Z({s.m}, {s.t}), max degree {4 * s.t + 4}",
        f"  ideal lattice : {s.ideal_qubits()} qubits, {s.ideal_couplers()} couplers",
        f"  working graph : {s.working_qubits} qubits ({s.qubit_yield():.1%}), "
        f"{s.working_couplers} couplers ({s.coupler_yield():.1%})",
        f"  read on       : {s.read_on}" + (f" (last listed change {s.last_change})" if s.last_change else ""),
        f"  source        : {s.source}",
        "  missing qubits: not stored (the source lists changes, not the full working graph)",
    ]
    return "\n".join(lines)

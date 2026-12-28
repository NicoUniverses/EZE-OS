"""Catalog of quantum processors that can be bought today (late 2026).

Each entry records the manufacturer, model, qubit count, technology, the
native gate set EZE OS compiles to, a coupling map generator and a public
source. Native gate sets and fidelities are *planning assumptions* taken from
public vendor material; always confirm them against the vendor's current
documentation and calibration data before running on real hardware.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

Edge = Tuple[int, int]

# Assumed fidelities for planning when a vendor publishes no figure. They are EZE OS
# assumptions, not vendor data, and are never stored in a catalog entry.
PLANNING_FIDELITY: Dict[str, float] = {
    "fidelity_1q": 0.999,
    "fidelity_2q": 0.99,
    "fidelity_readout": 0.98,
}

# Optional per-device figures that EZE OS stores only with a public source; None means "not
# published". The order is the column order of gaps_table().
PUBLISHED_FIELDS: Tuple[str, ...] = (
    "fidelity_1q", "fidelity_2q", "fidelity_readout",
    "gate_time_1q_ns", "gate_time_2q_ns", "t1_us", "t2_us", "readout_ns",
)
_GAP_HEADERS = ("1Q", "2Q", "RO", "T_1Q", "T_2Q", "T1", "T2", "T_RO")


# --------------------------------------------------------------------------
# topology helpers
# --------------------------------------------------------------------------

def line(n: int) -> List[Edge]:
    return [(i, i + 1) for i in range(n - 1)]


def ring(n: int) -> List[Edge]:
    return line(n) + ([(n - 1, 0)] if n > 2 else [])


def grid(rows: int, cols: int) -> List[Edge]:
    edges = []
    for r in range(rows):
        for c in range(cols):
            q = r * cols + c
            if c + 1 < cols:
                edges.append((q, q + 1))
            if r + 1 < rows:
                edges.append((q, q + cols))
    return edges


def grid_couplers(rows: int, cols: int) -> int:
    """Number of nearest-neighbour couplers of a full ``rows x cols`` square lattice."""
    if rows < 1 or cols < 1:
        raise ValueError("rows and cols must be positive")
    return 2 * rows * cols - rows - cols


def grid_shapes(qubits: int, couplers: int) -> List[Tuple[int, int]]:
    """All ``(rows, cols)`` with ``rows <= cols`` whose full square lattice has exactly
    ``qubits`` qubits and ``couplers`` couplers.

    Vendors often publish only the two counts. When exactly one shape matches, the
    published numbers pin the lattice down; otherwise the shape is an assumption.
    """
    if qubits < 1 or couplers < 0:
        raise ValueError("qubits must be positive and couplers non-negative")
    shapes = []
    for rows in range(1, int(qubits ** 0.5) + 1):
        if qubits % rows == 0 and grid_couplers(rows, qubits // rows) == couplers:
            shapes.append((rows, qubits // rows))
    return shapes


def grid_without(rows: int, cols: int, missing) -> List[Edge]:
    """``grid(rows, cols)`` minus the couplers in ``missing`` (pairs in either order).

    For lattices published as a full grid with a few couplers switched off. Every missing pair
    must be a coupler of the full grid, otherwise the description is wrong and ``ValueError`` is raised.
    """
    full = grid(rows, cols)
    drop = set()
    for a, b in missing:
        edge = (min(a, b), max(a, b))
        if edge not in full:
            raise ValueError(f"({a}, {b}) is not a coupler of a {rows}x{cols} grid")
        drop.add(edge)
    return [e for e in full if e not in drop]


def star(n: int) -> List[Edge]:
    """Qubit 0 in the centre (IQM Spark-like)."""
    return [(0, i) for i in range(1, n)]


def all_to_all(n: int) -> List[Edge]:
    return [(i, j) for i in range(n) for j in range(i + 1, n)]


def heavy_hex_like(n: int) -> List[Edge]:
    """Approximation of IBM heavy-hex connectivity: a line with periodic bridges.

    Kept for arbitrary sizes; the Heron r2 entry uses :func:`heron_r2` instead.
    """
    edges = line(n)
    for i in range(0, n - 12, 4):
        edges.append((i, i + 12))
    return edges


def heavy_hex_rows(rows: int, row_len: int, bridge_every: int = 4) -> List[Edge]:
    """Heavy-hex lattice in IBM's Heron r2 numbering.

    ``rows`` lines of ``row_len`` qubits; between two consecutive lines sits a block of
    bridge qubits, each coupled to the same column in the line above and below. Bridges
    sit every ``bridge_every`` columns, ending at the last column after even lines and
    starting at column 1 after odd lines, so the hexagons interlock. Qubits are numbered
    line, bridges, line, bridges, ... which is how IBM numbers ``ibm_fez``.
    """
    if rows < 1 or row_len < 1 or bridge_every < 1:
        raise ValueError("rows, row_len and bridge_every must be positive")
    even_cols = list(range(row_len - 1, -1, -bridge_every))[::-1]
    odd_cols = list(range(1, row_len, bridge_every))
    if rows > 1 and (len(even_cols) != len(odd_cols) or not odd_cols):
        raise ValueError("row_len and bridge_every give a different bridge count per block")
    nb = len(even_cols) if rows > 1 else 0
    block = row_len + nb
    edges: List[Edge] = []
    for r in range(rows):
        start = r * block
        edges.extend((start + c, start + c + 1) for c in range(row_len - 1))
        if r + 1 == rows:
            break
        cols = even_cols if r % 2 == 0 else odd_cols
        for k, c in enumerate(cols):
            b = start + row_len + k
            edges.append((start + c, b))
            edges.append((b, start + block + c))
    return edges


def heron_r2() -> List[Edge]:
    """Coupling map of an IBM Heron r2 QPU: 156 qubits, 176 couplers.

    Eight lines of 16 qubits joined by seven blocks of 4 bridge qubits. It reproduces,
    edge for edge, ``conf_fez.json`` of qiskit-ibm-runtime 0.52.1 (ibm_marrakesh and
    ibm_kingston ship the same map there).
    """
    return heavy_hex_rows(8, 16)


# Couplers of IQM's 20-qubit Garnet QPU as (QBa, QBb) pairs, 1-based like IQM names them, in the order
# of the two-qubit error table of ``IQMFakeGarnet`` (iqm-client 37.1.1 on PyPI,
# iqm/qiskit_iqm/fake_backends/fake_garnet.py, read 2026-12-11; research by Grok, grok-research PR #83,
# pair list confirmed by the EZE OS verifier on 2026-12-10).
_GARNET_PAIRS_QB = (
    (1, 2), (1, 4), (2, 5), (3, 4), (8, 3), (4, 5), (9, 4), (5, 6), (10, 5), (6, 7),
    (11, 6), (12, 7), (8, 9), (8, 13), (9, 10), (9, 14), (10, 11), (10, 15), (11, 12), (16, 11),
    (17, 12), (13, 14), (14, 15), (18, 14), (16, 15), (19, 15), (16, 17), (16, 20), (18, 19), (19, 20),
)


def iqm_pairs(pairs_qb) -> List[Edge]:
    """Turn IQM's 1-based ``(QBa, QBb)`` coupler pairs into 0-based ``(low, high)`` edges.

    Qubit ``k`` is IQM's ``QB{k+1}``; the order of the pairs is kept. Duplicated pairs, self-loops
    and qubit numbers below 1 are rejected, since a coupling map copied by hand must be exact.
    """
    edges: List[Edge] = []
    for a, b in pairs_qb:
        if a < 1 or b < 1 or a == b:
            raise ValueError(f"bad IQM pair (QB{a}, QB{b})")
        edge = (min(a, b) - 1, max(a, b) - 1)
        if edge in edges:
            raise ValueError(f"duplicated IQM pair (QB{a}, QB{b})")
        edges.append(edge)
    return edges


def iqm_garnet() -> List[Edge]:
    """Coupling map of IQM Garnet: 20 qubits, 30 tunable couplers, square lattice cut to a diamond.

    Qubit ``k`` is IQM's ``QB{k+1}``. The edges are those of ``IQMFakeGarnet`` in iqm-client,
    normalised to ``(low, high)``, in the order IQM lists them.
    """
    return iqm_pairs(_GARNET_PAIRS_QB)


# Couplers of IQM's 54-qubit Aphrodite architecture as (QBa, QBb) pairs, 1-based, in the order of the
# ``connectivity`` list of ``IQMFakeAphrodite`` (iqm-client 37.1.1 on PyPI,
# iqm/qiskit_iqm/fake_backends/fake_aphrodite.py, dut_label "M213_W0_H03_Z99", read 2026-12-12; research by
# Grok, grok-research PR #93, pair list checked by Claude against the same file). The fake backend's noise
# model uses PRX 40 ns and CZ 120 ns; those are model inputs, not IQM specifications, and are not stored.
_APHRODITE_PAIRS_QB = (
    (1, 2), (1, 5), (2, 6), (3, 4), (3, 9), (4, 5), (4, 10), (5, 6), (5, 11), (6, 7),
    (6, 12), (7, 13), (8, 9), (8, 16), (9, 10), (9, 17), (10, 11), (10, 18), (11, 12), (11, 19),
    (12, 13), (12, 20), (13, 14), (13, 21), (14, 22), (15, 16), (15, 23), (16, 17), (16, 24), (17, 18),
    (17, 25), (18, 19), (18, 26), (19, 20), (19, 27), (20, 21), (20, 28), (21, 22), (21, 29), (22, 30),
    (23, 24), (24, 25), (24, 32), (25, 26), (25, 33), (26, 27), (26, 34), (27, 28), (27, 35), (28, 29),
    (28, 36), (29, 30), (29, 37), (30, 31), (30, 38), (31, 39), (32, 33), (32, 40), (33, 34), (33, 41),
    (34, 35), (34, 42), (35, 36), (35, 43), (36, 37), (36, 44), (37, 38), (37, 45), (38, 39), (38, 46),
    (40, 41), (41, 42), (41, 47), (42, 43), (42, 48), (43, 44), (43, 49), (44, 45), (44, 50), (45, 46),
    (45, 51), (47, 48), (48, 49), (48, 52), (49, 50), (49, 53), (50, 51), (50, 54), (52, 53), (53, 54),
)


def iqm_aphrodite() -> List[Edge]:
    """Coupling map of IQM's 54-qubit Aphrodite architecture: 90 tunable couplers.

    A square lattice cut to a diamond, every qubit with 2 to 4 neighbours (a full 6x9 grid would have
    93 couplers). Qubit ``k`` is IQM's ``QB{k+1}``; edges as in ``IQMFakeAphrodite``, in IQM's order.
    """
    return iqm_pairs(_APHRODITE_PAIRS_QB)


# Rigetti Cepheus-1-108Q as Amazon Braket publishes it: ``connectivityGraph`` of the device
# (https://docs.aws.amazon.com/braket/latest/developerguide/braket-submit-to-qpu.html), 193 pairs read by
# Grok on 2026-12-13 (grok-research PR #96), checked by Claude and by the EZE OS verifier the same day
# (0 differences). Rows of 9 qubits (0-8, 9-17, ...), 12 rows: the full 12x9 lattice has 195 couplers and
# Braket lists all of them except the two of qubit 8, which has no coupler in that snapshot. The April
# 2026 spec sheet says 216 couplers; the difference has no published explanation.
_CEPHEUS_BRAKET_MISSING = ((7, 8), (8, 17))


def cepheus_braket() -> List[Edge]:
    """Coupling map of Rigetti Cepheus-1-108Q from Braket's ``connectivityGraph`` (193 couplers).

    Qubit ``k`` is Braket's qubit ``k``. Qubit 8 has no coupler in the published graph, so it can only
    hold single-qubit work; the transpiler keeps two-qubit gates on the connected 107 qubits.
    """
    return grid_without(12, 9, _CEPHEUS_BRAKET_MISSING)


# IBM Nighthawk r1 (ibm_miami) as IBM ships it in qiskit-ibm-runtime 0.52.1 (PyPI wheel,
# qiskit_ibm_runtime/fake_provider/backends/miami/conf_miami.json, read 2026-12-16): 436 directed edges,
# that is 218 couplers, exactly ``grid(12, 10)`` (rows of 10 qubits). basis_gates there:
# ["cz", "id", "rz", "sx", "x"].
def nighthawk_r1() -> List[Edge]:
    """Coupling map of IBM Nighthawk r1 (``ibm_miami``): 120 qubits in 12 rows of 10, 218 couplers."""
    return grid(12, 10)


# IBM Nighthawk r2 (ibm_phoenix) as IBM ships it in qiskit-ibm-runtime 0.53.0 (PyPI wheel uploaded
# 2026-12-18, qiskit_ibm_runtime/fake_provider/backends/phoenix/conf_phoenix.json, 17,118 bytes, git blob
# c4db20f091c5e9df0cfb51759ccda0f052ba38d8, read 2026-12-24): processor_type Nighthawk revision 2,
# online_date 2026-07-28, 436 directed edges = 218 couplers, the same pairs as ibm_miami, so again
# exactly ``grid(12, 10)``. basis_gates there: ["cz", "id", "rz", "sx", "x", "xslow"].
def nighthawk_r2() -> List[Edge]:
    """Coupling map of IBM Nighthawk r2 (``ibm_phoenix``): the r1 lattice, 12 rows of 10, 218 couplers."""
    return nighthawk_r1()


# --------------------------------------------------------------------------
# device model
# --------------------------------------------------------------------------

# Kinds of public price figure. Only "list" is a price a buyer can expect to pay today; the
# others are history or deals and are never shown as the current price.
PRICE_KINDS: Dict[str, str] = {
    "list": "current list price published by the vendor",
    "launch": "vendor price announced at launch (may no longer apply)",
    "order": "reported purchase orders, possibly several units and services",
    "contract": "public procurement contract (total acquisition cost)",
}


@dataclass(frozen=True)
class PricePoint:
    """One dated public price figure, always with the source it was read from."""
    amount: float
    currency: str             # ISO 4217 code, e.g. "USD", "EUR"
    date: str                 # date of the announcement, ISO "YYYY-MM-DD"
    kind: str                 # one of PRICE_KINDS
    covers: str               # what the money buys, in the source's terms
    source: str
    units: int = 1
    starting_at: bool = False  # the source says "starting at" / "from"

    def __post_init__(self):
        if self.kind not in PRICE_KINDS:
            raise ValueError(f"unknown price kind '{self.kind}'")
        if self.amount <= 0 or self.units < 1:
            raise ValueError("a price point needs a positive amount and at least one unit")
        if len(self.currency) != 3 or not self.currency.isupper():
            raise ValueError(f"currency must be an ISO 4217 code, got '{self.currency}'")
        y, m, d = (int(x) for x in self.date.split("-"))
        if not (1 <= m <= 12 and 1 <= d <= 31 and y >= 1990):
            raise ValueError(f"bad date '{self.date}'")

    def per_unit(self) -> float:
        """Amount divided by ``units``; for orders this is an average, not a list price."""
        return self.amount / self.units

    def label(self) -> str:
        prefix = "from " if self.starting_at else ""
        amount = f"{self.currency} {self.amount:,.0f}"
        units = f" for {self.units} units" if self.units > 1 else ""
        return f"{prefix}{amount}{units} ({self.kind}, {self.date})"


# Published system-level benchmarks. Each metric is stored only as the vendor states it; nothing is
# derived or estimated. "measured" figures come from a run on a real device, "typical" ones from a
# spec sheet that a delivered system is expected to reach.
BENCHMARK_METRICS: Dict[str, str] = {
    "quantum_volume": "quantum volume, 2**n for the widest n x n square circuits passed",
    "clops": "circuit layer operations per second",
    "clops_v": "CLOPS_v as named by the vendor (variant of CLOPS)",
    "q_score": "Q-score, size of the largest max-cut problem solved above threshold",
    "ghz_qubits": "qubits in a GHZ state prepared with fidelity above 0.5",
    "fidelity_2q_max": "best two-qubit gate fidelity on the device",
    # IBM's names, quantum.cloud.ibm.com/docs/en/guides/qpu-information (read 2026-12-24)
    "clops_h": "CLOPS_h as IBM names it: layers per second of a hardware-aware 100x100 circuit",
    "mcps": "maximum circuits per second (IBM), including measurement, reset and reinitialization",
    "eplg": "error per layered gate (IBM '2Q error (layered)') in a chain of 100 qubits",
}
BENCHMARK_BASES = ("measured", "typical")

# Where a device's coupling map comes from. Until 0.4.8 this was only written in docs/HARDWARE.md;
# since 0.4.9 it is a Device field, so code can tell a vendor's map from an EZE OS guess (proposal by
# Grok, team meeting of 2026-12-17, after the inventory of maps in grok-research PR #119).
TOPOLOGY_SOURCES: Dict[str, str] = {
    "published": "the vendor (or its cloud or SDK) publishes the map or states the connectivity",
    "inferred": "deduced from published facts, but the vendor does not confirm this exact map",
    "assumed": "an EZE OS choice; the vendor publishes no map or only the lattice type",
    "defined": "defined by EZE OS itself (local simulator)",
    "none": "no gate coupling map (annealer or analog machine)",
}


@dataclass(frozen=True)
class Benchmark:
    """One published system benchmark, with the date of the page it was read from."""
    metric: str               # one of BENCHMARK_METRICS
    value: float
    basis: str                # "measured" or "typical"
    as_of: str                # date of the source page, ISO "YYYY-MM-DD"
    source: str
    at_least: bool = False    # the source says ">=" (typical spec values)

    def __post_init__(self):
        if self.metric not in BENCHMARK_METRICS:
            raise ValueError(f"unknown benchmark metric '{self.metric}'")
        if self.basis not in BENCHMARK_BASES:
            raise ValueError(f"benchmark basis must be one of {BENCHMARK_BASES}, got '{self.basis}'")
        if self.value <= 0:
            raise ValueError("a benchmark value must be positive")
        if self.metric == "fidelity_2q_max" and self.value > 1:
            raise ValueError("a fidelity is at most 1")
        if self.metric == "eplg" and self.value >= 1:
            raise ValueError("an error per layered gate is below 1")
        if self.metric == "quantum_volume" and self.qv_width() is None:
            raise ValueError(f"quantum volume must be a power of two, got {self.value}")
        y, m, d = (int(x) for x in self.as_of.split("-"))
        if not (1 <= m <= 12 and 1 <= d <= 31 and y >= 1990):
            raise ValueError(f"bad date '{self.as_of}'")

    def qv_width(self) -> Optional[int]:
        """``n`` for a quantum volume of ``2**n``; None for other metrics or a non-power of two."""
        if self.metric != "quantum_volume":
            return None
        v = int(self.value)
        if v != self.value or v < 2 or v & (v - 1):
            return None
        return v.bit_length() - 1

    def label(self) -> str:
        if self.metric == "fidelity_2q_max":
            shown = f"{self.value * 100:g} %"
        else:
            shown = f"{self.value:g}"
        return f"{'>= ' if self.at_least else ''}{shown} ({self.basis}, {self.as_of})"


@dataclass(frozen=True)
class Device:
    key: str
    vendor: str
    model: str
    qubits: int
    technology: str
    form: str                 # "system" (full machine), "qpu" (chip only), "cloud" (service) or "annealer"
    native_gates: Tuple[str, ...]
    topology: Callable[[], List[Edge]]
    purchase: str             # how to buy / public price
    source: str               # public reference URL
    sdk: str                  # recommended software path
    # published median/typical fidelities; None when the vendor publishes no figure. Noise models
    # and the scheduler fall back to PLANNING_FIDELITY through planning_fidelities().
    fidelity_1q: Optional[float] = None
    fidelity_2q: Optional[float] = None
    fidelity_readout: Optional[float] = None
    gate_model: bool = True
    notes: str = ""
    # published typical gate durations in nanoseconds; None when the vendor does not publish them
    gate_time_1q_ns: Optional[float] = None
    gate_time_2q_ns: Optional[float] = None
    # vendor-calibrated extra instructions with their own duration, ((name, ns), ...): the
    # scheduler accepts them, the transpiler never emits them (IBM's xslow on Nighthawk r2)
    gate_times_ns: Tuple[Tuple[str, float], ...] = ()
    # published coherence and readout figures; None when the vendor does not publish them.
    # t2_kind says how T2 was measured ("echo", "ramsey") or None when the source does not say.
    t1_us: Optional[float] = None
    t2_us: Optional[float] = None
    t2_kind: Optional[str] = None
    readout_ns: Optional[float] = None
    # published readout asymmetry: P(measure 0 | prepared 1) and P(measure 1 | prepared 0), IBM's
    # prob_meas0_prep1 / prob_meas1_prep0 (medians); None when not published. Both or neither.
    readout_p0_given_1: Optional[float] = None
    readout_p1_given_0: Optional[float] = None
    # published maximum number of gate operations per circuit; None when not published
    max_gates: Optional[int] = None
    # dated public price figures, oldest first; empty when nothing is published
    prices: Tuple[PricePoint, ...] = ()
    # how the machine is programmed when it is not a gate-model device: "annealing" or "analog"
    non_gate_model: Optional[str] = None
    # published system benchmarks (quantum volume, CLOPS, Q-score, ...); empty when none
    benchmarks: Tuple[Benchmark, ...] = ()
    aliases: Tuple[str, ...] = field(default_factory=tuple)
    # one of TOPOLOGY_SOURCES ("" only for ad-hoc devices outside the catalog) and where it was read
    topology_source: str = ""
    topology_ref: str = ""

    def __post_init__(self):
        if self.topology_source and self.topology_source not in TOPOLOGY_SOURCES:
            raise ValueError(f"topology_source must be one of {tuple(TOPOLOGY_SOURCES)}, "
                             f"got '{self.topology_source}'")
        asym = (self.readout_p0_given_1, self.readout_p1_given_0)
        if (asym[0] is None) != (asym[1] is None):
            raise ValueError("readout_p0_given_1 and readout_p1_given_0 go together")
        if asym[0] is not None and not (min(asym) >= 0 and sum(asym) < 1):
            raise ValueError("readout flip probabilities must be >= 0 with P(0|1) + P(1|0) < 1")

    def readout_flips(self) -> Optional[Tuple[float, float]]:
        """``(P(0|1), P(1|0))``: the published asymmetry when there is one, otherwise the
        symmetric ``1 - fidelity_readout`` for both, as Qiskit Aer does when only
        ``readout_error`` is reported; None when the vendor publishes neither."""
        if self.readout_p0_given_1 is not None:
            return self.readout_p0_given_1, self.readout_p1_given_0
        if self.fidelity_readout is not None:
            e = 1.0 - self.fidelity_readout
            return e, e
        return None

    def map_confirmed(self) -> bool:
        """True when the coupling map is the vendor's own (or EZE OS's, for the simulator)."""
        return self.topology_source in ("published", "defined")

    def programming_model(self) -> str:
        """``"gate"``, ``"annealing"`` or ``"analog"``."""
        if self.gate_model:
            return "gate"
        return self.non_gate_model or "annealing"

    def list_price(self) -> Optional[PricePoint]:
        """The newest current list price, or None when the vendor quotes on request."""
        current = [p for p in self.prices if p.kind == "list"]
        return max(current, key=lambda p: p.date) if current else None

    def price_history(self) -> List[PricePoint]:
        """All price figures sorted by date, oldest first."""
        return sorted(self.prices, key=lambda p: p.date)

    def benchmark(self, metric: str) -> Optional[Benchmark]:
        """The published figure for ``metric``, or None when the vendor gives none."""
        if metric not in BENCHMARK_METRICS:
            raise KeyError(f"unknown benchmark metric '{metric}'")
        for b in self.benchmarks:
            if b.metric == metric:
                return b
        return None

    def benchmark_problems(self) -> List[str]:
        """Checks that a published benchmark fits the rest of the entry; empty when all agree.

        Quantum volume 2**n needs n <= qubits, Q-score and GHZ size cannot exceed the qubit count,
        the best 2q fidelity cannot be below the median one, and each metric appears once."""
        problems = []
        metrics = [b.metric for b in self.benchmarks]
        for m in sorted({m for m in metrics if metrics.count(m) > 1}):
            problems.append(f"{m} listed twice")
        qv = self.benchmark("quantum_volume")
        if qv is not None and qv.qv_width() > self.qubits:
            problems.append(f"quantum volume {qv.value:g} needs {qv.qv_width()} qubits, device has {self.qubits}")
        for m in ("q_score", "ghz_qubits"):
            b = self.benchmark(m)
            if b is not None and b.value > self.qubits:
                problems.append(f"{m} {b.value:g} exceeds {self.qubits} qubits")
        best = self.benchmark("fidelity_2q_max")
        if best is not None and self.fidelity_2q is not None and best.value < self.fidelity_2q:
            problems.append("fidelity_2q_max is below the median fidelity_2q")
        return problems

    def coupling_map(self) -> List[Edge]:
        return self.topology()

    def natives_published(self) -> bool:
        """True when the native gate set comes from a public source. Gate-model entries whose
        vendor has not published it (``native_gates == ()``) cannot be transpiled for or run."""
        return bool(self.native_gates)

    def unpublished_fidelities(self) -> List[str]:
        """Names of the fidelity fields the vendor does not publish (left as ``None``)."""
        return [name for name in PLANNING_FIDELITY if getattr(self, name) is None]

    def planning_fidelities(self) -> Tuple[float, float, float]:
        """``(1q, 2q, readout)`` for noise models and scheduling: the published figure when
        there is one, otherwise the EZE OS planning value from :data:`PLANNING_FIDELITY`."""
        values = []
        for name, default in PLANNING_FIDELITY.items():
            value = getattr(self, name)
            values.append(default if value is None else value)
        return values[0], values[1], values[2]

    def missing_data(self) -> List[str]:
        """Names of the :data:`PUBLISHED_FIELDS` this entry leaves as ``None`` (not published)."""
        return [name for name in PUBLISHED_FIELDS if getattr(self, name) is None]

    def data_coverage(self) -> float:
        """Fraction of :data:`PUBLISHED_FIELDS` backed by a published figure (0.0 to 1.0)."""
        return 1.0 - len(self.missing_data()) / len(PUBLISHED_FIELDS)

    def has_coherence(self) -> bool:
        """True when the vendor publishes both T1 and T2 for this device."""
        return self.t1_us is not None and self.t2_us is not None

    def coherence_consistent(self) -> bool:
        """Physical bound T2 <= 2*T1 (vacuously true when either value is unpublished)."""
        if not self.has_coherence():
            return True
        return 0 < self.t2_us <= 2 * self.t1_us

    def neighbors(self) -> Dict[int, List[int]]:
        nb: Dict[int, List[int]] = {q: [] for q in range(self.qubits)}
        for a, b in self.coupling_map():
            nb[a].append(b)
            nb[b].append(a)
        return nb

    def components(self) -> List[List[int]]:
        """Groups of qubits joined by couplers, largest first (ties by lowest qubit).

        A device with no coupling map (annealers, unpublished maps) gives one group per qubit.
        """
        nb = self.neighbors()
        seen = set()
        groups: List[List[int]] = []
        for start in range(self.qubits):
            if start in seen:
                continue
            seen.add(start)
            group, todo = [], [start]
            while todo:
                q = todo.pop()
                group.append(q)
                for r in nb[q]:
                    if r not in seen:
                        seen.add(r)
                        todo.append(r)
            groups.append(sorted(group))
        return sorted(groups, key=lambda g: (-len(g), g[0]))

    def isolated_qubits(self) -> List[int]:
        """Qubits without any coupler while the rest of the chip has couplers.

        Empty for devices without a coupling map, where no qubit is singled out."""
        nb = self.neighbors()
        if not any(nb.values()):
            return []
        return [q for q in range(self.qubits) if not nb[q]]

    def is_connected(self, a: int, b: int) -> bool:
        return (a, b) in set(self.coupling_map()) or (b, a) in set(self.coupling_map())

    def summary(self) -> str:
        return (f"{self.vendor} {self.model}: {self.qubits} qubits, {self.technology}, "
                f"native {{{', '.join(self.native_gates)}}}")


IBM_NATIVE = ("rz", "sx", "x", "cz")
IQM_NATIVE = ("prx", "cz")
# Cepheus: RX calibrated only at +-pi/2 and +-pi, RZ at any angle, CZ (no iSWAP), I and MEASURE
# https://docs.qbraid.com/v2/sdk/user-guide/providers/rigetti (read 2026-11-30); CZ replaces the
# iSWAP of Ankaa-2/Ankaa-3 per the AWS Quantum Technologies Blog, 2026-06-01 (read 2026-11-30)
RIGETTI_CEPHEUS_NATIVE = ("rx", "rz", "cz")
# Novera uses the same CZ-based set, without iSWAP: its tunable couplers are "designed for
# high-fidelity Controlled-Z (CZ) gates" (Quantum Machines blog, 2026-05-27) and the chip "is optimized
# for CZ two-qubit gate operations" (Zurich Instruments blog, 2026-03-16); both read 2026-12-06.
RIGETTI_NATIVE = RIGETTI_CEPHEUS_NATIVE
IONQ_ARIA_NATIVE = ("gpi", "gpi2", "ms")   # MS: Aria-class systems only
IONQ_FORTE_NATIVE = ("gpi", "gpi2", "zz")  # ZZ: Forte-class systems only
# https://docs.ionq.com/guides/getting-started-with-native-gates (read 2026-11-27)
# U1q (PhasedX), virtual Rz, fixed ZZ() (ZZMax) and RZZ (ZZPhase); Rxxyyzz (TK2) only on request
# https://docs.quantinuum.com/systems/user_guide/hardware_user_guide/system_operation.html (read 2026-11-28)
QUANTINUUM_NATIVE = ("u1q", "rz", "zzmax", "rzz")
# AQT API accepts R(theta, phi), RZ and RXX (theta in (0, pi/2]) plus a final measurement
# https://qiskit-community.github.io/qiskit-aqt-provider/guide.html (read 2026-11-29)
AQT_NATIVE = ("r", "rz", "rxx")
SUPERCONDUCTING_GENERIC = ("rx", "ry", "rz", "cz")
TRAPPED_ION_GENERIC = ("rx", "ry", "rz", "rxx")
NMR_NATIVE = ("rx", "ry", "rz", "cz")

CATALOG: Dict[str, Device] = {}


def _add(d: Device) -> None:
    CATALOG[d.key] = d
    for a in d.aliases:
        CATALOG.setdefault(a, d)


# --- bare chips (QPUs) ----------------------------------------------------
# QuantWare D-line (https://quantware.com/product/processors/d-line, read 2026-12-09): "tunable
# transmon qubits with fixed couplers"; no price on the page ("contact us directly for a precise
# quote"), so the EUR 60,000 / 300,000 figures EZE OS carried until 0.3.12 (third-party reports) are
# gone. Generation D launch, https://quantware.com/news/generation-d-quantum-processors
# (2024-02-29, read 2026-12-09): for Soprano-D and Contralto-D, "reference setup measurement results"
# of "average single qubit gate fidelities of 99.9%" and "a two qubit gate fidelity of 99.7%". The same
# release gives "average coherence times of 60 μs" without saying T1 or T2, so t1_us stays None, and
# its 97.5 % readout needs the Crescendo-S J-TWPA, so fidelity_readout stays None. Tenor-D64 came
# later and has no published figure. The coupling maps below are EZE OS assumptions.
_QUANTWARE_PURCHASE = "Chip only, price on request (QuantWare quotes directly)"
_QUANTWARE_SOURCE = "https://quantware.com/product/processors/d-line"
_add(Device(
    key="quantware_soprano_d5", vendor="QuantWare", model="Soprano-D5", qubits=5,
    topology_source="assumed",
    topology_ref="QuantWare publishes no coupling map (D-line page, read 2026-12-09); star(5) is EZE "
                 "OS's",
    technology="superconducting transmon (fixed couplers)", form="qpu",
    native_gates=SUPERCONDUCTING_GENERIC, topology=lambda: star(5), purchase=_QUANTWARE_PURCHASE,
    source=_QUANTWARE_SOURCE,
    sdk="Bring your own control stack (Qblox, Quantum Machines, Zurich Instruments); EZE OS emits OpenQASM 3",
    fidelity_1q=0.999, fidelity_2q=0.997,
    notes="Fidelities are QuantWare's Generation D reference-setup results (2024-02-29); star map assumed.",
    aliases=("soprano",),
))
_add(Device(
    key="quantware_contralto_d21", vendor="QuantWare", model="Contralto-D21", qubits=21,
    topology_source="assumed",
    topology_ref="QuantWare publishes no coupling map (D-line page, read 2026-12-09); 3x7 grid is EZE "
                 "OS's",
    technology="superconducting transmon (fixed couplers)", form="qpu",
    native_gates=SUPERCONDUCTING_GENERIC, topology=lambda: grid(3, 7), purchase=_QUANTWARE_PURCHASE,
    source=_QUANTWARE_SOURCE, sdk="Bring your own control stack; EZE OS emits OpenQASM 3",
    fidelity_1q=0.999, fidelity_2q=0.997,
    notes="Fidelities are QuantWare's Generation D reference-setup results (2024-02-29); 3x7 grid assumed.",
    aliases=("contralto",),
))
_add(Device(
    key="quantware_tenor_d64", vendor="QuantWare", model="Tenor-D64", qubits=64,
    topology_source="assumed",
    topology_ref="QuantWare publishes no coupling map (D-line page, read 2026-12-09); 8x8 grid is EZE "
                 "OS's",
    technology="superconducting transmon (fixed couplers)", form="qpu",
    native_gates=SUPERCONDUCTING_GENERIC, topology=lambda: grid(8, 8), purchase=_QUANTWARE_PURCHASE,
    source=_QUANTWARE_SOURCE, sdk="Bring your own control stack; EZE OS emits OpenQASM 3",
    notes="No published fidelity; 8x8 grid assumed.", aliases=("tenor",),
))
# Novera prices. Launch release, 2023-12-06 (read 2026-12-13): the QPU is available to order "starting
# at $900,000"; no newer list price is published (the Novera page asks to contact Rigetti). Release of
# 2025-09-30 (read 2026-12-13): "purchase orders totaling approximately $5.7 million for two 9-qubit
# Novera quantum computing systems", delivery in H1 2026, no per-unit price. Verified in grok-research
# PR #90 section 3 and PR #94 section 1.
_NOVERA_PRICES = (
    PricePoint(900_000, "USD", "2023-12-06", "launch", "Novera QPU (9 qubits)",
               "https://investors.rigetti.com/news-releases/news-release-details/"
               "rigetti-launches-novera-qpu-companys-first-commercially", starting_at=True),
    PricePoint(5_700_000, "USD", "2025-09-30", "order", "two 9-qubit Novera quantum computing systems",
               "https://investors.rigetti.com/news-releases/news-release-details/"
               "rigetti-announces-purchase-orders-two-quantum-computing-systems", units=2),
)
_add(Device(
    key="rigetti_novera", vendor="Rigetti Computing", model="Novera QPU", qubits=9,
    topology_source="published",
    topology_ref="Rigetti Novera product doc: '3x3 square array of tunable transmons', a tunable "
                 "coupler 'between each adjacent pair of qubits' "
                 "(https://www.rigetti.com/uploads/novera/Rigetti-Novera-product-doc.pdf, read "
                 "2026-12-18)",
    technology="superconducting transmon (Ankaa-class, tunable couplers)", form="qpu",
    native_gates=RIGETTI_NATIVE, topology=lambda: grid(3, 3),
    purchase="QPU launched at USD 900,000 (2023-12-06); current price on request; full Novera "
             "system with fridge and control also sold",
    source="https://rigetti.com/novera",
    prices=_NOVERA_PRICES,
    sdk="pyQuil / Quil-T, or OpenQASM via Amazon Braket-compatible tooling",
    # Novera page (read 2026-12-03), "Median Time Duration (µs)": T1 Lifetime 32, T2 Lifetime 26
    # (T2 kind not stated); "Median Fidelity (per op.)": single-qubit 99.9 %, two-qubit 99.6 %.
    # Rigetti: "Customer performance may vary ... and is not guaranteed."
    fidelity_1q=0.999, fidelity_2q=0.996, t1_us=32.0, t2_us=26.0,
    notes="CZ-only like Cepheus (no iSWAP), RX only at +-pi/2 and +-pi; check circuits with "
          "rigetti_check(circuit, 'rigetti_novera') before handing the export to the control stack.",
    aliases=("novera",),
))

# --- cloud-only processors ------------------------------------------------
_add(Device(
    key="rigetti_cepheus_1_108q", vendor="Rigetti Computing", model="Cepheus-1-108Q", qubits=108,
    topology_source="published",
    topology_ref="Amazon Braket connectivityGraph, 193 pairs (grok-research PR #96, verified "
                 "2026-12-13)",
    technology="superconducting transmon, twelve 9-qubit chiplets, tunable couplers", form="cloud",
    native_gates=RIGETTI_CEPHEUS_NATIVE,
    # 3x4 array of 3x3 chiplets, up to four nearest neighbours per qubit (AWS blog, 2026-06-01);
    # the map is Braket's connectivityGraph (cepheus_braket(), 193 couplers, qubit 8 without coupler);
    # live calibrations may switch couplers on or off
    topology=cepheus_braket,
    # Rigetti, 2026-04-07 (read 2026-12-15): "Rigetti sells on-premises 9-108 qubit quantum
    # computing systems"; the 108-qubit system runs at "a gate speed of ~60 ns".
    purchase="Cloud access through Amazon Braket (general availability 2026-04-07); Rigetti also "
             "sells on-premises 9-108 qubit systems on request; no public price",
    source="https://www.nasdaq.com/press-release/rigetti-announces-general-availability-108-qubit-system-2026-04-07",
    sdk="Amazon Braket (OpenQASM 3) / pyQuil",
    # Rigetti, 2026-04-07: "99.9% median single-gate fidelity" (read 2026-11-30).
    # Rigetti Q3 2026 results, 2026-11-10: "Cepheus-1-108Q achieved 99.5% median two-qubit gate
    # fidelity", 99.6 % on an 80-qubit sublattice and 99.7 % on a 50-qubit sublattice
    # (read 2026-12-02); the 2026-04-07 launch figure was 99.1 %. Readout not published.
    # T1 25 µs / T2 10 µs (T2 kind not stated): Rigetti Cepheus-1-108Q spec sheet, April 2026
    # (confirmed by the EZE OS verifier, 2026-12-05) and the Open Quantum Rigetti provider page,
    # https://www.openquantum.com/providers/rigetti (read 2026-12-06).
    # Gate times 1q 40 ns / 2q 60 ns: Cepheus-1-108Q spec sheet, April 2026 (grok-research PR #95,
    # confirmed by the EZE OS verifier 2026-12-13); the 60 ns matches Rigetti's "~60 ns" of 2026-04-07.
    fidelity_1q=0.999, fidelity_2q=0.995, t1_us=25.0, t2_us=10.0,
    gate_time_1q_ns=40.0, gate_time_2q_ns=60.0,
    notes="RX only at +-pi/2 and +-pi; check circuits with rigetti_cepheus_check(). "
          "2q median over the full 108 qubits (99.6 % on an 80-qubit and 99.7 % on a "
          "50-qubit sublattice, Rigetti Q3 2026). Coupling map: Braket connectivityGraph "
          "(193 couplers; qubit 8 has none; the April 2026 spec sheet says 216).",
    aliases=("cepheus",),
))
# IBM Quantum Nighthawk (first QPU: ibm_miami): "120 qubits, 218 couplers", square lattice, available
# to Premium and Flex Plan users (IBM blog "What's new Q4 2025"); Nighthawk r2 "available now" on IBM
# Quantum Platform, most qubits with four neighbours (IBM blog, 2026-08-31). Both read 2026-12-02.
# Map and natives from IBM's own data for r1: conf_miami.json in qiskit-ibm-runtime 0.52.1 (see
# nighthawk_r1()); basis cz, id, rz, sx, x, i.e. IBM_NATIVE plus the identity. Until 0.4.6 the natives
# came from arXiv:2609.28657v3 (third party, ibm_phoenix) and the map was grid(10, 12) deduced with
# grid_shapes(): same lattice, other qubit numbering. IBM's blogs give no Nighthawk median ("Heron-class");
# until 0.4.7 the fidelity fields stayed None. Since 0.4.8 they are, as for Heron r2/r3, the medians of
# IBM's own calibration of ibm_miami on 2026-04-17, props_miami.json in qiskit-ibm-runtime 0.52.1 (read
# 2026-12-17 with ezeos.calibration): SX error 1.97e-4, CZ error 2.98e-3, readout error 1.79e-2,
# T1 330.2 µs, T2 241.9 µs, SX 32 ns, CZ 138 ns, readout 2400 ns. That snapshot reports 7 of the 218
# couplers with error 1 (failed); calibration.working_device() removes them for routing.
_add(Device(
    key="ibm_nighthawk", vendor="IBM", model="Quantum Nighthawk", qubits=120,
    topology_source="published",
    topology_ref="qiskit-ibm-runtime 0.52.1, fake_provider/backends/miami/conf_miami.json (read "
                 "2026-12-16)",
    technology="superconducting transmon, square lattice, 218 tunable couplers", form="cloud",
    native_gates=IBM_NATIVE, topology=nighthawk_r1,
    purchase="Cloud access through IBM Quantum Platform (Premium and Flex plans); no public price",
    source="https://www.ibm.com/quantum/blog/nighthawk-r2",
    sdk="Qiskit + qiskit-ibm-runtime",
    fidelity_1q=0.9998, fidelity_2q=0.99702, fidelity_readout=0.98212,
    # medians of prob_meas0_prep1 / prob_meas1_prep0 over the 120 qubits of props_miami.json (read 2026-12-28)
    readout_p0_given_1=0.02001953125, readout_p1_given_0=0.0157470703125,
    t1_us=330.0, t2_us=242.0, gate_time_1q_ns=32.0, gate_time_2q_ns=138.0, readout_ns=2400.0,
    notes="map and natives (cz, rz, sx, x) of ibm_miami from conf_miami.json, qiskit-ibm-runtime "
          "0.52.1; qubit k is IBM's qubit k; figures are medians of one ibm_miami calibration "
          "(props_miami.json, 2026-04-17), live values come from backend.properties()",
    aliases=("nighthawk", "ibm_miami"),
))
# IBM Nighthawk r2, first system ibm_phoenix (processor_type Nighthawk revision 2, online 2026-07-28), from
# IBM's own data in qiskit-ibm-runtime 0.53.0 (see nighthawk_r2()). Same map as r1. Its basis adds
# "xslow", a 1000 ns gate whose definition in conf_phoenix.json is empty ("gate xslow q0 {}"). IBM's docs
# call it a "Bit-flip (X) gate with an extended duration" (XSlowGate, qiskit-ibm-runtime 0.50.0+; Grok's
# report, grok-research PR #151, checked by Claude): gates.xslow is X, gate_times_ns gives its 1000 ns
# (all 120 qubits in props_phoenix.json, median error 2.37e-4), and the transpiler never emits it. Medians of IBM's calibration
# props_phoenix.json (last_update_date 2026-11-22, 785,064 bytes, blob e82ac4c6..., read 2026-12-24 with
# ezeos.calibration): SX error 2.37e-4, CZ error 1.76e-3, readout error 4.64e-3, T1 179.9 µs, T2 148.9 µs,
# SX 40 ns, CZ 68 ns, readout 1340 ns. Qubit 17 has no T1/T2 and readout error 0.489, and its couplers
# 7-17, 16-17, 17-18, 17-27 plus 8-18 and 62-63 are reported with error 1 (calibration.working_device()).
# System figures: clops_h 1975000 and mcps 109661 in conf_phoenix.json; IBM's dashboard (read by Grok
# on 2026-12-23, grok-research PR #140, and confirmed by the EZE OS verifier the same day, PR #144) shows
# CLOPS 2.0M, MCPS 109.7 kHz and 2Q error (layered) 2.644E-3.
IBM_PHOENIX_CONF = ("qiskit-ibm-runtime 0.53.0, fake_provider/backends/phoenix/conf_phoenix.json "
                    "(wheel of 2026-12-18, read 2026-12-24)")
_PHOENIX_BENCH = (
    Benchmark("clops_h", 1975000, "measured", "2026-12-18",
              "https://pypi.org/project/qiskit-ibm-runtime/0.53.0/ (conf_phoenix.json)"),
    Benchmark("mcps", 109661, "measured", "2026-12-18",
              "https://pypi.org/project/qiskit-ibm-runtime/0.53.0/ (conf_phoenix.json)"),
    Benchmark("eplg", 2.644e-3, "measured", "2026-12-23",
              "https://quantum.cloud.ibm.com/computers?system=ibm_phoenix"),
)
_add(Device(
    key="ibm_nighthawk_r2", vendor="IBM", model="Quantum Nighthawk r2 (ibm_phoenix)", qubits=120,
    topology_source="published", topology_ref=IBM_PHOENIX_CONF,
    technology="superconducting transmon, square lattice, 218 tunable couplers", form="cloud",
    native_gates=IBM_NATIVE, topology=nighthawk_r2,
    purchase="Cloud access through IBM Quantum Platform (Premium and Flex plans); no public price",
    source="https://www.ibm.com/quantum/blog/nighthawk-r2",
    sdk="Qiskit + qiskit-ibm-runtime",
    fidelity_1q=0.99976, fidelity_2q=0.99824, fidelity_readout=0.99536,
    # medians of prob_meas0_prep1 / prob_meas1_prep0 over the 120 qubits of props_phoenix.json, 0.53.0
    # (Grok's readout report, grok-research PR #158, recomputed by EZE OS on 2026-12-28)
    readout_p0_given_1=0.00732421875, readout_p1_given_0=0.001708984375,
    t1_us=180.0, t2_us=149.0, gate_time_1q_ns=40.0, gate_time_2q_ns=68.0, readout_ns=1340.0,
    gate_times_ns=(("xslow", 1000.0),),
    benchmarks=_PHOENIX_BENCH,
    notes="map and natives (cz, rz, sx, x; xslow 1000 ns accepted, never emitted) of ibm_phoenix from conf_phoenix.json, "
          "qiskit-ibm-runtime 0.53.0; figures are medians of one ibm_phoenix calibration "
          "(props_phoenix.json, 2026-11-22), live values come from backend.properties()",
    aliases=("nighthawk_r2", "ibm_phoenix"),
))

# --- full on-premises systems --------------------------------------------
_add(Device(
    key="iqm_spark", vendor="IQM Quantum Computers", model="IQM Spark", qubits=5,
    topology_source="inferred",
    topology_ref="IQM Spark page: '5 qubits, 4 couplers' (read 2026-12-18). IQM's paper on the Spark "
                 "prototype, Ronkko et al., arXiv:2402.07315v2 / EPJ Quantum Technol. 11, 32 (2024): "
                 "'a single central qubit connected to the four peripheral qubit through tunable "
                 "couplers in star topology' (read 2026-12-20); the paper makes no claim about the "
                 "commercial product, so the star stays an inference (also the IQM-built VTT Q5, "
                 "https://qx.vtt.fi/docs/devices/q5.html)",
    technology="superconducting transmon", form="system", native_gates=IQM_NATIVE,
    topology=lambda: star(5), purchase="Full system, reported under EUR 1M",
    source="https://iqm.tech/products/iqm-spark/", sdk="iqm-client / Qiskit-on-IQM / Cirq-on-IQM",
    # IQM Spark page (read 2026-12-03), typical: median 1q >= 99.9 %, median CZ >= 99.0 %,
    # median readout >= 97 %, 1q <= 20 ns, CZ <= 60 ns (minimum: 99.7 %, 98.0 %, 95 %, 40 ns, 100 ns).
    # T1, T2 and readout time are not published.
    fidelity_1q=0.999, fidelity_2q=0.99, fidelity_readout=0.97,
    gate_time_1q_ns=20.0, gate_time_2q_ns=60.0, aliases=("spark",),
))
# IQM Radiance product page, https://iqm.tech/products/iqm-radiance/ (modified 2026-06-18, read 2026-12-01):
# 20, 54 or 150 qubits; 54 and 150 on a square lattice with tunable couplers; arbitrary X/Y rotations
# (PRX) and CZ native. Spec list, typical: median PRX >= 99.9 %, median CZ >= 99.3 %, median readout
# >= 97.0 %, PRX <= 40 ns, CZ <= 60 ns (minimum guarantees: 99.7 %, 99.0 %, 95.0 %, 60 ns, 100 ns).
# Radiance 20 FAQ: median CZ 99.51 % over 30 pairs. Radiance 54 benchmarks: median CZ 99.5 %.
# No price is published; delivery "starting from 6 months".
# Radiance 20 layout: IQM does not publish it. The FAQ's "30 pairs" matches the 30 couplers of IQM's
# 20-qubit Garnet QPU (iqm_garnet()), while a 4x5 grid would have 31. Using the Garnet map is an EZE OS
# inference: no IQM page says Radiance 20 uses the Garnet layout (EZE OS verifier, 2026-12-10).
# Radiance 54 layout: not published either. Since 0.4.3 it uses the 90 couplers of IQM's 54-qubit Aphrodite
# architecture (iqm_aphrodite(), IQMFakeAphrodite in iqm-client) instead of an assumed 6x9 grid (93); that
# Radiance 54 has the Aphrodite layout is also an inference, not confirmed by IQM.
IQM_RADIANCE_SOURCE = "https://iqm.tech/products/iqm-radiance/"
# Benchmarks on the same page (modified 2026-06-18, read 2026-12-14; Radiance 54 figures also checked by
# the EZE OS verifier in grok-research PR #94 section 3). Radiance 20 FAQ, "the latest benchmarks measured
# on the 20-qubit quantum computer": max CZ 99.8 %, Quantum Volume 2^5 = 32, CLOPS 2600, 20-qubit GHZ with
# fidelity > 0.5, Q-score 11. Radiance 54 "Benchmarking results": 30-qubit GHZ with fidelity > 0.5,
# "Quantum volume of 64", "CLOPS ... of 2550", "Q-score of 24", maximum two-qubit fidelity "up to 99.85%".
# Radiance 150 technical specifications, "Typical": GHZ 20, quantum volume >= 32, Q-score >= 15,
# CLOPS_v >= 2600 (spec values, not a measured run).
_IQM_PAGE_DATE = "2026-06-18"


def _iqm_bench(basis: str, **values) -> Tuple[Benchmark, ...]:
    out = []
    for metric, value in values.items():
        at_least = isinstance(value, tuple)
        out.append(Benchmark(metric, value[0] if at_least else value, basis, _IQM_PAGE_DATE,
                             IQM_RADIANCE_SOURCE, at_least=at_least))
    return tuple(out)


_RADIANCE_20_BENCH = _iqm_bench("measured", quantum_volume=32, clops=2600, q_score=11, ghz_qubits=20,
                                fidelity_2q_max=0.998)
_RADIANCE_54_BENCH = _iqm_bench("measured", quantum_volume=64, clops=2550, q_score=24, ghz_qubits=30,
                                fidelity_2q_max=0.9985)
# a one-element tuple marks a ">=" typical value
_RADIANCE_150_BENCH = _iqm_bench("typical", ghz_qubits=20, quantum_volume=(32,), q_score=(15,),
                                 clops_v=(2600,))
_add(Device(
    key="iqm_radiance_20", vendor="IQM Quantum Computers", model="IQM Radiance 20", qubits=20,
    topology_source="inferred",
    topology_ref="map of IQM Garnet (IQMFakeGarnet, iqm-client 37.1.1); IQM does not confirm Radiance "
                 "20 uses it",
    technology="superconducting transmon", form="system", native_gates=IQM_NATIVE,
    topology=iqm_garnet, purchase="Full system, sales quote (no public price)",
    benchmarks=_RADIANCE_20_BENCH,
    source=IQM_RADIANCE_SOURCE, sdk="iqm-client / Qiskit-on-IQM", fidelity_2q=0.9951,
    notes="2q: median CZ over 30 pairs (IQM FAQ); coupling map of IQM Garnet (IQMFakeGarnet in "
          "iqm-client, 30 pairs) - inference, IQM does not confirm Radiance 20 uses the Garnet layout",
))
_add(Device(
    key="iqm_radiance_54", vendor="IQM Quantum Computers", model="IQM Radiance 54", qubits=54,
    topology_source="inferred",
    topology_ref="map of IQM Aphrodite (IQMFakeAphrodite, iqm-client 37.1.1); IQM does not confirm "
                 "Radiance 54 uses it",
    technology="superconducting transmon", form="system", native_gates=IQM_NATIVE,
    topology=iqm_aphrodite, purchase="Full system, sales quote (no public price)",
    benchmarks=_RADIANCE_54_BENCH,
    source=IQM_RADIANCE_SOURCE, sdk="iqm-client / Qiskit-on-IQM", fidelity_2q=0.995,
    notes="square lattice with tunable couplers; 2q: published median CZ; coupling map of IQM's "
          "Aphrodite architecture (IQMFakeAphrodite in iqm-client 37.1.1, fake_aphrodite.py, 90 pairs) - "
          "inference, IQM does not confirm Radiance 54 uses the Aphrodite layout",
    aliases=("radiance",),
))
_add(Device(
    key="iqm_radiance_150", vendor="IQM Quantum Computers", model="IQM Radiance 150", qubits=150,
    topology_source="assumed",
    topology_ref="IQM publishes a square lattice but no coupler list (grok-research PR #116); 10x15 "
                 "shape is EZE OS's",
    technology="superconducting transmon", form="system", native_gates=IQM_NATIVE,
    topology=lambda: grid(10, 15), purchase="Full system, sales quote (no public price); delivery from 6 months",
    benchmarks=_RADIANCE_150_BENCH,
    source=IQM_RADIANCE_SOURCE, sdk="iqm-client / Qiskit-on-IQM",
    fidelity_1q=0.999, fidelity_2q=0.993, fidelity_readout=0.97,
    gate_time_1q_ns=40.0, gate_time_2q_ns=60.0,
    notes="full square lattice; fidelities and gate times are IQM's typical spec values, "
          "the 10x15 shape of the lattice is an EZE OS assumption",
    aliases=("radiance_150",),
))
# IQM Halocene product page, https://iqm.tech/products/iqm-halocene/ (modified 2026-11-17, read
# 2026-12-08): "150 qubits with tunable couplers between the qubits", "Square lattice with the highest
# connectivity available at this scale", arbitrary X and Y rotations (PRX) and CZ native, layout for
# surface-code error correction, "Up to 5 high-quality logical qubits", secure on-premises deployment.
# Launch release, 2025-11-13 (https://iqm.tech/?p=14348): "commercially available by the end of 2026",
# "targeting 99.7% physical two-qubit gate fidelity". A target is not a measured figure, so the
# fidelity fields stay None; gate times, T1/T2, coupler count and price are not published.
_add(Device(
    key="iqm_halocene_150", vendor="IQM Quantum Computers", model="IQM Halocene 150", qubits=150,
    topology_source="assumed",
    topology_ref="IQM publishes a square lattice but no coupler list (grok-research PR #116); 10x15 "
                 "shape is EZE OS's",
    technology="superconducting transmon, square lattice, tunable couplers (QEC line)", form="system",
    native_gates=IQM_NATIVE, topology=lambda: grid(10, 15),
    purchase="On-prem system, sales quote (no public price); commercially available by the end of 2026",
    source="https://iqm.tech/products/iqm-halocene/", sdk="iqm-client / Qiskit-on-IQM",
    notes="IQM targets 99.7 % physical 2q fidelity (not a measured figure, so none is stored); "
          "the 10x15 shape of the lattice is an EZE OS assumption, IQM publishes no coupler count",
    aliases=("halocene",),
))
_add(Device(
    key="ibm_system_two_heron", vendor="IBM", model="Quantum System Two (Heron r2)", qubits=156,
    topology_source="published",
    topology_ref="qiskit-ibm-runtime 0.52.1, ibm_fez fake backend (Heron r2, read 2026-12-05)",
    technology="superconducting transmon", form="system", native_gates=IBM_NATIVE,
    # "156 qubits in a heavy-hexagonal lattice" (IBM processor types guide, read 2026-12-05);
    # edges from the ibm_fez fake backend, see heron_r2(). Heron r3 (July 2025) is described there
    # only as manufacturing improvements to coherence and gate fidelity, no new lattice.
    topology=heron_r2,
    # IBM On-Prem Plan: "an entirely dedicated on-premises quantum system that is serviced and
    # maintained by IBM Quantum" (quantum.cloud.ibm.com/docs/guides/plans-overview, read 2026-12-02)
    purchase="On-Prem Plan: dedicated system serviced and maintained by IBM; contact IBM (no public price)",
    source="https://www.ibm.com/quantum", sdk="Qiskit + qiskit-ibm-runtime",
    # Medians of IBM's ibm_kingston (Heron r2) calibration of 2026-04-15, props_kingston.json in
    # qiskit-ibm-runtime 0.52.1 (read 2026-12-07 with ezeos.calibration): SX error 2.36e-4, CZ error
    # 1.83e-3, readout error 9.52e-3, T1 283 µs, T2 144 µs, SX 32 ns, CZ 68 ns, readout 2280 ns.
    fidelity_1q=0.99976, fidelity_2q=0.99817, fidelity_readout=0.99048,
    # medians of prob_meas0_prep1 / prob_meas1_prep0 over the 156 qubits of props_kingston.json (same
    # file in 0.52.1 and 0.53.0; Grok's readout report, grok-research PR #158, recomputed 2026-12-28)
    readout_p0_given_1=0.011474609375, readout_p1_given_0=0.0087890625,
    t1_us=283.0, t2_us=144.0, gate_time_1q_ns=32.0, gate_time_2q_ns=68.0, readout_ns=2280.0,
    notes="fidelities, coherence and durations are medians of one ibm_kingston calibration "
          "(2026-04-15); a dedicated system is calibrated on its own",
    aliases=("ibm", "heron"),
))
# IBM Heron r3: ibm_boston, ibm_pittsburgh and ibm_aachen are processor_type Heron revision 3 in the
# qiskit-ibm-runtime 0.52.1 fake backends, with the same 176-coupler map and basis gates as ibm_fez
# (research by Grok, grok-research PR #66; re-read by EZE OS 2026-12-07). IBM's processor types guide
# describes r3 only as better coherence and gate fidelity, which the calibration data shows.
_add(Device(
    key="ibm_heron_r3", vendor="IBM", model="Heron r3 (ibm_boston)", qubits=156,
    topology_source="published",
    topology_ref="qiskit-ibm-runtime 0.52.1, ibm_boston fake backend, same map as ibm_fez (re-read "
                 "2026-12-07)",
    technology="superconducting transmon", form="cloud", native_gates=IBM_NATIVE, topology=heron_r2,
    purchase="Cloud access through IBM Quantum Platform; no public price",
    source="https://quantum.cloud.ibm.com/docs/en/guides/processor-types",
    sdk="Qiskit + qiskit-ibm-runtime",
    # Medians of the ibm_boston calibration of 2026-04-17 (props_boston.json, qiskit-ibm-runtime
    # 0.52.1, read 2026-12-07): SX error 1.45e-4, CZ error 1.28e-3, readout error 5.13e-3,
    # T1 292 µs, T2 353 µs, SX 32 ns, CZ 68 ns, readout 2200 ns.
    fidelity_1q=0.99986, fidelity_2q=0.99873, fidelity_readout=0.99487,
    # medians of prob_meas0_prep1 / prob_meas1_prep0 over the 156 qubits of props_boston.json (same file
    # in 0.52.1 and 0.53.0, read 2026-12-28; Grok's PR #158 gives the ibm_pittsburgh r3 medians instead)
    readout_p0_given_1=0.0048828125, readout_p1_given_0=0.00390625,
    t1_us=292.0, t2_us=353.0, gate_time_1q_ns=32.0, gate_time_2q_ns=68.0, readout_ns=2200.0,
    notes="same coupling map as Heron r2; figures are medians of one ibm_boston calibration "
          "(2026-04-17), live values come from backend.properties()",
    aliases=("heron_r3", "ibm_boston"),
))
_add(Device(
    key="ionq_forte_enterprise", vendor="IonQ", model="Forte Enterprise", qubits=36,
    topology_source="published",
    topology_ref="IonQ Forte Enterprise page: 'Any qubit in the system can be directly entangled with "
                 "any other qubit' (https://ionq.com/quantum-systems/forte-enterprise, read "
                 "2026-12-18)",
    technology="trapped ion (Yb+)", form="system", native_gates=IONQ_FORTE_NATIVE,
    topology=lambda: all_to_all(36), purchase="Full system, contact sales",
    source="https://ionq.com/quantum-systems/forte-enterprise",
    sdk="IonQ API (native gates JSON) / Amazon Braket / Qiskit-IonQ",
    # Forte Enterprise page (read 2026-12-03): 1Q gate error 0.02 %, 2Q gate error 0.4 %,
    # SPAM error 0.5 %, "T1 & T2: 10-100s, ~1s". T1 keeps the low end of the published range.
    fidelity_1q=0.9998, fidelity_2q=0.996, fidelity_readout=0.995,
    t1_us=10e6, t2_us=1e6, aliases=("ionq", "forte"),
))
# IonQ Tempo product page, https://www.ionq.com/quantum-systems/tempo (read 2026-12-10): "Target
# qubits" 100 ("the number of physical qubits in the system"), "Target fidelity" 99.9 %, designed to
# target #AQ 64; no native gates, connectivity, price or date. IonQ release of 2026-12-07 (Notch
# Compute, Utah): "an on-premises IonQ Tempo quantum computer" with "100 physical qubits with all-to-all
# connectivity", installation "expected in the second half of 2027", no price. Targets are not measured
# figures and IonQ publishes no Tempo native set, so fidelities stay None and native_gates is empty.
_add(Device(
    key="ionq_tempo", vendor="IonQ", model="Tempo", qubits=100,
    topology_source="published",
    topology_ref="IonQ release of 2026-12-07 (Notch Compute): '100 physical qubits with all-to-all "
                 "connectivity'",
    technology="trapped ion, all-to-all", form="system", native_gates=(),
    topology=lambda: all_to_all(100),
    purchase="On-prem system, sales quote (no public price); first public sale 2026-12-07, "
             "installation expected in the second half of 2027",
    source="https://www.ionq.com/quantum-systems/tempo",
    sdk="IonQ API / Qiskit-IonQ (native set not published)",
    notes="100 qubits and 99.9 % fidelity are IonQ targets, not measurements, so no fidelity is "
          "stored; IonQ publishes no Tempo native gates, so EZE OS assumes none and will not "
          "transpile for it; on-prem and all-to-all per IonQ's Notch Compute release (2026-12-07)",
    aliases=("tempo",),
))
_add(Device(
    key="quantinuum_helios", vendor="Quantinuum", model="Helios", qubits=98,
    topology_source="published",
    topology_ref="Quantinuum Helios Product Data Sheet v1.2 (2026-06-09): 'Connectivity All-to-all' "
                 "(https://docs.quantinuum.com/systems/data_sheets/Quantinuum%20Helios%20Product%20Data%20Sheet.pdf, "
                 "read 2026-12-18)",
    technology="trapped ion (Ba+)", form="system", native_gates=QUANTINUUM_NATIVE,
    topology=lambda: all_to_all(98), purchase="Sales contract, no public price; also via cloud",
    source="https://www.quantinuum.com/blog/introducing-helios-the-most-accurate-quantum-computer-in-the-world",
    sdk="pytket + Quantinuum Nexus (qnexus)",
    # Quantinuum, 2025-11-05: 1q 99.9975 %, 2q 99.921 % across all qubit pairs (read 2026-11-28)
    fidelity_1q=0.999975, fidelity_2q=0.99921, aliases=("quantinuum", "helios"),
))
_add(Device(
    key="aqt_ibex_q1", vendor="Alpine Quantum Technologies (AQT)", model="IBEX Q1", qubits=12,
    topology_source="published",
    topology_ref="fully connected per the AWS launch blog of 2025-11-18 (docs/HARDWARE.md)",
    technology="trapped ion (Ca+), 19-inch rack", form="cloud", native_gates=AQT_NATIVE,
    topology=lambda: all_to_all(12),
    purchase="Cloud access through Amazon Braket (no public price); AQT's purchasable rack system is MARMOT",
    source="https://aws.amazon.com/blogs/quantum-computing/amazon-braket-launches-trapped-ion-quantum-computer-from-alpine-quantum-technologies",
    sdk="qiskit-aqt-provider / Amazon Braket",
    # AWS, 2025-11-18: "average two-qubit gate fidelity of 97.7% across all qubit pairs"
    # (read 2026-11-29); 1q and readout fidelities not published there
    fidelity_2q=0.977, aliases=("aqt", "ibex"),
))
_add(Device(
    key="aqt_marmot", vendor="Alpine Quantum Technologies (AQT)", model="MARMOT", qubits=20,
    topology_source="published",
    topology_ref="aqt.eu/marmot: '20 fully connected qubits' (read 2026-12-04)",
    technology="trapped ion, two 19-inch racks, < 2 kW", form="system", native_gates=AQT_NATIVE,
    topology=lambda: all_to_all(20), purchase="On-premises system, contact AQT sales (no public price)",
    source="https://www.aqt.eu/marmot/", sdk="qiskit-aqt-provider",
    # aqt.eu/marmot (read 2026-12-04): "20 fully connected qubits", natives RZ, R, RXX,
    # 1q fidelity (99.96 +/- 0.01) % and 2q (98.47 +/- 0.3) % over all pairs of an 11-qubit
    # register, T1 (1.165 +/- 0.011) s, "T2 time between 0.5-1.2 s" (low end kept, kind not
    # stated), gate times "on the order of 10 to 100 us" (a range, so no single value is
    # loaded), max. gate count per circuit 2000. SPAM and readout time are not published.
    fidelity_1q=0.9996, fidelity_2q=0.9847, t1_us=1.165e6, t2_us=0.5e6, max_gates=2000,
    notes="Fits two 19-inch rack cabinets, < 2 m2 footprint, < 2 kW from one wall plug.",
    aliases=("marmot",),
))
# SpinQ publishes no gate or readout fidelity for its NMR desktops: the Triangulum II page lists only
# algorithm fidelities (Grover 0.83, Deutsch 0.88), so the 0.99 / 0.95 figures EZE OS carried until
# 0.3.12 had no official source and were removed (radar 2026-12-02 E7, confirmed by the Verificador
# on 2026-12-03 in grok-research PR #52).
# SpinQ launch prices in Japan. PC Watch, 2022-12-15 (read 2026-12-19,
# https://pc.watch.impress.co.jp/docs/news/1463929.html): Switch Science started selling Gemini Mini
# "118万8,000円から", Gemini 572万円 and Triangulum 792万円; the article does not say whether tax is
# included. Switch Science's Triangulum page (https://www.switch-science.com/products/8680, read
# 2026-12-19) gives 発売日 2022-12-15 and marks it 販売終了 (discontinued); its 8,910,000 yen is only
# a reference at the 2026-11-13 exchange rate, so it is not stored as a price.
_SPINQ_LAUNCH_SOURCE = "https://pc.watch.impress.co.jp/docs/news/1463929.html"
_add(Device(
    key="spinq_triangulum", vendor="SpinQ", model="Triangulum", qubits=3,
    topology_source="published",
    topology_ref="SpinQ, arXiv:2202.02983: three 19F spins of C2F3I with couplings J12, J13 and J23 "
                 "(-128, 68 and 49 Hz), so every pair is coupled (read 2026-12-18)",
    technology="NMR (room temperature, desktop)", form="system", native_gates=NMR_NATIVE,
    topology=lambda: all_to_all(3), purchase="Desktop; launched in Japan at JPY 7,920,000 (2022-12-15), "
             "discontinued at Switch Science (read 2026-12-19)",
    prices=(PricePoint(7_920_000, "JPY", "2022-12-15", "launch", "Triangulum (3 qubits), Switch Science",
                       _SPINQ_LAUNCH_SOURCE),),
    source="https://www.spinquanta.com/", sdk="SpinQit; EZE OS emits OpenQASM 2",
    # SpinQ, arXiv:2202.02983 III.2: "The T1 and T2 for the 19F spins are about 7s and 0.2s"
    # (approximate, same for the three spins; how T2 was measured is not stated). The 10 us global
    # 90-degree pulse is in ezeos.nmr: the paper runs every gate as one GRAPE pulse, so no single
    # 1q/2q gate time is published.
    t1_us=7e6, t2_us=0.2e6,
    notes="Educational device; no entanglement advantage.", aliases=("triangulum",),
))
_add(Device(
    key="spinq_gemini_mini", vendor="SpinQ", model="Gemini Mini", qubits=2,
    topology_source="published",
    topology_ref="Feng et al., arXiv:2310.09386 Fig. 49 (molecule table for 'Gemini and Gemini Mini'): "
                 "dimethyl phosphite, qubits 31P and 1H with J = 697.4 Hz, so the only pair is coupled "
                 "(read 2026-12-20; couplings in ezeos.nmr)",
    technology="NMR (room temperature, portable)", form="system", native_gates=NMR_NATIVE,
    topology=lambda: all_to_all(2), purchase="Portable; launched in Japan from JPY 1,188,000 (2022-12-15)",
    prices=(PricePoint(1_188_000, "JPY", "2022-12-15", "launch", "Gemini Mini (2 qubits), Switch Science",
                       _SPINQ_LAUNCH_SOURCE, starting_at=True),),
    source="https://www.spinquanta.com/", sdk="SpinQit; EZE OS emits OpenQASM 2",
    # SpinQ technical spec page (https://www.spinq.com/en/technical-spec/spinq-gemini-mini, read
    # 2026-12-25): "~3s(T₁)；~150ms(T₂)", one figure for the device (not per nucleus); no gate
    # fidelity and no pulse width are published there (only algorithm fidelities, Grover "0.80" and
    # Deutsch "0.86"). 0.4.13 carried 8 s / 200 ms from an undated older copy at spinquanta.com.
    t1_us=3e6, t2_us=0.15e6,
    notes="Cheapest quantum computer on the market; educational.", aliases=("gemini_mini",),
))
# SpinQ Gemini: same molecule as Gemini Mini (dimethyl phosphite, 31P and 1H, J = 697.4 Hz;
# arXiv:2310.09386 Fig. 49 covers "Gemini and Gemini Mini"). SpinQ's paper on this machine,
# arXiv:2101.10017v2 III.1, gives T1/T2 per nucleus (31P 7.2 s / 0.5 s, 1H 4 s / 0.3 s) and III.2
# 90-degree square pulses of 20 us (31P) and 10 us (1H); since the two qubits differ, the
# per-nucleus figures live in ezeos.nmr and the device-wide t1/t2 and gate times stay None.
_add(Device(
    key="spinq_gemini", vendor="SpinQ", model="Gemini", qubits=2,
    topology_source="published",
    topology_ref="SpinQ, arXiv:2101.10017v2 Fig. 4: dimethyl phosphite, qubits 31P and 1H with "
                 "J = 697.4 Hz, so the only pair is coupled (read 2026-12-22; couplings in ezeos.nmr)",
    technology="NMR (room temperature, desktop)", form="system", native_gates=NMR_NATIVE,
    topology=lambda: all_to_all(2), purchase="Desktop; launched in Japan at JPY 5,720,000 (2022-12-15)",
    prices=(PricePoint(5_720_000, "JPY", "2022-12-15", "launch", "Gemini (2 qubits), Switch Science",
                       _SPINQ_LAUNCH_SOURCE),),
    source="https://arxiv.org/abs/2101.10017", sdk="SpinQit; EZE OS emits OpenQASM 2",
    notes="Educational and research desktop, ~1 T permanent magnets (arXiv:2101.10017).",
    aliases=("gemini",),
))
_add(Device(
    key="dwave_advantage2", vendor="D-Wave", model="Advantage2", qubits=4400,
    topology_source="none",
    topology_ref="annealer: programmed as QUBO/Ising through Ocean, no gate coupling map; qubit "
                 "graph Zephyr Z(12, 4) in ezeos.zephyr (D-Wave solver properties, read 2026-12-21)",
    technology="superconducting flux qubits, quantum annealing", form="annealer", native_gates=(),
    topology=lambda: [], purchase="On-premises purchase by agreement (FAU: USD 20M, 2026-01-26)",
    # Business Wire, 2026-01-26 (read 2026-12-19): Florida Atlantic University will "purchase and
    # install an Advantage2 annealing quantum computer at its Boca Raton campus"; "The agreement
    # represents a $20 million commitment from FAU". FAU is a public university, hence "contract".
    prices=(PricePoint(20_000_000, "USD", "2026-01-26", "contract",
                       "Advantage2 annealing quantum computer installed at FAU's Boca Raton campus",
                       "https://www.businesswire.com/news/home/20260126961946/en/"),),
    source="https://www.dwavequantum.com/solutions-and-products/systems/",
    sdk="D-Wave Ocean SDK (QUBO / Ising problems, not gate circuits)", gate_model=False,
    non_gate_model="annealing",
    aliases=("dwave", "advantage2"),
))
# Pasqal Orion Gamma. Pasqal QPU docs, https://docs.pasqal.com/qpu-emulators/qpus/ (read 2026-12-13):
# FRESNEL_SA1 "140-200" max qubits (max_atom_num 200) and SOL "up to 140 qubits", both "Analog mode";
# SOL only at the Cineca HPC centre. EuroHPC release of 2025-03-27 (read 2026-12-13): EuroQCS-Italy,
# a neutral-atom quantum simulator by Pasqal with "at least 140 qubits operating in analogue mode",
# hosted by CINECA in Bologna, "a total acquisition cost of EUR 13 million" (the EUR 12.99M EZE OS
# carried until 0.4.3 had no primary source). SOL was inaugurated at CINECA on 2026-06-11 (grok-research
# PR #90 section 3). No digital gate set is published, so the transpiler refuses it.
_add(Device(
    key="pasqal_orion", vendor="Pasqal", model="Orion Gamma", qubits=140,
    topology_source="none",
    topology_ref="analog mode only (Pulser), no gate coupling map",
    technology="neutral atoms (analog / Rydberg)", form="system", native_gates=(),
    topology=lambda: [], purchase="By contract, no public price (EuroQCS-Italy: EUR 13M procurement, 2025-03-27)",
    source="https://docs.pasqal.com/qpu-emulators/qpus/", sdk="Pulser (analog pulse sequences)",
    gate_model=False, non_gate_model="analog",
    prices=(PricePoint(13_000_000, "EUR", "2025-03-27", "contract",
                       "EuroQCS-Italy neutral-atom quantum simulator (>= 140 qubits, analogue), hosted at CINECA",
                       "https://eurohpc-ju.europa.eu/signature-procurement-contract-eurohpc-quantum-"
                       "computer-located-italy-2025-03-27_en"),),
    notes="140 to 200 atoms depending on the unit (FRESNEL_SA1 up to 200, SOL at CINECA up to 140); "
          "analog mode only, program it with Pulser.",
    aliases=("pasqal", "orion_gamma"),
))

# simulator target
_add(Device(
    key="ezeos_sim", vendor="EZE OS", model="Local state-vector simulator", qubits=22,
    topology_source="defined",
    topology_ref="EZE OS local state-vector simulator: every pair of its 22 qubits",
    technology="classical simulation", form="system",
    native_gates=("u", "rx", "ry", "rz", "h", "x", "cx", "cz", "swap"),
    topology=lambda: all_to_all(22), purchase="Free, included with EZE OS",
    source="https://ezeos.org", sdk="ezeos", fidelity_1q=1.0, fidelity_2q=1.0, fidelity_readout=1.0,
    aliases=("local", "sim"),
))


def get(key: str) -> Device:
    k = key.lower().replace("-", "_").replace(" ", "_")
    if k in CATALOG:
        return CATALOG[k]
    matches = [d for d in unique() if k in d.key or k in d.model.lower().replace(" ", "_")]
    if len(matches) == 1:
        return matches[0]
    raise KeyError(f"unknown device '{key}'. Run `ezeos devices` to list them.")


def unique() -> List[Device]:
    seen, out = set(), []
    for d in CATALOG.values():
        if d.key not in seen:
            seen.add(d.key)
            out.append(d)
    return out


def table(gate_model_only: bool = False) -> str:
    rows = [("KEY", "VENDOR", "MODEL", "QUBITS", "FORM", "TECHNOLOGY")]
    for d in unique():
        if gate_model_only and not d.gate_model:
            continue
        rows.append((d.key, d.vendor, d.model, str(d.qubits), d.form, d.technology))
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    return "\n".join("  ".join(c.ljust(w) for c, w in zip(r, widths)) for r in rows)


def data_gaps(vendor: Optional[str] = None, gate_model_only: bool = True) -> List[Tuple[Device, List[str]]]:
    """``(device, missing fields)`` for every catalog entry, optionally for one vendor.

    ``vendor`` matches case-insensitively as a substring of :attr:`Device.vendor`. Annealers are
    left out by default because gate fidelities and gate times do not apply to them. This is the
    list of figures still to be found in vendor material before they can enter the catalog.
    """
    needle = vendor.lower() if vendor else None
    out = []
    for d in unique():
        if gate_model_only and not d.gate_model:
            continue
        if needle and needle not in d.vendor.lower():
            continue
        out.append((d, d.missing_data()))
    return out


def missing_by_field(vendor: Optional[str] = None) -> Dict[str, List[str]]:
    """For each of :data:`PUBLISHED_FIELDS`, the keys of the gate-model devices that lack it."""
    gaps = data_gaps(vendor)
    return {name: [d.key for d, missing in gaps if name in missing] for name in PUBLISHED_FIELDS}


def gaps_table(vendor: Optional[str] = None) -> str:
    """Plain-text table of published (``y``) and unpublished (``-``) figures per device."""
    rows = [("KEY",) + _GAP_HEADERS + ("COVERAGE",)]
    for d, missing in data_gaps(vendor):
        marks = tuple("-" if name in missing else "y" for name in PUBLISHED_FIELDS)
        rows.append((d.key,) + marks + (f"{round(100 * d.data_coverage())}%",))
    if len(rows) == 1:
        raise KeyError(f"no gate-model device from vendor '{vendor}'")
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    return "\n".join("  ".join(c.ljust(w) for c, w in zip(r, widths)).rstrip() for r in rows)


def price_table() -> str:
    """Plain-text table of every dated public price figure in the catalog, oldest first.

    Only ``list`` rows are prices a buyer can expect today; ``launch``, ``order`` and ``contract``
    rows are history or deals and say so in the KIND column.
    """
    rows = [("KEY", "DATE", "KIND", "AMOUNT", "UNITS", "COVERS")]
    points = [(d, p) for d in unique() for p in d.prices]
    for d, p in sorted(points, key=lambda dp: (dp[1].date, dp[0].key)):
        amount = ("from " if p.starting_at else "") + f"{p.currency} {p.amount:,.0f}"
        rows.append((d.key, p.date, p.kind, amount, str(p.units), p.covers))
    if len(rows) == 1:
        raise KeyError("no device in the catalog has a published price")
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    return "\n".join("  ".join(c.ljust(w) for c, w in zip(r, widths)).rstrip() for r in rows)


def benchmark_table() -> str:
    """Plain-text table of every published system benchmark, grouped by device."""
    rows = [("KEY", "METRIC", "VALUE", "BASIS", "AS OF")]
    for d in unique():
        for b in sorted(d.benchmarks, key=lambda b: list(BENCHMARK_METRICS).index(b.metric)):
            value = b.label().split(" (")[0]
            rows.append((d.key, b.metric, value, b.basis, b.as_of))
    if len(rows) == 1:
        raise KeyError("no device in the catalog has a published benchmark")
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    return "\n".join("  ".join(c.ljust(w) for c, w in zip(r, widths)).rstrip() for r in rows)


def maps_by_source() -> Dict[str, List[str]]:
    """Device keys grouped by where their coupling map comes from (keys of TOPOLOGY_SOURCES)."""
    out: Dict[str, List[str]] = {s: [] for s in TOPOLOGY_SOURCES}
    for d in unique():
        if not d.topology_source:
            raise ValueError(f"catalog device '{d.key}' has no topology_source")
        out[d.topology_source].append(d.key)
    return out


def topology_table(source: Optional[str] = None) -> str:
    """Plain-text table of each device's coupling map: source, couplers and qubits it reaches."""
    if source is not None and source not in TOPOLOGY_SOURCES:
        raise KeyError(f"unknown topology source '{source}'; use one of {', '.join(TOPOLOGY_SOURCES)}")
    rows = [("KEY", "MAP", "COUPLERS", "LARGEST REGION")]
    for d in unique():
        if source is not None and d.topology_source != source:
            continue
        edges = d.coupling_map()
        region = str(len(d.components()[0])) if edges else "-"
        rows.append((d.key, d.topology_source, str(len(edges)) if edges else "-", region))
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    return "\n".join("  ".join(c.ljust(w) for c, w in zip(r, widths)).rstrip() for r in rows)

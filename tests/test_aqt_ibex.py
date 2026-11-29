"""AQT IBEX Q1 native gates: matrices, transpilation, angle ranges and catalog data.

References (read 2026-11-29):
- qiskit-aqt-provider user guide, https://qiskit-community.github.io/qiskit-aqt-provider/guide.html
  The AQT API accepts R(theta, phi), RZ, RXX and a final measurement; R is wrapped to
  theta in [0, pi], phi in [0, 2 pi]; the hardware implements RXX with theta in (0, pi/2].
- AWS Quantum Technologies Blog, 2025-11-18: IBEX Q1 is a 12-qubit fully connected
  trapped-ion system with "average two-qubit gate fidelity of 97.7%" and natives RZ, R, RXX.
R(theta, phi) = exp(-i theta/2 (cos phi X + sin phi Y)), RXX(theta) = exp(-i theta/2 X⊗X).
"""
import cmath
import math
import random

import pytest

from ezeos import algorithms as A
from ezeos import devices as D
from ezeos import gates as G
from ezeos.backends import AQTBackend, backend_for
from ezeos.backends.vendors import _prx_to_u
from ezeos.circuit import Circuit
from ezeos.qasm import to_qasm2
from ezeos.simulator import circuit_unitary
from ezeos.transpile import transpile

PI = math.pi
X = [[0j, 1 + 0j], [1 + 0j, 0j]]
Y = [[0j, -1j], [1j, 0j]]


def doc_r(theta, phi):
    c, s = math.cos(theta / 2), math.sin(theta / 2)
    n = [[math.cos(phi) * X[r][k] + math.sin(phi) * Y[r][k] for k in range(2)] for r in range(2)]
    return [[c * (r == k) - 1j * s * n[r][k] for k in range(2)] for r in range(2)]


def doc_rxx(theta):
    """exp(-i theta/2 X⊗X) = cos(theta/2) I - i sin(theta/2) X⊗X (X⊗X is the anti-identity)."""
    c, s = math.cos(theta / 2), math.sin(theta / 2)
    return [[c * (r == k) - 1j * s * (r + k == 3) for k in range(4)] for r in range(4)]


@pytest.mark.parametrize("theta,phi", [(0.0, 0.0), (PI, 0.0), (PI / 2, PI / 2), (0.41, 5.9), (2.7, 3.3)])
def test_r_matches_aqt_definition_exactly(theta, phi):
    u = G.get("r").unitary((theta, phi))
    assert G.is_unitary(u)
    assert G.allclose(u, doc_r(theta, phi))
    # R(theta, 0) = RX(theta) and R(theta, pi/2) = RY(theta)
    assert G.allclose(G.get("r").unitary((theta, 0.0)), G.get("rx").unitary((theta,)))
    assert G.allclose(G.get("r").unitary((theta, PI / 2)), G.get("ry").unitary((theta,)))


@pytest.mark.parametrize("theta", [0.2, PI / 4, PI / 2, -0.9])
def test_rxx_matches_definition_exactly(theta):
    assert G.allclose(G.get("rxx").unitary((theta,)), doc_rxx(theta))


def test_ibex_catalog_entry_uses_documented_natives_and_fidelity():
    ibex = D.get("aqt_ibex_q1")
    assert ibex.native_gates == ("r", "rz", "rxx")
    assert ibex.qubits == 12
    assert len(ibex.topology()) == 12 * 11 // 2  # fully connected
    assert ibex.fidelity_2q == pytest.approx(0.977)
    assert "aws.amazon.com/blogs/quantum-computing" in ibex.source
    assert D.get("aqt") is ibex


def test_inverse_of_r():
    c = Circuit(1).r(1.1, 0.4, 0).rz(0.3, 0).r(2.0, 5.0, 0)
    both = Circuit(1)
    both.instructions = c.instructions + c.inverse().instructions
    assert G.allclose(circuit_unitary(both), G.identity(2))


def _random_circuit(n, depth, rng):
    c = Circuit(n)
    for _ in range(depth):
        a, b = rng.sample(range(n), 2)
        c.u(rng.uniform(-PI, PI), rng.uniform(-PI, PI), rng.uniform(-PI, PI), a)
        c.cx(a, b)
        c.rxx(rng.uniform(-PI, PI), b, a)
        c.ry(rng.uniform(-PI, PI), b)
    return c


def _reduce(native, n, layout):
    idx = {p: k for k, p in enumerate(layout[:n])}
    red = Circuit(n)
    for ins in native:
        red.append(ins.name, [idx[q] for q in ins.qubits], ins.params)
    return red


@pytest.mark.parametrize("seed", [7, 8, 9])
def test_ibex_transpile_preserves_exact_unitary_and_angle_ranges(seed):
    rng = random.Random(seed)
    circ = _random_circuit(3, 6, rng)
    native, rep = transpile(circ, D.get("aqt_ibex_q1"))
    assert {i.name for i in native} <= {"r", "rz", "rxx"}
    assert rep.initial_layout == rep.final_layout  # all-to-all: no SWAPs
    AQTBackend.check(native)
    assert G.equal_up_to_phase(circuit_unitary(_reduce(native, 3, rep.initial_layout)), circuit_unitary(circ))


def test_ibex_bell_uses_one_rxx_and_exports_to_qasm2():
    native, _ = transpile(A.bell(), D.get("aqt_ibex_q1"))
    gates = [i.name for i in native if i.is_gate]
    assert gates.count("rxx") == 1
    assert "rx" not in gates and "ry" not in gates
    AQTBackend.check(native)
    qasm = to_qasm2(_prx_to_u(native))
    assert "rxx(pi/2)" in qasm and "\nr(" not in qasm


def test_check_rejects_non_native_gates_and_out_of_range_angles():
    with pytest.raises(ValueError, match="not an AQT native"):
        AQTBackend.check(Circuit(2).cx(0, 1))
    with pytest.raises(ValueError, match="R\\("):
        AQTBackend.check(Circuit(1).r(-0.5, 0.0, 0))
    with pytest.raises(ValueError, match="R\\("):
        AQTBackend.check(Circuit(1).r(0.5, 7.0, 0))
    with pytest.raises(ValueError, match="RXX"):
        AQTBackend.check(Circuit(2).rxx(PI, 0, 1))
    with pytest.raises(ValueError, match="RXX"):
        AQTBackend.check(Circuit(2).rxx(0.0, 0, 1))
    c = Circuit(2, 2).r(0.5, 0.0, 0)
    c.measure(0, 0)
    c.rz(0.1, 1)
    AQTBackend.check(c)       # a gate on another qubit is fine
    c.rz(0.1, 0)
    with pytest.raises(ValueError, match="end with the measurement"):
        AQTBackend.check(c)
    ok = Circuit(2).r(PI, 2 * PI, 0).rxx(PI / 2, 0, 1).rz(-3.0, 1)
    ok.measure_all()
    AQTBackend.check(ok)


def test_aqt_backend_is_registered_and_braket_stays_the_default():
    ibex = D.get("aqt_ibex_q1")
    assert isinstance(backend_for(ibex, "aqt"), AQTBackend)
    assert backend_for(ibex).name == "braket"

"""Rigetti Cepheus-1-108Q: restricted RX synthesis, CZ-only entangler, catalog data and checks.

References (read 2026-11-30):
- qBraid Rigetti provider guide, https://docs.qbraid.com/v2/sdk/user-guide/providers/rigetti
  Cepheus accepts RX only at +-pi/2 and +-pi, RZ at any angle, CZ, I and MEASURE.
- AWS Quantum Technologies Blog, 2026-06-01: CZ replaces the iSWAP of Ankaa-2 and Ankaa-3;
  twelve 9-qubit chiplets in a 3x4 array, up to four nearest neighbours per qubit.
- Rigetti press release, 2026-04-07: 99.1 % median 2q fidelity (~60 ns), 99.9 % median 1q fidelity.
- Rigetti Q3 2026 results, 2026-11-10 (read 2026-12-02): 99.5 % median 2q fidelity on the full
  108 qubits, which replaces the launch figure in the catalog.
"""
import math
import random

import pytest

from ezeos import algorithms as A
from ezeos import devices as D
from ezeos import gates as G
from ezeos.backends import BraketBackend, backend_for, rigetti_cepheus_check
from ezeos.circuit import Circuit
from ezeos.simulator import circuit_unitary
from ezeos.transpile import Layout, _rigetti_ry, synth_1q, transpile

PI = math.pi
ALLOWED = (PI / 2, -PI / 2, PI, -PI)


def _rx_ok(theta):
    return any(abs(theta - a) < 1e-9 for a in ALLOWED)


def _seq_unitary(seq):
    c = Circuit(1)
    for ins in seq:
        c.append(ins.name, [0], ins.params)
    return circuit_unitary(c)


@pytest.mark.parametrize("theta", [PI / 2, -PI / 2, PI, -PI, 0.3, -2.1, 1.0e-3, 3.0])
def test_rigetti_ry_is_exact_and_uses_only_calibrated_rx(theta):
    seq = _rigetti_ry(theta, 0)
    assert all(_rx_ok(i.params[0]) for i in seq if i.name == "rx")
    assert G.equal_up_to_phase(_seq_unitary(seq), G.get("ry").unitary((theta,)))


def test_calibrated_angles_need_one_rx_and_others_two():
    assert [i.name for i in _rigetti_ry(PI / 2, 0)].count("rx") == 1
    assert [i.name for i in _rigetti_ry(PI, 0)].count("rx") == 1
    assert [i.name for i in _rigetti_ry(0.7, 0)].count("rx") == 2


@pytest.mark.parametrize("seed", range(5))
def test_synth_1q_rx_rz_matches_random_unitaries(seed):
    rng = random.Random(seed)
    u = G.get("u").unitary((rng.uniform(0, PI), rng.uniform(-PI, PI), rng.uniform(-PI, PI)))
    seq = synth_1q(u, 0, ("rx", "rz"))
    assert {i.name for i in seq} <= {"rx", "rz"}
    assert all(_rx_ok(i.params[0]) for i in seq if i.name == "rx")
    assert G.equal_up_to_phase(_seq_unitary(seq), u)


def test_cepheus_catalog_entry():
    dev = D.get("rigetti_cepheus_1_108q")
    assert dev.native_gates == ("rx", "rz", "cz") and "iswap" not in dev.native_gates
    assert dev.qubits == 108 and dev.form == "cloud"
    nb = dev.neighbors()
    assert max(len(v) for v in nb.values()) == 4          # up to four nearest neighbours
    assert [q for q in range(108) if not nb[q]] == [8]    # Braket's graph: qubit 8 has no coupler
    assert dev.fidelity_1q == pytest.approx(0.999)
    assert dev.fidelity_2q == pytest.approx(0.995)          # Rigetti Q3 2026, full 108 qubits
    assert "80-qubit" in dev.notes and "50-qubit" in dev.notes
    assert D.get("cepheus") is dev


def _chain_circuit(rng, depth):
    c = Circuit(3)
    for _ in range(depth):
        a = rng.choice([0, 1])
        c.u(rng.uniform(-PI, PI), rng.uniform(-PI, PI), rng.uniform(-PI, PI), a)
        c.cx(a, a + 1)
        c.ry(rng.uniform(-PI, PI), a + 1)
        c.rzz(rng.uniform(-PI, PI), a + 1, a)
    return c


@pytest.mark.parametrize("seed", [11, 12, 13])
def test_cepheus_transpile_preserves_exact_unitary(seed):
    rng = random.Random(seed)
    circ = _chain_circuit(rng, 5)
    native, rep = transpile(circ, D.get("cepheus"), layout=Layout([0, 1, 2]))  # q0-q1-q2 is a row
    assert rep.swaps_inserted == 0
    assert {i.name for i in native} <= {"rx", "rz", "cz"}
    rigetti_cepheus_check(native)
    red = Circuit(3)
    for ins in native:
        red.append(ins.name, ins.qubits, ins.params)
    assert G.equal_up_to_phase(circuit_unitary(red), circuit_unitary(circ))


def test_cepheus_bell_uses_one_cz():
    native, _ = transpile(A.bell(), D.get("cepheus"))
    names = [i.name for i in native if i.is_gate]
    assert names.count("cz") == 1 and "iswap" not in names
    rigetti_cepheus_check(native)


def test_novera_still_exact_with_restricted_rx():
    rng = random.Random(3)
    circ = _chain_circuit(rng, 3)
    native, rep = transpile(circ, D.get("rigetti_novera"), layout=Layout([0, 1, 2]))
    assert rep.swaps_inserted == 0
    red = Circuit(3)
    for ins in native:
        red.append(ins.name, ins.qubits, ins.params)
    assert G.equal_up_to_phase(circuit_unitary(red), circuit_unitary(circ))


def test_check_rejects_uncalibrated_rx_and_non_native_gates():
    with pytest.raises(ValueError, match="no Cepheus calibration"):
        rigetti_cepheus_check(Circuit(1).rx(0.3, 0))
    with pytest.raises(ValueError, match="not a Cepheus native"):
        rigetti_cepheus_check(Circuit(2).iswap(0, 1))
    with pytest.raises(ValueError, match="not a Cepheus native"):
        rigetti_cepheus_check(Circuit(1).ry(PI / 2, 0))
    ok = Circuit(2).rx(-PI / 2, 0).rx(PI, 1).rz(0.123, 0).cz(0, 1)
    ok.measure_all()
    rigetti_cepheus_check(ok)


def test_cepheus_defaults_to_braket_and_novera_to_export():
    assert isinstance(backend_for(D.get("cepheus")), BraketBackend)
    assert backend_for(D.get("rigetti_novera")).name == "export"

"""Rigetti Novera on the CZ-based native set (no iSWAP) and Cepheus-1-108Q coherence.

Sources (read 2026-12-06):
- Quantum Machines blog, 2026-05-27, https://www.quantum-machines.co/blog/rigetti-novera-99-5-fidelity-opx1000/:
  Novera couplers "designed for high-fidelity Controlled-Z (CZ) gates".
- Zurich Instruments blog, 2026-03-16, https://www.zhinst.com/en/blogs/first-cooldown-two-qubit-gates-how-bring-new-novera-qpu-laboneqs-automation-framework/:
  the chip "is optimized for CZ two-qubit gate operations".
- Open Quantum Rigetti provider page, https://www.openquantum.com/providers/rigetti:
  Cepheus-1-108Q "T1: 25 microseconds, T2: 10 microseconds" (also in Rigetti's April 2026 spec sheet).
"""
import math
import random

import pytest

from ezeos import algorithms as A
from ezeos import devices as D
from ezeos import gates as G
from ezeos import timing as T
from ezeos.backends import backend_for, rigetti_check
from ezeos.circuit import Circuit
from ezeos.simulator import circuit_unitary
from ezeos.transpile import Layout, transpile

PI = math.pi


def _strip(native, n):
    red = Circuit(n)
    for ins in native:
        if ins.is_gate:
            red.append(ins.name, ins.qubits, ins.params)
    return red


def test_novera_native_set_is_cz_only():
    nov = D.get("rigetti_novera")
    assert nov.native_gates == ("rx", "rz", "cz")
    assert "iswap" not in nov.native_gates
    assert nov.native_gates == D.get("cepheus").native_gates


def test_novera_transpile_is_exact_and_passes_the_check():
    rng = random.Random(11)
    circ = Circuit(3)
    for _ in range(12):
        a, b = rng.choice([(0, 1), (1, 0), (1, 2), (2, 1)])   # neighbours on the 3x3 grid
        circ.ry(rng.uniform(-PI, PI), a).rz(rng.uniform(-PI, PI), b).cx(a, b)
    circ.iswap(0, 1)                                   # logical iSWAP must be lowered, not passed through
    native, rep = transpile(circ, D.get("novera"), layout=Layout([0, 1, 2]))
    assert rep.swaps_inserted == 0
    names = {i.name for i in native if i.is_gate}
    assert names <= {"rx", "rz", "cz"}
    rigetti_check(native, "rigetti_novera")
    assert G.equal_up_to_phase(circuit_unitary(_strip(native, 3)), circuit_unitary(circ))


def test_rigetti_check_names_the_device_and_rejects_iswap():
    with pytest.raises(ValueError, match="not a Novera native"):
        rigetti_check(Circuit(2).iswap(0, 1), "rigetti_novera")
    with pytest.raises(ValueError, match="no Novera calibration"):
        rigetti_check(Circuit(1).rx(0.4, 0), "rigetti_novera")
    with pytest.raises(ValueError, match="not a Rigetti CZ device"):
        rigetti_check(Circuit(1), "ibm_nighthawk")


def test_novera_export_refuses_untranspiled_circuits(tmp_path):
    be = backend_for(D.get("novera"), path=str(tmp_path / "x.qasm"))
    assert be.name == "export"
    with pytest.raises(ValueError, match="not a Novera native"):
        be.run(A.bell(), shots=10)
    native, _ = transpile(A.bell(), D.get("novera"))
    res = be.run(native, shots=10)
    text = (tmp_path / "x.qasm").read_text(encoding="utf-8")
    assert res.metadata["path"].endswith("x.qasm")
    assert "cz" in text and "iswap" not in text


def test_cepheus_published_coherence():
    cep = D.get("rigetti_cepheus_1_108q")
    assert (cep.t1_us, cep.t2_us, cep.t2_kind, cep.readout_ns) == (25.0, 10.0, None, None)
    assert cep.coherence_consistent()
    assert cep in T.coherent_devices()

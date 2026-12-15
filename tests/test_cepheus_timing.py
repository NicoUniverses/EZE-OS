"""Rigetti Cepheus-1-108Q gate times, on-premises offer and the timing report / ``ezeos timing``.

Sources:
- Gate times 1q 40 ns / 2q 60 ns: Cepheus-1-108Q spec sheet, April 2026 (grok-research PR #95,
  confirmed by the EZE OS verifier on 2026-12-13).
- Rigetti press release 2026-04-07 (read 2026-12-15),
  https://www.nasdaq.com/press-release/rigetti-announces-general-availability-108-qubit-system-2026-04-07:
  "a gate speed of ~60 ns" and "Rigetti sells on-premises 9-108 qubit quantum computing systems".
"""
import math

import pytest

from ezeos import devices as D
from ezeos import timing as T
from ezeos.circuit import Circuit
from ezeos.cli import main

PI = math.pi


def _cep():
    return D.get("rigetti_cepheus_1_108q")


def test_cepheus_publishes_gate_times_and_on_prem_offer():
    dev = _cep()
    assert (dev.gate_time_1q_ns, dev.gate_time_2q_ns) == (40.0, 60.0)
    assert dev.readout_ns is None                      # readout time not published
    assert "on-premises 9-108 qubit" in dev.purchase and "Amazon Braket" in dev.purchase
    assert dev in T.timed_devices() and dev in T.coherent_devices()


def _bell_native():
    c = Circuit(2)
    c.rx(PI / 2, 0)
    c.rz(PI / 2, 1)
    c.cz(0, 1)
    c.rx(-PI / 2, 1)
    return c


def test_cepheus_schedule_with_virtual_rz():
    sched = T.schedule(_bell_native(), _cep(), virtual=("rz",))
    assert sched.duration == pytest.approx(40 + 60 + 40)
    assert sched.busy() == {0: pytest.approx(100.0), 1: pytest.approx(100.0)}
    assert sched.idle() == {0: pytest.approx(40.0), 1: pytest.approx(40.0)}
    # without the frame-change convention RZ costs a 1q slot but runs in parallel with RX on q0
    assert T.circuit_duration(_bell_native(), _cep()) == pytest.approx(140.0)


def test_cepheus_idle_relaxation_uses_published_t1_t2():
    c = Circuit(2)
    c.rx(PI, 0)
    c.rx(PI / 2, 0)
    c.rx(PI, 0)
    c.cz(0, 1)                                        # qubit 1 waits 120 ns for qubit 0
    relax = T.idle_relaxation(T.schedule(c, _cep()), _cep())
    gamma, coh = relax[1]
    assert gamma == pytest.approx(1 - math.exp(-120 / 25_000))
    assert coh == pytest.approx(math.exp(-120 / 10_000))
    assert relax[0] == (pytest.approx(0.0), pytest.approx(1.0))


def test_active_qubits_skips_untouched_and_barriers():
    c = Circuit(5)
    c.rx(PI, 3)
    c.barrier()
    c.cz(1, 3)
    assert T.active_qubits(T.schedule(c, _cep())) == [1, 3]
    assert T.active_qubits(T.schedule(Circuit(3), _cep())) == []


def test_timing_report_with_coherence():
    text = T.timing_report(_bell_native(), _cep(), virtual=("rz",))
    lines = text.splitlines()
    assert lines[0].startswith("Cepheus-1-108Q: 140.0 ns wall time, 1q 40 ns, 2q 60 ns")
    assert "virtual gates: rz" in lines[0] and "readout 0 ns" in lines[0]
    assert lines[1] == "T1 25 us, T2 10 us"
    row = lines[3].split()
    assert row[:3] == ["0", "100.0", "40.0"]
    assert float(row[3]) == pytest.approx(1 - math.exp(-40 / 25_000), abs=1e-5)
    assert float(row[4]) == pytest.approx(math.exp(-40 / 10_000), abs=1e-5)
    assert len(lines) == 5                             # header, T1/T2, columns, two qubits


def test_timing_report_without_coherence_and_readout_override():
    dev = D.get("iqm_radiance_150")                    # gate times published, T1/T2 not
    c = Circuit(2)
    c.append("prx", (0,), (PI / 2, 0.0))
    c.cz(0, 1)
    c.measure(1)
    text = T.timing_report(c, dev, readout_ns=500.0)
    assert text.splitlines()[0].startswith("IQM Radiance 150: 600.0 ns wall time")
    assert "readout 500 ns" in text and "virtual gates: none" in text
    assert text.splitlines()[-1] == "T1/T2 not published: no idle relaxation"
    assert "gamma" not in text


def test_timing_report_rejects_devices_without_gate_times():
    with pytest.raises(ValueError, match="no published gate times"):
        c = Circuit(1)
        c.append("gpi2", (0,), (0.0,))                # native on Forte, but no published duration
        T.timing_report(c, D.get("ionq_forte_enterprise"))


def test_cli_timing(capsys):
    assert main(["timing", "ghz:3", "--device", "cepheus", "--virtual", "rz"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("Cepheus-1-108Q: ") and "T1 25 us, T2 10 us" in out
    assert len(out.strip().splitlines()) == 3 + 3      # three GHZ qubits
    assert main(["timing", "ghz:3", "--device", "ionq_forte_enterprise"]) == 1
    assert "no published gate times" in capsys.readouterr().err

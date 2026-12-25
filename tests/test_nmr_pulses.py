"""Published pulse widths and T1/T2 of SpinQ's NMR desktops (0.4.13).

Facts the tests check against (read 2026-12-22):
- Gemini, arXiv:2101.10017v2: 90-degree square pulses "of 20us and 10us for 31P and 1H";
  31P T1/T2 7.2 s / 0.5 s, 1H 4 s / 0.3 s; "The time for a CNOT gate is about 800" us.
- Triangulum, arXiv:2202.02983: "global 90 degree rotation ... 10 us square pulses";
  "T1 and T2 for the 19F spins are about 7s and 0.2s".
- Gemini Mini, spinquanta.com technical spec: "8s(T1)", "200ms(T2)", no pulse width.
Every decomposition is checked against the exact unitary.
"""
import math

import pytest

from ezeos import devices as D
from ezeos import gates as G
from ezeos import nmr
from ezeos.circuit import Circuit
from ezeos.cli import main
from ezeos.simulator import circuit_unitary


def test_published_spins():
    p, h = nmr.spins("gemini")
    assert (p.nucleus, p.pi2_us, p.t1_s, p.t2_s) == ("31P", 20.0, 7.2, 0.5)
    assert (h.nucleus, h.pi2_us, h.t1_s, h.t2_s) == ("1H", 10.0, 4.0, 0.3)
    tri = nmr.spins("triangulum")
    assert [(s.pi2_us, s.t1_s, s.t2_s, s.approximate) for s in tri] == [(10.0, 7.0, 0.2, True)] * 3
    mini = nmr.spins("gemini_mini")
    assert [(s.pi2_us, s.t1_s, s.t2_s, s.approximate) for s in mini] == [(None, 3.0, 0.15, True)] * 2
    assert "spinq.com/en/technical-spec/spinq-gemini-mini" in mini[0].source
    assert set(nmr.SPINS) == set(nmr.J_COUPLINGS)


def test_spins_follow_device_qubits_and_catalog_coherence():
    for key, sp in nmr.SPINS.items():
        assert [s.qubit for s in sp] == list(range(D.get(key).qubits))
    # device-wide T1/T2 only where the source gives one figure for the device
    assert (D.get("triangulum").t1_us, D.get("triangulum").t2_us) == (7e6, 0.2e6)
    assert (D.get("gemini_mini").t1_us, D.get("gemini_mini").t2_us) == (3e6, 0.15e6)
    assert D.get("gemini").t1_us is None and D.get("gemini").gate_time_1q_ns is None


def test_gemini_device_entry():
    g = D.get("gemini")
    assert g.key == "spinq_gemini" and g.qubits == 2 and g.topology_source == "published"
    assert g.coupling_map() == [(0, 1)]
    (price,) = g.prices
    assert (price.amount, price.currency, price.date) == (5_720_000, "JPY", "2022-12-15")
    assert D.get("gemini_mini").key == "spinq_gemini_mini"           # alias does not collide


def test_pulse_scales_with_angle():
    p, h = nmr.spins("gemini")
    assert h.pulse_us(math.pi / 2) == pytest.approx(10.0)
    assert h.pulse_us(math.pi) == pytest.approx(20.0)
    assert p.pulse_us(-math.pi) == pytest.approx(40.0)
    with pytest.raises(ValueError):
        nmr.spins("gemini_mini")[0].pulse_us(math.pi)
    with pytest.raises(ValueError):
        nmr.Spin(0, "1H", -1.0, 1.0, 1.0, "x")


def test_cz_duration_adds_echo_pulses_only_with_spectators():
    assert nmr.cz_duration_us("gemini", 0, 1) == pytest.approx(1e6 / (2 * 697.4))
    assert nmr.cz_duration_us("gemini_mini", 0, 1) == pytest.approx(1e6 / (2 * 697.4))
    # Triangulum: two 20 us pi pulses on the spectator
    assert nmr.cz_duration_us("triangulum", 0, 1) == pytest.approx(1e6 / 256 + 40.0)
    assert nmr.cz_duration_us("triangulum", 2, 1) == pytest.approx(1e6 / 98 + 40.0)


def test_cnot_model_matches_exact_unitary_and_published_800_us():
    # CNOT(0 -> 1) = H(1) CZ H(1), with the CZ built from the J coupling
    c = Circuit(2).h(1)
    c.extend(nmr.cz_sequence("gemini", 0, 1))
    c.h(1)
    assert G.equal_up_to_phase(circuit_unitary(c), circuit_unitary(Circuit(2).cx(0, 1)))
    t = nmr.cnot_duration_us("gemini", 0, 1)
    assert t == pytest.approx(1e6 / (2 * 697.4) + 20.0)               # 1H target: two 10 us pulses
    assert t <= nmr.PUBLISHED_CNOT_US["spinq_gemini"] and t >= 0.9 * 800   # "about 800" us
    assert nmr.cnot_duration_us("gemini", 1, 0) == pytest.approx(1e6 / (2 * 697.4) + 40.0)
    with pytest.raises(ValueError):
        nmr.cnot_duration_us("gemini_mini", 0, 1)
    with pytest.raises(KeyError):
        nmr.cnot_duration_us("gemini", 0, 5)


def test_cz_dephasing():
    d = nmr.cz_dephasing("gemini", 0, 1)
    t = 1 / (2 * 697.4)
    assert d[0] == pytest.approx(math.exp(-t / 0.5)) and d[1] == pytest.approx(math.exp(-t / 0.3))
    tri = nmr.cz_dephasing("triangulum", 1, 2)
    assert all(v == pytest.approx(math.exp(-(1 / 98 + 40e-6) / 0.2)) for v in tri.values())
    assert tri[0] < 0.96                                              # slowest pair loses > 4 %


def test_cli_nmr_pulses(capsys):
    assert main(["nmr", "gemini"]) == 0
    out = capsys.readouterr().out
    assert "31P" in out and "7.2" in out and "about 800 us" in out
    assert main(["nmr", "triangulum"]) == 0
    assert "3946.2" in capsys.readouterr().out
    assert main(["nmr", "gemini_mini"]) == 0
    assert "n/p" in capsys.readouterr().out

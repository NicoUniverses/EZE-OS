"""J-coupling gates for SpinQ's NMR desktops (0.4.11).

Published facts the tests check against:
- SpinQ Gemini / Gemini Mini: 31P-1H, "The J coupling between the 1H and 31P nuclear spins is
  697.4 Hz" (arXiv:2101.10017v2 Fig. 4; arXiv:2310.09386 Fig. 49 covers "Gemini and Gemini Mini").
- SpinQ Triangulum: J12, J13, J23 = -128, 68, 49 Hz (arXiv:2202.02983).
Every CZ sequence is compared with the exact CZ unitary, up to global phase.
"""
import math

import pytest

from ezeos import devices as D
from ezeos import gates as G
from ezeos import nmr
from ezeos.circuit import Circuit
from ezeos.cli import main
from ezeos.simulator import circuit_unitary


def _cz(n, a, b):
    return circuit_unitary(Circuit(n).cz(a, b))


def test_published_couplings():
    (j,) = nmr.couplings("gemini_mini")
    assert (j.pair, j.hz, j.nuclei) == ((0, 1), 697.4, "31P-1H")
    assert "2310.09386" in j.source and "2101.10017" in j.source
    tri = {c.pair: c.hz for c in nmr.couplings("triangulum")}
    assert tri == {(0, 1): -128.0, (0, 2): 68.0, (1, 2): 49.0}
    assert set(nmr.nmr_devices()) == {"spinq_gemini", "spinq_gemini_mini", "spinq_triangulum"}


def test_couplings_follow_the_device_maps():
    for key in nmr.nmr_devices():
        dev = D.get(key)
        assert sorted(c.pair for c in nmr.couplings(key)) == sorted(dev.coupling_map())
        assert all(max(c.pair) < dev.qubits for c in nmr.couplings(key))


def test_gemini_mini_map_is_now_published_and_spark_still_inferred():
    mini = D.get("gemini_mini")
    assert mini.topology_source == "published" and mini.map_confirmed()
    assert "697.4" in mini.topology_ref and "2310.09386" in mini.topology_ref
    spark = D.get("spark")
    assert spark.topology_source == "inferred"
    assert "2402.07315" in spark.topology_ref and "star topology" in spark.topology_ref


def test_cz_delay_is_one_over_two_j():
    assert nmr.cz_delay_s(697.4) == pytest.approx(716.95e-6, rel=1e-4)   # below the paper's ~800 us CNOT
    assert nmr.cz_delay_s(-128.0) == nmr.cz_delay_s(128.0) == pytest.approx(1 / 256)
    for bad in (0.0, float("inf"), float("nan")):
        with pytest.raises(ValueError):
            nmr.cz_delay_s(bad)
    rows = nmr.cz_delays("triangulum")
    assert [r[0] for r in rows] == [(0, 1), (0, 2), (1, 2)]
    assert rows[2][2] == pytest.approx(1e6 / 98)


def test_free_evolution_is_rzz_of_pi_j_t():
    t = 1e-4
    u = circuit_unitary(nmr.free_evolution("gemini_mini", t))
    assert G.allclose(u, G.get("rzz").unitary([math.pi * 697.4 * t]))
    assert G.allclose(circuit_unitary(nmr.free_evolution("gemini_mini", 0.0)), G.identity(4))
    with pytest.raises(ValueError):
        nmr.free_evolution("gemini_mini", -1.0)


def test_gemini_mini_cz_matches_exact_unitary():
    seq = nmr.cz_sequence("gemini_mini", 0, 1)
    assert G.equal_up_to_phase(circuit_unitary(seq), _cz(2, 0, 1))
    assert [i.name for i in seq] == ["rzz", "rzz", "rz", "rz"]        # no spectators, no echo pulses


def test_plain_delay_without_local_z_is_not_cz():
    u = circuit_unitary(nmr.free_evolution("gemini_mini", nmr.cz_delay_s(697.4)))
    assert not G.equal_up_to_phase(u, _cz(2, 0, 1))


@pytest.mark.parametrize("pair", [(0, 1), (0, 2), (1, 2), (2, 0)])
def test_triangulum_cz_with_spin_echo_matches_exact_unitary(pair):
    a, b = pair
    seq = nmr.cz_sequence("triangulum", a, b)
    assert G.equal_up_to_phase(circuit_unitary(seq), _cz(3, a, b))
    assert sum(1 for i in seq if i.name == "x") == 2                   # echo on the spectator


def test_triangulum_without_echo_is_spoiled_by_the_spectator():
    j = nmr.coupling("triangulum", 0, 1)
    c = nmr.free_evolution("triangulum", j.cz_delay_s())
    theta = math.copysign(math.pi / 2, j.hz)
    c.rz(-theta, 0).rz(-theta, 1)
    assert not G.equal_up_to_phase(circuit_unitary(c), _cz(3, 0, 1))


def test_bad_lookups():
    with pytest.raises(KeyError):
        nmr.couplings("novera")
    with pytest.raises(KeyError):
        nmr.coupling("gemini_mini", 0, 0)
    with pytest.raises(ValueError):
        nmr.JCoupling(1, 1, 10.0, "x", "y")
    with pytest.raises(ValueError):
        nmr.JCoupling(0, 1, 0.0, "x", "y")


def test_cli_nmr(capsys):
    assert main(["nmr"]) == 0
    out = capsys.readouterr().out
    assert "Gemini Mini" in out and "697.4" in out and "716.9" in out
    assert main(["nmr", "triangulum"]) == 0
    assert "-128.0" in capsys.readouterr().out
    assert main(["nmr", "novera"]) == 1

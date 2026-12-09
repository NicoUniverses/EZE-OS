"""QuantWare D-line entries and the catalog's data-gap report.

References (read 2026-12-09):
- D-line page, https://quantware.com/product/processors/d-line: Soprano-D5 (5 qubits),
  Contralto-D21 (21), Tenor-D64 (64); "tunable transmon qubits with fixed couplers"; no price
  ("Please contact us directly for a precise quote").
- Generation D launch, https://quantware.com/news/generation-d-quantum-processors (2024-02-29):
  Soprano-D and Contralto-D reference-setup results, "average single qubit gate fidelities of
  99.9%" and "a two qubit gate fidelity of 99.7%"; "average coherence times of 60 μs" without
  naming T1 or T2; readout 97.5 % only together with the Crescendo-S J-TWPA. Confirmed by the
  Verificador on 2026-12-08 (grok-research PR #75, section 1).
"""
import math
import random

import pytest

from ezeos import devices as D
from ezeos import gates as G
from ezeos.circuit import Circuit
from ezeos.cli import main
from ezeos.kernel import expected_fidelity
from ezeos.simulator import NoiseModel, circuit_unitary
from ezeos.transpile import Layout, transpile

PI = math.pi
DLINE = "https://quantware.com/product/processors/d-line"
GEN_D = ("quantware_soprano_d5", "quantware_contralto_d21")


@pytest.mark.parametrize("key,qubits", [("quantware_soprano_d5", 5), ("quantware_contralto_d21", 21),
                                        ("quantware_tenor_d64", 64)])
def test_dline_entries_cite_the_dline_page_and_carry_no_price(key, qubits):
    dev = D.get(key)
    assert dev.qubits == qubits and dev.form == "qpu" and dev.vendor == "QuantWare"
    assert dev.source == DLINE
    assert "price on request" in dev.purchase
    assert "EUR" not in dev.purchase and "60,000" not in dev.purchase
    assert "fixed couplers" in dev.technology


@pytest.mark.parametrize("key", GEN_D)
def test_generation_d_fidelities_from_the_launch_release(key):
    dev = D.get(key)
    assert (dev.fidelity_1q, dev.fidelity_2q) == (0.999, 0.997)
    # readout 97.5 % needs the Crescendo-S amplifier; coherence 60 µs is not labelled T1 or T2
    assert dev.fidelity_readout is None
    assert (dev.t1_us, dev.t2_us, dev.t2_kind) == (None, None, None)
    assert dev.unpublished_fidelities() == ["fidelity_readout"]
    assert dev.planning_fidelities() == pytest.approx((0.999, 0.997, 0.98))


def test_tenor_has_no_published_figure():
    dev = D.get("tenor")
    assert dev.missing_data() == list(D.PUBLISHED_FIELDS)
    assert dev.data_coverage() == 0.0
    assert dev.planning_fidelities() == pytest.approx((0.999, 0.99, 0.98))


def test_soprano_noise_model_and_expected_fidelity():
    dev = D.get("soprano")
    nm = NoiseModel.from_device(dev)
    assert (nm.p1, nm.p2, nm.readout) == pytest.approx((0.001, 0.003, 0.02))
    c = Circuit(2).h(0).cx(0, 1)
    native, _ = transpile(c, dev, layout=Layout([0, 1]))
    n1 = sum(1 for i in native if len(i.qubits) == 1)
    n2 = sum(1 for i in native if len(i.qubits) == 2)
    assert n2 == 1
    want = 0.999 ** n1 * 0.997 ** n2 * 0.98 ** native.num_qubits   # readout on every device qubit
    assert expected_fidelity(native, dev) == pytest.approx(want)


# pairs that are couplers under the identity layout: Soprano's star centre is qubit 0
PAIRS = {"quantware_soprano_d5": [(0, 1), (0, 2)], "quantware_contralto_d21": [(0, 1), (1, 2)],
         "quantware_tenor_d64": [(0, 1), (1, 2)]}


@pytest.mark.parametrize("key,seed", [("quantware_soprano_d5", 41), ("quantware_contralto_d21", 42),
                                      ("quantware_tenor_d64", 43)])
def test_dline_transpile_preserves_exact_unitary(key, seed):
    rng = random.Random(seed)
    circ = Circuit(3)
    for _ in range(4):
        a, b = rng.choice(PAIRS[key])
        if rng.random() < 0.5:
            a, b = b, a
        circ.u(rng.uniform(-PI, PI), rng.uniform(-PI, PI), rng.uniform(-PI, PI), a)
        circ.cx(a, b)
        circ.ryy(rng.uniform(-PI, PI), a, b)
    dev = D.get(key)
    native, rep = transpile(circ, dev, layout=Layout([0, 1, 2]))
    assert rep.swaps_inserted == 0
    assert {i.name for i in native} <= set(dev.native_gates)
    for ins in native:
        if len(ins.qubits) == 2:
            assert dev.is_connected(*ins.qubits)
    red = Circuit(3)
    for ins in native:
        red.append(ins.name, ins.qubits, ins.params)
    assert G.equal_up_to_phase(circuit_unitary(red), circuit_unitary(circ))


# --- data-gap report ------------------------------------------------------

def test_published_fields_are_optional_device_fields():
    dev = D.get("ezeos_sim")
    for name in D.PUBLISHED_FIELDS:
        assert hasattr(dev, name)
    assert set(D.PLANNING_FIDELITY) <= set(D.PUBLISHED_FIELDS)


def test_missing_data_and_coverage():
    heron = D.get("ibm_heron_r3")
    assert heron.missing_data() == [] and heron.data_coverage() == 1.0
    sop = D.get("soprano")
    assert sop.missing_data() == ["fidelity_readout", "gate_time_1q_ns", "gate_time_2q_ns",
                                  "t1_us", "t2_us", "readout_ns"]
    assert sop.data_coverage() == pytest.approx(2 / 8)
    for dev in D.unique():
        assert 0.0 <= dev.data_coverage() <= 1.0
        assert set(dev.unpublished_fidelities()) <= set(dev.missing_data())


def test_data_gaps_filters_vendor_and_skips_annealers():
    keys = [d.key for d, _ in D.data_gaps("quantware")]
    assert keys == ["quantware_soprano_d5", "quantware_contralto_d21", "quantware_tenor_d64"]
    assert all(d.gate_model for d, _ in D.data_gaps())
    assert "dwave_advantage2" not in [d.key for d, _ in D.data_gaps()]
    assert "dwave_advantage2" in [d.key for d, _ in D.data_gaps(gate_model_only=False)]
    assert D.data_gaps("no such vendor") == []


def test_missing_by_field():
    gaps = D.missing_by_field("QuantWare")
    assert list(gaps) == list(D.PUBLISHED_FIELDS)
    assert gaps["fidelity_2q"] == ["quantware_tenor_d64"]
    assert gaps["t1_us"] == ["quantware_soprano_d5", "quantware_contralto_d21", "quantware_tenor_d64"]
    assert "ibm_heron_r3" not in sum(D.missing_by_field().values(), [])


def test_gaps_table_marks_published_and_missing():
    lines = D.gaps_table("quantware").splitlines()
    assert lines[0].split() == ["KEY", "1Q", "2Q", "RO", "T_1Q", "T_2Q", "T1", "T2", "T_RO", "COVERAGE"]
    assert lines[1].split() == ["quantware_soprano_d5", "y", "y"] + ["-"] * 6 + ["25%"]
    assert lines[3].split() == ["quantware_tenor_d64"] + ["-"] * 8 + ["0%"]
    with pytest.raises(KeyError):
        D.gaps_table("no such vendor")


def test_cli_gaps(capsys):
    assert main(["gaps", "--vendor", "ibm"]) == 0
    out = capsys.readouterr().out
    assert "ibm_heron_r3" in out and "100%" in out and "quantware" not in out
    assert main(["gaps", "--vendor", "no such vendor"]) == 1
    assert "no gate-model device" in capsys.readouterr().err

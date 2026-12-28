"""``ezeos.calibration`` and the IBM Heron r2 / r3 calibration figures in the catalog.

Source: qiskit-ibm-runtime 0.52.1 (PyPI), fake_provider/backends/<name>/props_<name>.json,
read 2026-12-07. ibm_kingston (Heron r2) calibrated 2026-04-15; ibm_boston (Heron r3)
2026-04-17. ibm_boston, ibm_pittsburgh and ibm_aachen report processor_type Heron revision 3
and the same 176-coupler map as ibm_fez (research by Grok, grok-research PR #66).
"""
import pytest

from ezeos import calibration as C
from ezeos import devices as D
from ezeos import timing as T
from ezeos.circuit import Circuit

PROPS = {
    "backend_name": "fake_three", "last_update_date": "2026-04-17T12:00:00+02:00",
    "qubits": [
        [{"name": "T1", "value": 300.0, "unit": "us"}, {"name": "T2", "value": 0.2, "unit": "ms"},
         {"name": "readout_error", "value": 0.01, "unit": ""},
         {"name": "readout_length", "value": 2.0, "unit": "us"}],
        [{"name": "T1", "value": 100000.0, "unit": "ns"}, {"name": "T2", "value": 150.0, "unit": "us"},
         {"name": "readout_error", "value": 0.03, "unit": ""},
         {"name": "readout_length", "value": 2400.0, "unit": "ns"}],
        [{"name": "T2", "value": 50.0, "unit": "us"}, {"name": "frequency", "value": 4.9, "unit": "GHz"}],
    ],
    "gates": [
        {"gate": "sx", "qubits": [0], "parameters": [{"name": "gate_error", "value": 2e-4, "unit": ""},
                                                      {"name": "gate_length", "value": 32, "unit": "ns"}]},
        {"gate": "sx", "qubits": [1], "parameters": [{"name": "gate_error", "value": 4e-4, "unit": ""},
                                                      {"name": "gate_length", "value": 32, "unit": "ns"}]},
        {"gate": "cz", "qubits": [0, 1], "parameters": [{"name": "gate_error", "value": 3e-3, "unit": ""},
                                                         {"name": "gate_length", "value": 0.068, "unit": "us"}]},
    ],
}


def test_parse_converts_units_and_keeps_gaps():
    cal = C.from_properties(PROPS)
    assert (cal.backend, cal.date[:10]) == ("fake_three", "2026-04-17")
    assert cal.t1_us == {0: 300.0, 1: pytest.approx(100.0)}            # qubit 2 has no T1
    assert cal.t2_us == {0: pytest.approx(200.0), 1: 150.0, 2: 50.0}
    assert cal.readout_ns == {0: 2000.0, 1: 2400.0}
    assert cal.gate_error[("cz", (0, 1))] == 3e-3
    assert cal.gate_ns[("cz", (0, 1))] == pytest.approx(68.0)


def test_medians_and_missing_gate():
    m = C.from_properties(PROPS).medians()
    assert m["t1_us"] == pytest.approx(200.0) and m["t2_us"] == pytest.approx(150.0)
    assert m["readout_error"] == pytest.approx(0.02) and m["readout_ns"] == 2200.0
    assert m["error_1q"] == pytest.approx(3e-4) and m["error_2q"] == 3e-3
    assert (m["gate_1q_ns"], m["gate_2q_ns"]) == (32.0, pytest.approx(68.0))
    assert C.from_properties(PROPS).medians(gate_2q="ecr")["error_2q"] is None


def test_unknown_unit_is_rejected():
    bad = {"qubits": [[{"name": "T1", "value": 1.0, "unit": "fortnights"}]]}
    with pytest.raises(ValueError, match="fortnights"):
        C.from_properties(bad)


def test_apply_overrides_only_fields_with_data():
    base = D.get("ibm_nighthawk")
    dev = C.apply(base, C.from_properties(PROPS))
    assert (dev.fidelity_1q, dev.fidelity_2q, dev.fidelity_readout) == pytest.approx((0.9997, 0.997, 0.98))
    assert (dev.t1_us, dev.t2_us, dev.readout_ns) == (pytest.approx(200.0), pytest.approx(150.0), 2200.0)
    assert dev.coherence_consistent() and dev.key == base.key
    empty = C.apply(base, C.from_properties({"qubits": [], "gates": []}))
    assert empty == base


def test_load_reads_a_saved_file(tmp_path):
    import json
    path = tmp_path / "props_fake_three.json"
    path.write_text(json.dumps(PROPS), encoding="utf-8")
    assert C.load(str(path)) == C.from_properties(PROPS)


def test_heron_r3_shares_the_r2_map_and_natives():
    r2, r3 = D.get("heron"), D.get("heron_r3")
    assert r3 is D.get("ibm_boston") and r3.form == "cloud" and r3.qubits == 156
    assert r3.coupling_map() == r2.coupling_map() == D.heron_r2()
    assert r3.native_gates == r2.native_gates == ("rz", "sx", "x", "cz")


def test_heron_calibration_figures():
    r2, r3 = D.get("ibm_system_two_heron"), D.get("ibm_heron_r3")
    assert (r2.fidelity_1q, r2.fidelity_2q, r2.fidelity_readout) == pytest.approx((0.99976, 0.99817, 0.99048))
    assert (r2.t1_us, r2.t2_us, r2.readout_ns) == (283.0, 144.0, 2280.0)
    assert (r3.fidelity_1q, r3.fidelity_2q, r3.fidelity_readout) == pytest.approx((0.99986, 0.99873, 0.99487))
    assert (r3.t1_us, r3.t2_us, r3.readout_ns) == (292.0, 353.0, 2200.0)
    # r3 is the performance revision: better on every published median
    assert r3.fidelity_2q > r2.fidelity_2q and r3.t2_us > r2.t2_us
    c = Circuit(2).append("sx", [0]).cz(0, 1).measure_all()
    assert T.circuit_duration(c, r3) == pytest.approx(32.0 + 68.0 + 2200.0)


@pytest.mark.parametrize("name,key", [("kingston", "ibm_system_two_heron"), ("boston", "ibm_heron_r3"),
                                      ("miami", "ibm_nighthawk")])
def test_catalog_matches_qiskit_snapshot_when_installed(name, key):
    fake = pytest.importorskip("qiskit_ibm_runtime.fake_provider")
    import os
    path = os.path.join(os.path.dirname(fake.__file__), "backends", name, f"props_{name}.json")
    expected = C.apply(D.get(key), C.load(path))
    dev = D.get(key)
    for f in ("fidelity_1q", "fidelity_2q", "fidelity_readout"):
        assert getattr(dev, f) == pytest.approx(getattr(expected, f), abs=1e-5), f
    for f in ("t1_us", "t2_us"):
        assert getattr(dev, f) == pytest.approx(getattr(expected, f), abs=0.5), f
    assert (dev.readout_ns, dev.gate_time_1q_ns, dev.gate_time_2q_ns) == (
        expected.readout_ns, expected.gate_time_1q_ns, expected.gate_time_2q_ns)
    assert dev.readout_flips() == expected.readout_flips()


# --- couplers, failed couplers and IBM Nighthawk (ibm_miami) -----------------------------
# props_miami.json in qiskit-ibm-runtime 0.52.1 (read 2026-12-17): ibm_miami calibrated 2026-04-17,
# 120 qubits, CZ listed in both directions on the 218 couplers of conf_miami.json, seven of them
# with gate_error 1: 21-31, 66-67, 68-78, 74-84, 91-101, 93-103 and 111-112.

def _square_props(failed=((0, 1),), asym=None):
    """2x2 lattice (couplers 0-1, 0-2, 1-3, 2-3), CZ listed in both directions."""
    gates = []
    for a, b in D.grid(2, 2):
        for pair in ((a, b), (b, a)):
            err = 1.0 if (a, b) in failed else 2e-3
            if asym and pair == asym[0]:
                err = asym[1]
            gates.append({"gate": "cz", "qubits": list(pair),
                          "parameters": [{"name": "gate_error", "value": err, "unit": ""}]})
    qubits = [[{"name": "T1", "value": t1, "unit": "us"}, {"name": "T2", "value": t1 / 2, "unit": "us"},
               {"name": "readout_error", "value": ro, "unit": ""}]
              for t1, ro in ((100.0, 0.02), (40.0, 0.01), (300.0, 0.15), (200.0, 0.02))]
    return {"backend_name": "fake_square", "last_update_date": "2026-04-17", "qubits": qubits, "gates": gates}


def _square_device():
    import dataclasses
    return dataclasses.replace(D.get("ibm_nighthawk"), key="square", qubits=4, topology=lambda: D.grid(2, 2))


def test_couplers_merge_directions_keeping_the_worse_side():
    cal = C.from_properties(_square_props(failed=(), asym=((2, 3), 5e-3)))
    pairs = cal.couplers()
    assert sorted(pairs) == [(0, 1), (0, 2), (1, 3), (2, 3)]
    assert pairs[(2, 3)] == 5e-3 and pairs[(0, 1)] == 2e-3
    assert cal.couplers("ecr") == {} and cal.failed_couplers() == []


def test_failed_couplers_and_worst_qubits():
    cal = C.from_properties(_square_props())
    assert cal.failed_couplers() == [(0, 1)]
    assert cal.worst_qubits(2) == [(2, 0.15), (0, 0.02)]          # tie 0/3 broken by qubit number
    assert cal.worst_qubits(1, by="t1_us") == [(1, 40.0)]
    assert cal.worst_qubits(0) == []
    with pytest.raises(ValueError, match="frequency"):
        cal.worst_qubits(by="frequency")


def test_working_device_drops_failed_couplers_and_routes_exactly():
    from ezeos import gates as G
    from ezeos.simulator import circuit_unitary
    from ezeos.transpile import Layout, transpile
    dev = _square_device()
    work = C.working_device(dev, C.from_properties(_square_props()))
    assert work.coupling_map() == [(0, 2), (1, 3), (2, 3)] and dev.coupling_map() == D.grid(2, 2)
    assert C.working_device(dev, C.from_properties(_square_props(failed=()))) is dev
    circ = Circuit(4).u(0.3, -1.1, 0.7, 0).h(1).cz(0, 1).rzz(0.9, 0, 1).cx(1, 0)
    native, rep = transpile(circ, work, layout=Layout([0, 1, 2, 3]))
    assert rep.swaps_inserted > 0
    red = Circuit(4)
    for ins in native:
        assert ins.name != "cz" or work.is_connected(*ins.qubits)
        red.append(ins.name, ins.qubits, ins.params)
    # undo the routing permutation, then the unitary must equal the logical one exactly
    where = list(rep.final_layout)                    # logical q sits on physical where[q]
    for q in range(4):
        p = where[q]
        if p != q:
            red.swap(p, q)
            other = where.index(q)
            where[q], where[other] = q, p
    assert G.equal_up_to_phase(circuit_unitary(red), circuit_unitary(circ))


def test_working_device_rejects_a_foreign_snapshot():
    props = _square_props()
    props["gates"].append({"gate": "cz", "qubits": [0, 3],
                           "parameters": [{"name": "gate_error", "value": 2e-3, "unit": ""}]})
    with pytest.raises(ValueError, match="0, 3"):
        C.working_device(_square_device(), C.from_properties(props))


def test_report_and_cli(tmp_path, capsys):
    import json
    from ezeos.cli import main
    text = C.report(C.from_properties(_square_props()))
    assert text.splitlines()[:2] == ["fake_square calibration of 2026-04-17", "qubits: 4, couplers: 4"]
    assert "failed couplers: 0-1" in text and "worst readout: q2 0.15" in text
    assert "median sx error         -" in text                    # no SX data: a dash, not a default
    path = tmp_path / "props_square.json"
    path.write_text(json.dumps(_square_props()), encoding="utf-8")
    assert main(["calibration", str(path)]) == 0
    assert "failed couplers: 0-1" in capsys.readouterr().out
    # a 2x2 snapshot is not a Nighthawk calibration: 0-2 is no Nighthawk coupler (rows of 10)
    assert main(["calibration", str(path), "--device", "nighthawk"]) == 1


def test_nighthawk_calibration_figures():
    dev = D.get("ibm_nighthawk")
    assert (dev.fidelity_1q, dev.fidelity_2q, dev.fidelity_readout) == pytest.approx((0.9998, 0.99702, 0.98212))
    assert (dev.t1_us, dev.t2_us, dev.readout_ns) == (330.0, 242.0, 2400.0)
    assert (dev.gate_time_1q_ns, dev.gate_time_2q_ns) == (32.0, 138.0)
    assert dev.coherence_consistent() and "props_miami.json" in dev.notes
    # CZ takes 138 ns on Nighthawk against 68 ns on Heron r2/r3
    c = Circuit(2).append("sx", [0]).cz(0, 1).measure_all()
    assert T.circuit_duration(c, dev) == pytest.approx(32.0 + 138.0 + 2400.0)


def test_nighthawk_snapshot_when_installed():
    fake = pytest.importorskip("qiskit_ibm_runtime.fake_provider")
    import os
    path = os.path.join(os.path.dirname(fake.__file__), "backends", "miami", "props_miami.json")
    cal = C.load(path)
    assert cal.failed_couplers() == [(21, 31), (66, 67), (68, 78), (74, 84), (91, 101), (93, 103), (111, 112)]
    work = C.working_device(D.get("ibm_nighthawk"), cal)
    assert len(work.coupling_map()) == 211 and len(work.components()) == 1

"""IonQ Tempo in the catalog, and devices whose vendor publishes no native gate set.

References (read 2026-12-10):
- IonQ Tempo page, https://www.ionq.com/quantum-systems/tempo: "Target qubits" 100 (physical),
  "Target fidelity" 99.9 %, designed to target #AQ 64; no native gates, connectivity or price.
- IonQ release, 2026-12-07 (Notch Compute, Utah): "an on-premises IonQ Tempo quantum computer",
  "100 physical qubits with all-to-all connectivity", installation "expected in the second half
  of 2027", no price.
- arXiv:2609.28657v3 (2026-12-01), ibm_phoenix (Nighthawk r2): "The native gate set consists of the
  two-qubit CZ gate together with one-qubit gates SX, X and RZ(θ)"; medians CZ ~1.5e-3, SX ~2.1e-4,
  readout ~6.5e-3 "at the time of our runs".
"""
import pytest

from ezeos import algorithms as A
from ezeos import devices as D
from ezeos.circuit import Circuit
from ezeos.kernel import Job, Kernel, ResourceManager
from ezeos.timing import schedule
from ezeos.transpile import to_native, transpile


def test_tempo_catalog_entry():
    dev = D.get("ionq_tempo")
    assert D.get("tempo") is dev
    assert D.get("ionq") is D.get("ionq_forte_enterprise")   # the vendor alias is unchanged
    assert dev.vendor == "IonQ" and dev.form == "system" and dev.qubits == 100
    assert dev.gate_model and "trapped ion" in dev.technology
    assert dev.source == "https://www.ionq.com/quantum-systems/tempo"
    assert "no public price" in dev.purchase and "second half of 2027" in dev.purchase
    assert "target" in dev.notes


def test_tempo_targets_are_not_stored_as_fidelities():
    dev = D.get("ionq_tempo")
    assert dev.unpublished_fidelities() == ["fidelity_1q", "fidelity_2q", "fidelity_readout"]
    assert dev.planning_fidelities() == (0.999, 0.99, 0.98)   # not IonQ's 99.9 % target
    assert dev.missing_data() == list(D.PUBLISHED_FIELDS)
    assert dev.data_coverage() == 0.0
    assert ("ionq_tempo", ["fidelity_1q", "fidelity_2q", "fidelity_readout"]) in [
        (d.key, d.unpublished_fidelities()) for d in D.unique()]


def test_tempo_is_all_to_all():
    dev = D.get("ionq_tempo")
    edges = dev.coupling_map()
    assert len(edges) == 100 * 99 // 2
    assert dev.is_connected(0, 99) and dev.is_connected(57, 3)
    assert all(len(nb) == 99 for nb in dev.neighbors().values())


def test_natives_published():
    assert not D.get("ionq_tempo").natives_published()
    assert D.get("ionq_tempo").native_gates == ()
    for key in ("ionq_forte_enterprise", "ibm_nighthawk", "iqm_halocene_150", "quantinuum_helios"):
        assert D.get(key).natives_published()
    gate_devices = [d for d in D.unique() if d.gate_model]
    assert [d.key for d in gate_devices if not d.natives_published()] == ["ionq_tempo"]


def test_no_synthesis_without_a_published_native_set():
    dev = D.get("ionq_tempo")
    with pytest.raises(ValueError, match="no native gate set"):
        to_native(A.bell(), dev)
    with pytest.raises(ValueError, match="no native gate set"):
        transpile(A.bell(), dev)
    with pytest.raises(ValueError, match="transpile first"):
        schedule(Circuit(2).h(0), dev)


def test_resource_manager_skips_devices_without_natives():
    rm = ResourceManager()
    assert "ionq_tempo" not in {d.key for d in rm.devices}
    wide = Circuit(99).h(0).cx(0, 98)          # only Tempo-sized devices would be skipped
    assert all(d.key != "ionq_tempo" for d in rm.candidates(Job(wide)))


def test_kernel_reports_a_job_pinned_to_tempo_as_failed():
    k = Kernel()
    jid = k.submit(Job(A.bell(), device="ionq_tempo"))
    k.run_all()
    job = k.jobs[jid]
    assert job.state.value == "failed" and "no native gate set" in job.error


def test_nighthawk_natives_and_fidelities_cite_ibm():
    dev = D.get("ibm_nighthawk")
    assert dev.native_gates == ("rz", "sx", "x", "cz")
    # since 0.4.7 IBM's own conf_miami.json replaces the third-party paper of 0.4.1
    assert "conf_miami.json" in dev.notes and "0.52.1" in dev.notes
    assert "assumed" not in dev.notes
    # since 0.4.8 the fidelities are medians of IBM's own ibm_miami calibration, not a third party
    assert "props_miami.json" in dev.notes and dev.unpublished_fidelities() == []

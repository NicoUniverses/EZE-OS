"""Where each coupling map comes from: Device.topology_source (0.4.9).

The published facts the maps are checked against (all read 2026-12-18 unless noted):
- Rigetti Novera product doc: "3x3 square array of tunable transmons", a tunable coupler
  "between each adjacent pair of qubits" -> 12 couplers.
- IQM Spark page: "5 qubits, 4 couplers" (the star shape itself is an inference).
- Quantinuum Helios Product Data Sheet v1.2 (2026-06-09): "Connectivity All-to-all".
- SpinQ, arXiv:2202.02983: couplings J12, J13 and J23 between the three qubits of Triangulum.
"""
import dataclasses

import pytest

from ezeos import devices as D
from ezeos.cli import main


def test_every_catalog_device_says_where_its_map_comes_from():
    for d in D.unique():
        assert d.topology_source in D.TOPOLOGY_SOURCES, d.key
        assert d.topology_ref, d.key


def test_maps_by_source_partitions_the_catalog():
    groups = D.maps_by_source()
    assert set(groups) == set(D.TOPOLOGY_SOURCES)
    keys = [k for ks in groups.values() for k in ks]
    assert sorted(keys) == sorted(d.key for d in D.unique())
    assert groups["inferred"] == ["iqm_spark", "iqm_radiance_20", "iqm_radiance_54", "spinq_gemini_mini"]
    assert set(groups["assumed"]) == {"quantware_soprano_d5", "quantware_contralto_d21", "quantware_tenor_d64",
                                      "iqm_radiance_150", "iqm_halocene_150"}
    assert groups["none"] == ["dwave_advantage2", "pasqal_orion"]
    assert groups["defined"] == ["ezeos_sim"]


def test_none_means_no_map_and_every_other_source_has_one():
    for d in D.unique():
        if d.topology_source == "none":
            assert not d.gate_model and d.coupling_map() == []
        else:
            assert d.coupling_map(), d.key


def test_map_confirmed_only_for_vendor_or_simulator_maps():
    assert D.get("nighthawk").map_confirmed()
    assert D.get("ezeos_sim").map_confirmed()
    assert not D.get("radiance_20").map_confirmed()
    assert not D.get("halocene").map_confirmed()
    assert not D.get("dwave").map_confirmed()


def test_published_maps_match_the_cited_facts():
    novera = D.get("novera")
    assert novera.topology_source == "published"
    assert sorted(novera.coupling_map()) == sorted(D.grid(3, 3)) and len(novera.coupling_map()) == 12
    spark = D.get("spark")
    assert len(spark.coupling_map()) == 4                      # "5 qubits, 4 couplers"
    helios = D.get("helios")
    assert len(helios.coupling_map()) == 98 * 97 // 2          # all-to-all
    assert sorted(D.get("triangulum").coupling_map()) == [(0, 1), (0, 2), (1, 2)]


def test_bad_topology_source_is_rejected_and_blank_allowed_outside_catalog():
    nov = D.get("novera")
    with pytest.raises(ValueError):
        dataclasses.replace(nov, topology_source="vendor")
    adhoc = dataclasses.replace(nov, key="adhoc", topology_source="", topology_ref="")
    assert not adhoc.map_confirmed()


def test_topology_table_filters_and_rejects_unknown_source():
    full = D.topology_table()
    assert full.splitlines()[0].split() == ["KEY", "MAP", "COUPLERS", "LARGEST", "REGION"]
    rows = {r.split()[0]: r.split()[1:] for r in full.splitlines()[1:]}
    assert rows["rigetti_cepheus_1_108q"] == ["published", "193", "107"]   # qubit 8 isolated
    assert rows["dwave_advantage2"] == ["none", "-", "-"]
    inferred = D.topology_table("inferred").splitlines()[1:]
    assert [r.split()[0] for r in inferred] == ["iqm_spark", "iqm_radiance_20", "iqm_radiance_54",
                                                "spinq_gemini_mini"]
    with pytest.raises(KeyError):
        D.topology_table("vendor")


def test_cli_maps_and_info(capsys):
    assert main(["maps", "--source", "assumed"]) == 0
    out = capsys.readouterr().out
    assert "iqm_halocene_150" in out and "rigetti_novera" not in out
    assert "assumed: an EZE OS choice" in out
    assert main(["info", "radiance_54"]) == 0
    out = capsys.readouterr().out
    assert "coupling map: inferred - map of IQM Aphrodite" in out

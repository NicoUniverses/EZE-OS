"""Published system benchmarks (``Benchmark``) for IQM Radiance 20, 54 and 150.

Source: IQM Radiance product page, https://iqm.tech/products/iqm-radiance/ (modified 2026-06-18,
read 2026-12-14). Radiance 20 FAQ: max CZ 99.8 %, QV 2^5 = 32, CLOPS 2600, 20-qubit GHZ, Q-score 11.
Radiance 54 "Benchmarking results": 30-qubit GHZ, "Quantum volume of 64", "CLOPS ... of 2550",
"Q-score of 24", maximum two-qubit fidelity "up to 99.85%" (also verified in grok-research PR #94
section 3). Radiance 150 "Typical": GHZ 20, QV >= 32, Q-score >= 15, CLOPS_v >= 2600.
"""
import dataclasses

import pytest

from ezeos import devices as D
from ezeos.cli import main


def _bench(**kw):
    base = dict(metric="clops", value=100.0, basis="measured", as_of="2026-01-01", source="https://e")
    base.update(kw)
    return D.Benchmark(**base)


def test_benchmark_validates_its_fields():
    for bad in ({"metric": "speed"}, {"basis": "estimated"}, {"value": 0}, {"value": -3},
                {"metric": "fidelity_2q_max", "value": 1.2}, {"metric": "quantum_volume", "value": 48},
                {"metric": "quantum_volume", "value": 1}, {"metric": "quantum_volume", "value": 32.5},
                {"as_of": "2026-00-10"}):
        with pytest.raises(ValueError):
            _bench(**bad)


def test_quantum_volume_width_is_the_exponent():
    assert _bench(metric="quantum_volume", value=64).qv_width() == 6
    assert _bench(metric="quantum_volume", value=2).qv_width() == 1
    assert _bench(metric="clops", value=64).qv_width() is None


def test_benchmark_label():
    assert _bench(metric="quantum_volume", value=32, at_least=True, basis="typical").label() == \
        ">= 32 (typical, 2026-01-01)"
    assert _bench(metric="fidelity_2q_max", value=0.9985).label() == "99.85 % (measured, 2026-01-01)"


def test_radiance_54_benchmarks_match_iqm():
    d = D.get("iqm_radiance_54")
    got = {b.metric: b.value for b in d.benchmarks}
    assert got == {"quantum_volume": 64, "clops": 2550, "q_score": 24, "ghz_qubits": 30,
                   "fidelity_2q_max": 0.9985}
    assert {b.basis for b in d.benchmarks} == {"measured"}
    assert not any(b.at_least for b in d.benchmarks)
    assert d.benchmark("quantum_volume").qv_width() == 6
    # the median stays the fidelity field; the best pair is only a benchmark
    assert d.fidelity_2q == 0.995
    assert d.benchmark("clops_v") is None


def test_radiance_20_benchmarks_match_the_faq():
    d = D.get("iqm_radiance_20")
    got = {b.metric: b.value for b in d.benchmarks}
    assert got == {"quantum_volume": 32, "clops": 2600, "q_score": 11, "ghz_qubits": 20,
                   "fidelity_2q_max": 0.998}
    # GHZ across all 20 qubits; QV 2^5 uses 5 of them
    assert d.benchmark("ghz_qubits").value == d.qubits
    assert d.benchmark("quantum_volume").qv_width() == 5


def test_radiance_150_benchmarks_are_typical_spec_values():
    d = D.get("iqm_radiance_150")
    assert {b.basis for b in d.benchmarks} == {"typical"}
    lower_bounds = {b.metric: b.value for b in d.benchmarks if b.at_least}
    assert lower_bounds == {"quantum_volume": 32, "q_score": 15, "clops_v": 2600}
    assert not d.benchmark("ghz_qubits").at_least and d.benchmark("ghz_qubits").value == 20
    assert d.benchmark("clops") is None   # IQM gives CLOPS_v for the 150, not CLOPS


def test_benchmark_lookup_rejects_unknown_metric():
    with pytest.raises(KeyError):
        D.get("iqm_radiance_54").benchmark("speed")


def test_every_catalog_benchmark_is_consistent_and_sourced():
    with_bench = [d for d in D.unique() if d.benchmarks]
    assert {d.key for d in with_bench} == {"iqm_radiance_20", "iqm_radiance_54", "iqm_radiance_150",
                                          "ibm_nighthawk_r2"}
    for d in D.unique():
        assert d.benchmark_problems() == [], d.key
        for b in d.benchmarks:
            assert b.source.startswith("https://")


def test_benchmark_problems_catch_inconsistent_entries():
    base = D.get("iqm_radiance_20")
    bad = dataclasses.replace(base, benchmarks=(
        _bench(metric="quantum_volume", value=2 ** 21),
        _bench(metric="q_score", value=25),
        _bench(metric="ghz_qubits", value=21),
        _bench(metric="fidelity_2q_max", value=0.99),
        _bench(metric="clops", value=1), _bench(metric="clops", value=2),
    ))
    problems = bad.benchmark_problems()
    assert problems[0] == "clops listed twice"
    assert any("needs 21 qubits, device has 20" in p for p in problems)
    assert any(p.startswith("q_score 25 exceeds") for p in problems)
    assert any(p.startswith("ghz_qubits 21 exceeds") for p in problems)
    assert "fidelity_2q_max is below the median fidelity_2q" in problems
    assert len(problems) == 5


def test_benchmark_table_and_cli(capsys):
    lines = D.benchmark_table().splitlines()
    assert lines[0].split() == ["KEY", "METRIC", "VALUE", "BASIS", "AS", "OF"]
    assert len(lines) == 1 + 3 + 5 + 5 + 4
    assert any(ln.split()[:3] == ["ibm_nighthawk_r2", "eplg", "0.002644"] for ln in lines)
    assert any(ln.split()[:3] == ["iqm_radiance_54", "quantum_volume", "64"] for ln in lines)
    assert any(ln.split()[:4] == ["iqm_radiance_150", "quantum_volume", ">=", "32"] for ln in lines)
    assert main(["benchmarks"]) == 0
    out = capsys.readouterr().out
    assert "99.85 %" in out and "q_score: Q-score" in out

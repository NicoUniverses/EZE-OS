"""Published T1/T2/readout fields on Device, IQM Spark gate times and ``timing.idle_relaxation``.

Sources (read 2026-12-03):
- Rigetti Novera, https://rigetti.com/novera: median T1 32 µs, T2 26 µs (kind not stated);
  median fidelity single-qubit 99.9 %, two-qubit 99.6 %.
- IonQ Forte Enterprise, https://ionq.com/quantum-systems/forte-enterprise: 1Q error 0.02 %,
  2Q error 0.4 %, SPAM error 0.5 %, "T1 & T2: 10-100s, ~1s".
- IQM Spark, https://iqm.tech/products/iqm-spark/: typical 1q >= 99.9 %, CZ >= 99.0 %,
  readout >= 97 %, 1q <= 20 ns, CZ <= 60 ns.
"""
import dataclasses
import math

import pytest

from ezeos import devices as D
from ezeos import timing as T
from ezeos.circuit import Circuit


def test_every_published_t2_respects_the_t1_bound():
    for d in D.unique():
        assert d.coherence_consistent(), d.key
        if d.t2_kind is not None:
            assert d.t2_kind in ("echo", "ramsey"), d.key
        for v in (d.t1_us, d.t2_us, d.readout_ns):
            assert v is None or v > 0, d.key


def test_coherence_bound_rejects_unphysical_values():
    nov = D.get("rigetti_novera")
    assert not dataclasses.replace(nov, t1_us=10.0, t2_us=20.5).coherence_consistent()
    assert dataclasses.replace(nov, t1_us=10.0, t2_us=20.0).coherence_consistent()
    assert dataclasses.replace(nov, t2_us=None).coherence_consistent()   # unpublished: nothing to check
    assert not dataclasses.replace(nov, t2_us=None).has_coherence()


def test_novera_published_figures():
    nov = D.get("novera")
    assert (nov.t1_us, nov.t2_us, nov.t2_kind) == (32.0, 26.0, None)
    assert (nov.fidelity_1q, nov.fidelity_2q) == pytest.approx((0.999, 0.996))
    assert nov.source == "https://rigetti.com/novera"


def test_ionq_forte_published_figures():
    ion = D.get("ionq_forte_enterprise")
    assert (ion.fidelity_1q, ion.fidelity_2q, ion.fidelity_readout) == pytest.approx((0.9998, 0.996, 0.995))
    assert ion.t1_us == 10e6 and ion.t2_us == 1e6       # 10 s (low end of 10-100 s) and ~1 s
    assert ion.source == "https://ionq.com/quantum-systems/forte-enterprise"


def test_unpublished_coherence_stays_none():
    for key in ("iqm_radiance_150", "iqm_spark", "quantinuum_helios"):
        d = D.get(key)
        assert d.t1_us is None and d.t2_us is None and d.readout_ns is None, key
    keys = {d.key for d in T.coherent_devices()}
    assert keys == {"rigetti_novera", "rigetti_cepheus_1_108q", "ionq_forte_enterprise", "aqt_marmot",
                    "ibm_system_two_heron", "ibm_heron_r3", "ibm_nighthawk", "ibm_nighthawk_r2",
                    "spinq_triangulum", "spinq_gemini_mini"}  # NMR T1/T2 published (0.4.13)


def test_spark_gate_times_and_fidelities():
    sp = D.get("spark")
    assert (sp.gate_time_1q_ns, sp.gate_time_2q_ns) == (20.0, 60.0)
    assert (sp.fidelity_1q, sp.fidelity_2q, sp.fidelity_readout) == pytest.approx((0.999, 0.99, 0.97))
    c = Circuit(2).append("prx", [0], [math.pi / 2, 0.0]).cz(0, 1).append("prx", [1], [math.pi, 0.0])
    assert T.circuit_duration(c, sp) == pytest.approx(20.0 + 60.0 + 20.0)
    assert sp in T.timed_devices()


def test_readout_comes_from_argument_then_device_then_zero():
    sp = D.get("iqm_spark")
    c = Circuit(1).append("prx", [0], [math.pi, 0.0]).measure(0)
    assert T.circuit_duration(c, sp) == 20.0                      # no published readout time
    with_ro = dataclasses.replace(sp, readout_ns=500.0)
    assert T.circuit_duration(c, with_ro) == 520.0                # device value used
    assert T.circuit_duration(c, with_ro, readout_ns=100.0) == 120.0   # explicit argument wins
    assert T.circuit_duration(c, sp, readout_ns=0.0) == 20.0


def test_idle_relaxation_matches_the_exponential_decay():
    # Spark gate times with an illustrative T1/T2 (Spark publishes none), so the numbers are exact
    dev = dataclasses.replace(D.get("iqm_spark"), t1_us=2.0, t2_us=1.5)
    c = Circuit(2)
    for _ in range(10):
        c.append("prx", [0], [math.pi, 0.0])
    s = T.schedule(c, dev)
    assert s.duration == 200.0
    rel = T.idle_relaxation(s, dev)
    assert rel[0] == pytest.approx((0.0, 1.0))                    # qubit 0 never idles
    gamma, coh = rel[1]                                           # qubit 1 idles 200 ns
    assert gamma == pytest.approx(1 - math.exp(-200.0 / 2000.0))
    assert coh == pytest.approx(math.exp(-200.0 / 1500.0))
    # idling only until its own last operation: qubit 1 has none, so no decay
    assert T.idle_relaxation(s, dev, until_end=False)[1] == pytest.approx((0.0, 1.0))


def test_idle_relaxation_needs_published_coherence():
    sp = D.get("iqm_spark")
    s = T.schedule(Circuit(1).append("prx", [0], [math.pi, 0.0]), sp)
    with pytest.raises(ValueError, match="no published T1/T2"):
        T.idle_relaxation(s, sp)

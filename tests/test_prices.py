"""Dated public prices (``PricePoint``) and the analog-only Pasqal Orion Gamma.

Sources (read 2026-12-13; verified in grok-research PR #90 section 3 and PR #94 section 1):
- Rigetti, 2023-12-06: Novera QPU available to order "starting at $900,000".
- Rigetti, 2025-09-30: "purchase orders totaling approximately $5.7 million for two 9-qubit Novera
  quantum computing systems"; no per-unit price.
- EuroHPC JU, 2025-03-27: EuroQCS-Italy by Pasqal, "at least 140 qubits operating in analogue mode",
  "a total acquisition cost of EUR 13 million", hosted by CINECA.
- PC Watch, 2022-12-15 (read 2026-12-19): SpinQ via Switch Science, Gemini Mini "118万8,000円から",
  Triangulum "792万円"; Switch Science marks Triangulum 販売終了 (discontinued).
- Business Wire, 2026-01-26 (read 2026-12-19): Florida Atlantic University, Advantage2 at its Boca
  Raton campus, "a $20 million commitment from FAU".
- Pasqal QPU docs, https://docs.pasqal.com/qpu-emulators/qpus/: FRESNEL_SA1 "140-200" qubits and
  SOL "up to 140 qubits", both "Analog mode".
"""
import pytest

from ezeos import algorithms as A
from ezeos import devices as D
from ezeos.cli import main
from ezeos.transpile import transpile


def _point(**kw):
    base = dict(amount=1.0, currency="USD", date="2026-01-01", kind="list", covers="x", source="https://e")
    base.update(kw)
    return D.PricePoint(**base)


def test_price_point_validates_its_fields():
    for bad in ({"kind": "rumour"}, {"amount": 0}, {"units": 0}, {"currency": "usd"},
                {"currency": "EURO"}, {"date": "2026-13-01"}, {"date": "1980-01-01"}):
        with pytest.raises(ValueError):
            _point(**bad)
    assert _point(amount=10, units=4).per_unit() == 2.5


def test_price_point_label():
    assert _point(amount=900_000, starting_at=True, kind="launch", date="2023-12-06").label() == \
        "from USD 900,000 (launch, 2023-12-06)"
    assert _point(amount=5_700_000, units=2, kind="order").label() == \
        "USD 5,700,000 for 2 units (order, 2026-01-01)"


def test_novera_has_a_dated_launch_price_and_no_current_list_price():
    nov = D.get("rigetti_novera")
    launch, order = nov.price_history()
    assert (launch.kind, launch.amount, launch.currency, launch.date) == ("launch", 900_000, "USD", "2023-12-06")
    assert launch.starting_at and launch.units == 1
    assert (order.kind, order.amount, order.units, order.date) == ("order", 5_700_000, 2, "2025-09-30")
    assert order.per_unit() == 2_850_000  # an average over two full systems, not a list price
    assert nov.list_price() is None
    assert "2023-12-06" in nov.purchase and "on request" in nov.purchase
    assert all(p.source.startswith("https://investors.rigetti.com/") for p in nov.prices)


def test_list_price_picks_the_newest_list_figure():
    dev = D.Device(key="t", vendor="v", model="m", qubits=1, technology="t", form="qpu",
                   native_gates=("rz",), topology=lambda: [], purchase="", source="", sdk="",
                   prices=(_point(amount=2, date="2026-05-01"), _point(amount=1, date="2025-01-01"),
                           _point(amount=9, date="2026-09-01", kind="contract")))
    assert dev.list_price().amount == 2
    assert [p.date for p in dev.price_history()] == ["2025-01-01", "2026-05-01", "2026-09-01"]


def test_pasqal_orion_gamma_is_analog_with_the_eurohpc_contract():
    dev = D.get("orion_gamma")
    assert dev is D.get("pasqal") and dev.key == "pasqal_orion"
    assert dev.model == "Orion Gamma" and dev.qubits == 140
    assert not dev.gate_model and dev.programming_model() == "analog"
    assert dev.native_gates == () and dev.coupling_map() == []
    (contract,) = dev.prices
    assert (contract.kind, contract.amount, contract.currency, contract.date) == \
        ("contract", 13_000_000, "EUR", "2025-03-27")
    assert "eurohpc-ju.europa.eu" in contract.source
    assert "12.99" not in dev.purchase and "EUR 13M" in dev.purchase
    assert dev.list_price() is None
    assert "200" in dev.notes and "Pulser" in dev.sdk


def test_transpiler_refuses_analog_and_annealing_devices_with_the_right_hint():
    with pytest.raises(ValueError, match="analog mode only.*Pulser"):
        transpile(A.bell(), D.get("pasqal_orion"))
    with pytest.raises(ValueError, match="ezeos.annealing"):
        transpile(A.bell(), D.get("dwave_advantage2"))
    assert D.get("dwave_advantage2").programming_model() == "annealing"


def test_every_gate_model_device_reports_gate():
    assert {d.programming_model() for d in D.unique() if d.gate_model} == {"gate"}
    assert {d.key: d.programming_model() for d in D.unique() if not d.gate_model} == {
        "dwave_advantage2": "annealing", "pasqal_orion": "analog"}


def test_price_table_lists_every_point_by_date(capsys):
    text = D.price_table()
    lines = text.splitlines()
    assert lines[0].split()[:4] == ["KEY", "DATE", "KIND", "AMOUNT"]
    dates = [ln.split()[1] for ln in lines[1:]]
    assert dates == sorted(dates) == ["2022-12-15", "2022-12-15", "2022-12-15", "2023-12-06", "2025-03-27",
                                      "2025-09-30", "2026-01-26"]
    assert "from USD 900,000" in text and "EUR 13,000,000" in text
    assert "JPY 7,920,000" in text and "from JPY 1,188,000" in text and "USD 20,000,000" in text
    assert main(["prices"]) == 0
    out = capsys.readouterr().out
    assert "contract: public procurement contract" in out and "rigetti_novera" in out


def test_spinq_launch_prices_in_yen_are_not_list_prices():
    tri, mini = D.get("triangulum"), D.get("gemini_mini")
    (t,), (m,) = tri.prices, mini.prices
    assert (t.kind, t.amount, t.currency, t.date, t.starting_at) == ("launch", 7_920_000, "JPY", "2022-12-15", False)
    assert (m.kind, m.amount, m.currency, m.date, m.starting_at) == ("launch", 1_188_000, "JPY", "2022-12-15", True)
    assert t.source == m.source and "pc.watch.impress.co.jp" in t.source
    assert tri.list_price() is None and mini.list_price() is None   # discontinued / no current list
    assert "USD" not in tri.purchase and "discontinued" in tri.purchase
    assert m.label() == "from JPY 1,188,000 (launch, 2022-12-15)"


def test_dwave_advantage2_has_the_fau_agreement():
    dev = D.get("advantage2")
    (fau,) = dev.prices
    assert (fau.kind, fau.amount, fau.currency, fau.date, fau.units) == ("contract", 20_000_000, "USD", "2026-01-26", 1)
    assert "Boca Raton" in fau.covers and fau.source.startswith("https://www.businesswire.com/")
    assert dev.list_price() is None and "USD 20M" in dev.purchase

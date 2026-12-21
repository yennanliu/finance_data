"""N3 of the 2026-12-21 re-check (docs/REPORT_FIX_PLAN.md, fix E): a relative
method whose peers may not be comparable is flagged, with its reason, and
kept with its weight (option c: dropping it failed the plan's acceptance bar).

NVDA 2026-12-20: forward P/E 8.5x against the peers' median 29.1x; the method
gave $484.19 against a $141.22 price and alone made the rating Strong Buy.
"""

import pytest

from analysis.context import fundamental_facts as ff
from analysis.context import valuation as V

pytestmark = pytest.mark.unit

PEERS = [{"ticker": "AMD", "forwardPE": 29.1, "enterpriseToEbitda": 30.0},
         {"ticker": "AVGO", "forwardPE": 12.7, "enterpriseToEbitda": 23.4},
         {"ticker": "INTC", "forwardPE": 32.8, "enterpriseToEbitda": 17.0}]
NVDA = {"marketCap": 3.4e12, "forwardEps": 16.62, "forwardPE": 8.5, "enterpriseToEbitda": 13.8,
        "currency": "USD", "financialCurrency": "USD"}
STMT = {"ebitda_ttm": 240e9, "net_cash": 21e9, "revenue_ttm": 362e9}


def test_nvda_forward_pe_is_flagged_and_kept():
    notes = []
    values = V.method_values(NVDA, STMT, PEERS, {}, 141.22, 3.4e12, 1.0, notes)
    assert "fwd_pe" in values and "ev_ebitda" in values
    assert values["fwd_pe"]["value"] == pytest.approx(29.1 * 16.62)   # value unchanged
    assert len(notes) == 1 and "8.5x" in notes[0] and "29.1x" in notes[0] and "3.4×" in notes[0]


def test_the_flagged_method_is_more_than_three_times_the_price():
    """What the flag points at: peer median × forward EPS."""
    assert 29.1 * 16.62 == pytest.approx(483.6, abs=0.1) and 29.1 * 16.62 / 141.22 > 3


def test_a_ratio_inside_the_bound_is_kept():
    within = {**NVDA, "forwardPE": 29.1 / 2.9}
    assert V.incomparable(within, "fwd_pe", 29.1) is None
    assert V.incomparable({**NVDA, "forwardPE": 29.1 * 2.9}, "fwd_pe", 29.1) is None


def test_the_bound_works_both_ways():
    assert V.incomparable({**NVDA, "forwardPE": 29.1 * 3.5}, "fwd_pe", 29.1) is not None


def test_no_own_multiple_or_a_loss_is_not_tested():
    assert V.incomparable({**NVDA, "forwardPE": None}, "fwd_pe", 29.1) is None
    assert V.incomparable({**NVDA, "forwardPE": -12.0}, "fwd_pe", 29.1) is None


def test_mixed_currencies_test_only_forward_pe():
    """An ADR's EV/EBITDA from Yahoo divides one currency by another."""
    adr = {**NVDA, "currency": "USD", "financialCurrency": "TWD", "enterpriseToEbitda": 400.0}
    assert V.incomparable(adr, "ev_ebitda", 20.0) is None
    assert V.incomparable(adr, "fwd_pe", 29.1) is not None


def test_build_carries_the_notes_and_the_fact_block_prints_them():
    v = V.build("nvda", NVDA, STMT, {"wacc": 0.10, "tax_rate": 0.15}, PEERS, 141.22, 1.0)
    assert any("8.5x" in n for n in v["notes"]) and "同業 Forward P/E" not in v["unavailable"]
    assert any(r["key"] == "fwd_pe" and r["weight_pct"] > 0 for r in v["methods"])
    text = "\n".join(ff.render_valuation({"valuation": v, "price": 141.22, "currency": "USD"}))
    assert "flag it in §8.8 as possibly not comparable" in text and "29.1x" in text


def test_flagging_changes_no_value_weight_or_rating():
    """Option c: the flag is disclosure only."""
    import analysis.context.valuation as mod
    flagged = V.build("nvda", NVDA, STMT, {"wacc": 0.10, "tax_rate": 0.15}, PEERS, 141.22, 1.0)
    orig = mod.incomparable
    try:
        mod.incomparable = lambda *a, **k: None
        plain = V.build("nvda", NVDA, STMT, {"wacc": 0.10, "tax_rate": 0.15}, PEERS, 141.22, 1.0)
    finally:
        mod.incomparable = orig
    assert plain["notes"] == [] and flagged["notes"]
    for k in ("methods", "fair_value", "mos_pct", "rating"):
        assert flagged[k] == plain[k]

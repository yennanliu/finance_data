"""N1 and N7 of the 2026-12-21 re-check (docs/REPORT_FIX_PLAN.md, fix F; the
owner approved the rule and the 20% cap on 2026-12-21).

A valuation the pipeline itself distrusts (DCF more than 50% from the price,
or one method left) no longer gives a rating at either end of the scale.
"""

import pytest

from analysis.config.valuation import DCF_GAP_MAX_WEIGHT
from analysis.context import fundamental_facts as ff
from analysis.context import valuation as V
from analysis.validate import content_findings

pytestmark = pytest.mark.unit


def vals(**kw):
    return {k: {"value": v, "basis": "x"} for k, v in kw.items()}


# ── weights ──────────────────────────────────────────────────────────────────

def test_a_dcf_far_from_the_price_keeps_at_most_20_percent():
    """SNDK 2026-12-20: DCF $600.58 against $92.32 (+551%)."""
    rows = V.weigh("cyclical", vals(dcf=600.58, ev_ebitda=255.61, ps=183.43, consensus=220.45), 92.32)
    w = {r["key"]: r["weight_pct"] for r in rows}
    assert w["dcf"] == round(DCF_GAP_MAX_WEIGHT * 90) == 18 and w["consensus"] == 10
    assert w["ev_ebitda"] + w["ps"] == 72 and w["ev_ebitda"] > w["ps"]      # 30 : 20 kept
    assert sum(w.values()) == 100


def test_a_dcf_inside_the_band_keeps_its_weight():
    rows = V.weigh("profitable", vals(dcf=140.0, fwd_pe=100.0, ev_ebitda=110.0, consensus=120.0), 100.0)
    assert {r["key"]: r["weight_pct"] for r in rows}["dcf"] == 40             # 40/90 of the 90% left after consensus


def test_with_no_price_the_weights_are_unchanged():
    rows = V.weigh("profitable", vals(dcf=900.0, fwd_pe=100.0, ev_ebitda=110.0))
    assert {r["key"]: r["weight_pct"] for r in rows}["dcf"] == 44


def test_a_lone_dcf_cannot_be_capped():
    """PLTR 2026-12-20: DCF 90%, consensus 10%: nothing to hand the weight to."""
    rows = V.weigh("profitable", vals(dcf=22.0, consensus=224.06), 204.26)
    assert {r["key"]: r["weight_pct"] for r in rows} == {"dcf": 90, "consensus": 10}


# ── confidence and rating ────────────────────────────────────────────────────

def test_confidence_reasons():
    assert V.confidence(vals(dcf=140.0, fwd_pe=100.0, consensus=1.0), 100.0) == []
    assert "+551%" in V.confidence(vals(dcf=600.58, ps=183.0), 92.32)[0]
    one = V.confidence(vals(ps=36.34, consensus=220.86), 106.17)          # NBIS
    assert len(one) == 1 and "only one method" in one[0]
    assert len(V.confidence(vals(dcf=22.0, consensus=224.06), 204.26)) == 2   # PLTR: both


@pytest.mark.parametrize("mos, expected", [(-300.0, "減碼"), (-12.0, "減碼"), (0.0, "持有"),
                                           (15.0, "買入"), (70.0, "買入")])
def test_a_low_confidence_rating_is_held_inside_reduce_to_buy(mos, expected):
    assert V.rating(mos, 0.5, 0.1, low_confidence=True) == expected


def test_normal_confidence_keeps_both_ends():
    assert V.rating(70.0, 0.5, 0.1) == "強烈買入" and V.rating(-300.0, 0.5, 0.1) == "賣出"


def test_build_records_confidence_the_held_rating_and_the_mos_one():
    info = {"marketCap": 1000e9, "targetMeanPrice": 150.0, "currency": "USD", "financialCurrency": "USD"}
    stmt = {"revenue_ttm": 100e9, "op_margin_ttm": 0.6, "revenue_growth_ttm": 0.3, "da_ttm": 1e9,
            "capex_ttm": 1e9, "net_cash": 10e9, "roic_ttm": 0.8, "op_margin_history": [0.6, 0.6, 0.6],
            "ebitda_ttm": 61e9}
    peers = [{"ticker": "A", "enterpriseToEbitda": 10.0}, {"ticker": "B", "enterpriseToEbitda": 12.0}]
    v = V.build("x", info, stmt, {"wacc": 0.09, "tax_rate": 0.15}, peers, 20.0, 1.0)
    assert v["confidence"] == "low" and v["confidence_reasons"]
    assert v["rating_by_mos"] == "強烈買入" and v["rating"] == "買入"
    text = "\n".join(ff.render_valuation({"valuation": v, "price": 20.0, "currency": "USD"}))
    assert "估值信心：低" in text and "held at 買入" in text


# ── stage-1 QA ───────────────────────────────────────────────────────────────

FUND = "## 1. 執行摘要\n\n| **評級 + 信心度** | 🟢 {r} ｜ 信心：中 |\n"


def codes(rating, confidence):
    fm = f"---\nrating_computed: 買入\nvaluation_confidence: {confidence}\n---\n"
    body = FUND.format(r=rating)
    return [c for c, _ in content_findings("fundamental_analysis", fm + body, body, "X", "2026-12-21")]


def test_qa_flags_a_low_confidence_report_rated_outside_the_band():
    assert "LOW_CONFIDENCE_RATING" in codes("強烈買入", "low")
    assert "LOW_CONFIDENCE_RATING" not in codes("買入", "low")
    assert "LOW_CONFIDENCE_RATING" not in codes("強烈買入", "normal")


def test_a_method_the_type_does_not_weigh_is_not_a_second_method():
    """NBIS 2026-12-21 came out `normal` with P/S 90% + consensus 10%, because a
    computed but unweighted EV/EBITDA was counted as a second method."""
    info = {"marketCap": 26e9, "targetMeanPrice": 220.86, "currency": "USD", "financialCurrency": "USD"}
    stmt = {"revenue_ttm": 1e9, "op_margin_ttm": -0.5, "ebitda_ttm": 0.4e9, "net_cash": 1e9}
    peers = [{"ticker": "A", "priceToSalesTrailing12Months": 9.0, "enterpriseToEbitda": 20.0},
             {"ticker": "B", "priceToSalesTrailing12Months": 11.0, "enterpriseToEbitda": 30.0}]
    v = V.build("nbis", info, stmt, {"wacc": 0.1, "tax_rate": 0.2}, peers, 106.17, 1.0)
    assert [r["key"] for r in v["methods"]] == ["ps", "consensus"]
    assert v["confidence"] == "low" and "only one method" in v["confidence_reasons"][0]

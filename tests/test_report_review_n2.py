"""N2 of the 2026-12-21 re-check (docs/REPORT_FIX_PLAN.md, fix D): a cyclical's
DCF margin fades to a full-cycle margin, not to the median of a short history
that sits on the cycle's peak (SNDK: 61.2% against 6.9% in FY2025).
"""

import pytest

from analysis.config.valuation import CYCLICAL_MARGIN_MIN_YEARS, CYCLICAL_MARGIN_YEARS
from analysis.context import valuation as V

pytestmark = pytest.mark.unit

MU_LIKE = [0.49, 0.32, 0.14, 0.23, 0.32, -0.37, 0.05, 0.26, 0.75]     # FY2018–FY2026
SNDK_LIKE = [-0.187, 0.612]                                            # FY2025–FY2026


def test_a_cyclical_with_a_full_cycle_uses_its_own_median():
    end, years, how = V.end_margin("cyclical", "mu", 0.80, MU_LIKE)
    own = MU_LIKE[-(CYCLICAL_MARGIN_YEARS - 1):] + [0.80]
    assert years == len(own) >= CYCLICAL_MARGIN_MIN_YEARS
    # Ten values, sorted: −0.37 0.05 0.14 0.23 [0.26 0.32] 0.32 0.49 0.75 0.80.
    assert end == pytest.approx(0.29)
    assert "full cycle" in how


def test_a_short_cyclical_takes_its_peers_full_cycle_margin(monkeypatch):
    monkeypatch.setattr(V, "cyclical_reference", lambda key: (0.1665, ("MU", "WDC")))
    end, years, how = V.end_margin("cyclical", "sndk", 0.725, SNDK_LIKE)
    assert (end, years) == (0.1665, 0)
    assert "MU, WDC" in how and "3 year(s)" in how


def test_before_the_fix_the_short_history_ended_on_the_peak():
    """The old rule, still used for a non-cyclical: median of FY2025, FY2026, TTM."""
    end, _, _ = V.end_margin("profitable", "sndk", 0.725, SNDK_LIKE)
    assert end == pytest.approx(0.612)


def test_with_no_reference_a_short_cyclical_falls_back_to_the_five_year_rule(monkeypatch):
    monkeypatch.setattr(V, "cyclical_reference", lambda key: (None, ()))
    end, years, _ = V.end_margin("cyclical", "sndk", 0.725, SNDK_LIKE)
    assert end == pytest.approx(0.612) and years == 3


def test_a_non_cyclical_is_unchanged():
    end, years, how = V.end_margin("profitable", "x", 0.30, [0.20, 0.25, 0.28])
    assert (end, years) == (pytest.approx(0.265), 4) and "last 4 fiscal years" in how


def test_no_positive_figure_holds_ttm():
    end, years, how = V.end_margin("profitable", "x", 0.05, [-0.2, -0.1])
    assert (end, years) == (0.05, 0) and "held constant" in how


def test_the_reference_comes_from_the_committed_store():
    ref, used = V.cyclical_reference("sndk")
    assert "MU" in used and "SNDK" not in used
    assert ref is not None and 0 < ref < 0.5


def test_build_dcf_carries_the_margin_and_its_source(monkeypatch):
    monkeypatch.setattr(V, "cyclical_reference", lambda key: (0.1665, ("MU", "WDC")))
    stmt = {"revenue_ttm": 29e9, "op_margin_ttm": 0.725, "revenue_growth_ttm": 2.7,
            "da_ttm": 0.15e9, "capex_ttm": 0.18e9, "net_cash": 5e9, "op_margin_history": SNDK_LIKE}
    low = V.build_dcf(stmt, 0.10, 0.12, 92.0, 13e9, 1.0, "cyclical", "sndk")
    high = V.build_dcf(stmt, 0.10, 0.12, 92.0, 13e9, 1.0, "profitable", "sndk")
    assert low["assumptions"]["op_margin_end"] == 0.1665
    assert "MU, WDC" in low["assumptions"]["margin_source"]
    assert low["value"] < high["value"]

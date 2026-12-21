"""Yahoo renamed the revenue row of its income statements ("Total Revenue" →
"Operating Revenue", seen 2026-12-21). data/sources.with_total_revenue puts the
old name back once, at fetch time, for the 14 readers of "Total Revenue".
"""

import pandas as pd

from analysis.context import statement_ttm
from analysis.data.sources import with_total_revenue

COLS = ["2026-09-30", "2026-06-30", "2026-03-31", "2025-12-31", "2025-09-30"]


def frame(rows: dict) -> pd.DataFrame:
    return pd.DataFrame(rows, index=COLS).T


def test_operating_revenue_is_copied_to_total_revenue():
    df = frame({"Operating Revenue": [10.0, 9, 8, 7, 6], "Operating Income": [2.0, 2, 1, 1, 1]})
    out = with_total_revenue(df)
    assert out.loc["Total Revenue"].tolist() == [10.0, 9, 8, 7, 6]
    assert "Total Revenue" not in df.index                     # the input is not modified


def test_a_frame_that_has_total_revenue_is_left_alone():
    df = frame({"Total Revenue": [5.0] * 5, "Operating Revenue": [4.0] * 5})
    assert with_total_revenue(df) is df


def test_nothing_to_alias_and_none_pass_through():
    df = frame({"Operating Income": [1.0] * 5})
    assert with_total_revenue(df) is df and with_total_revenue(None) is None


def test_the_ttm_margin_comes_back():
    """GRAB 2026-12-21: operating income was there, revenue was not, so op_margin was None."""
    df = frame({"Operating Revenue": [1000.0, 1000, 1000, 1000, 900],
                "Operating Income": [170.0, 93, 74, 98, 67]})
    assert statement_ttm({"income_q": df})["op_margin"] is None
    assert statement_ttm({"income_q": with_total_revenue(df)})["op_margin"] == (170 + 93 + 74 + 98) / 4000

"""N4 and N5 of the 2026-12-21 re-check (docs/REPORT_FIX_PLAN.md, fixes A and B).

N4: a sentence that refuses to rate was read as the rating. ANT 2026-12-19
wrote "不能僅依…給出買入評級" and its front matter said ``rating: 買入``.

N5: ``arithmetic_check: unparsed`` where there was nothing to parse (no
valuation method), and where the §8.8 table was well formed but its values
carried no currency mark (2330.TW 2026-12-20, "2,886.09").
"""

from analysis import pipeline
from analysis.validate import arithmetic as A
from analysis.validate import scorecard as sc


def ch1(*lines: str) -> str:
    return "## 1. 執行摘要\n\n" + "\n".join(lines) + "\n\n## 2. 產業\n\n評級：強烈買入\n"


# ── N4: stated_rating ────────────────────────────────────────────────────────

ANT_LINE = ("由於 DCF 輸入不足、估值方法皆未能計算，**加權合理價值、MOS 及依 MOS 得出的正式評級均為 N/A**；"
            "不能僅依最新季度高速成長或分析師共識給出買入評級。")


def test_a_refusal_to_rate_is_not_a_rating():
    assert sc.stated_rating(ch1(ANT_LINE)) is None


def test_a_negated_clause_without_na_is_not_a_rating():
    assert sc.stated_rating(ch1("故本報告不能僅依共識給出買入評級。")) is None
    assert sc.stated_rating(ch1("結論是估值不可判定，而非以單一季度推導買入評級。")) is None


def test_a_line_with_any_negated_rating_word_is_skipped_whole():
    """SPCX 2026-12-01: 持有 is the verb "holds" on a line that refuses 買入／賣出."""
    line = "公司持有 **$50.64B 淨現金**，但估值方法沒有結果，故無法依 MOS 給出買入／賣出評級。"
    assert sc.stated_rating(ch1(line)) is None


def test_a_rating_marked_na_is_not_a_rating():
    assert sc.stated_rating(ch1("| **評級 + 信心度** | **MOS 評級：N/A**；信心：低 |")) is None


def test_a_negation_in_an_earlier_clause_does_not_cancel_the_rating():
    assert sc.stated_rating(ch1("雖然無法量化 TAM，評級：**買入**，信心：中")) == "買入"


def test_a_plain_rating_still_reads():
    assert sc.stated_rating(ch1("| **評級 + 信心度** | 🟢 買入 ｜ 信心：中 |")) == "買入"


# ── N4: pipeline.verdict ─────────────────────────────────────────────────────

def test_no_computed_rating_means_no_rating_whatever_the_text_says():
    facts = {"valuation": {"rating": None, "fair_value": None, "methods": []}}
    out = pipeline.verdict(ch1("評級：**買入**"), {"total": None}, facts, {"arithmetic_check": "n/a"})
    assert out == {"rating": "N/A"}


def test_a_computed_rating_still_lets_the_report_state_its_own():
    facts = {"valuation": {"rating": "持有", "fair_value": 120.0, "methods": [{}]}}
    out = pipeline.verdict(ch1("評級：**買入**"), {"total": None}, facts, {"arithmetic_check": "ok",
                                                                         "weighted_fair_value_recomputed": 118.5})
    assert out == {"rating": "買入", "fair_value": 118.5}


# ── N5: nothing to recheck ───────────────────────────────────────────────────

def test_an_empty_valuation_is_na_not_unparsed():
    report = "# ANT\n\n### 8.8 估值\n\nVALUATION METHODS 列示 None could be computed。\n"
    out, fields = pipeline.recheck_valuation(report, {"price": 155.07, "valuation": {"methods": []}})
    assert fields == {"arithmetic_check": "n/a"} and out == report


# ── N5: a §8.8 table with no currency mark (2330.TW) ─────────────────────────

TSMC = """# 2330.TW

> **現價** 2,125

### 8.8 估值三角驗證與安全邊際

| 估值方法 | 隱含每股價值 | 上行空間（÷現價） | 權重 | 說明 |
|----------|--------------:|-------------------:|-----:|------|
| DCF（基準） | 2,886.09 | +35.8% | 40% | 10 年 FCFF |
| 同業 Forward P/E | 2,322.74 | +9.3% | 25% | 同業中位數 15.5x |
| 同業 EV/EBITDA | 2,047.82 | -3.6% | 25% | 同業中位數 13.9x |
| 分析師共識目標價 | 3,422.71 | +61.1% | 10% | 35 位分析師 |
| **加權合理價值** | **2,589.35** | **+21.9%** | **100%** | 盈利型公司固定權重 |

### 8.9 下一節
"""

SUMMARY = "dcf 2886.09 40%; fwd_pe 2322.74 25%; ev_ebitda 2047.82 25%; consensus 3422.71 10%"


def test_bare_numbers_in_the_value_column_are_read():
    r = A.check(TSMC, price=2125.0)
    assert r["status"] == "ok" and r["stated"] == r["total"] == 2589.35
    assert [w for _, w in r["terms"]] == [0.40, 0.25, 0.25, 0.10]


def test_the_bare_table_matches_the_computed_methods():
    assert A.valuation_overrides(TSMC, SUMMARY) == []


def test_without_a_value_header_a_bare_number_is_still_not_read():
    """Only the column the header names as the value is read bare."""
    blind = TSMC.replace("隱含每股價值", "數字")
    assert A.check(blind, price=2125.0)["status"] == "unparsed"


# CodeRabbit on #124.

def test_na_on_another_field_does_not_cancel_the_rating():
    assert sc.stated_rating(ch1("評級：買入（信心 N/A）")) == "買入"
    assert sc.stated_rating(ch1("評級：N/A")) is None


def test_a_negation_of_something_else_does_not_cancel_the_rating():
    assert sc.stated_rating(ch1("評級：因無法量化 TAM 而保守給予持有")) == "持有"
    assert sc.stated_rating(ch1("結論並非買入。")) is None
    crwv = "故本報告不提供正式評級。這不是以「持有」取代缺失的模型，而是明確保留估值結論。"
    assert sc.stated_rating(ch1(crwv)) is None


def test_an_enterprise_value_column_is_not_the_value_column():
    s88 = ("| 方法 | 企業價值 | 每股價值 | 權重 |\n|---|---|---|---|\n"
           "| DCF | 5000 | 100 | 50% |\n| P/E | 7000 | 200 | 50% |\n"
           "| 加權合理價值 | 6000 | 150 | 100% |\n")
    rows, stated = A.table_rows(s88)
    assert [v for _, v, _ in rows] == [100, 200] and stated == 150


def test_a_zero_stated_total_is_a_mismatch_not_a_crash():
    s88 = ("| 方法 | 每股價值 | 權重 |\n|---|---|---|\n| DCF | 100 | 50% |\n"
           "| P/E | 200 | 50% |\n| 加權合理價值 | 0 | 100% |\n")
    out = A.check("### 8.8 加權\n" + s88, price=100)
    assert out["status"] == "mismatch" and out["stated_mos"] is None

"""N6 of the 2026-12-21 re-check (docs/REPORT_FIX_PLAN.md, fix G): the site says
when a ticker's latest fundamental rating and technical signal point opposite
ways. NVDA 2026-12-20: 強烈買入 against bearish 39/100, and neither report said so.
"""

from pathlib import Path

import pytest

import build_docs as bd


@pytest.mark.parametrize("rating, signal, conflict", [
    ("強烈買入", "bearish", True), ("買入", "bearish", True),
    ("賣出", "bullish", True), ("減碼", "bullish", True),
    ("買入", "bullish", False), ("賣出", "bearish", False),
    ("持有", "bearish", False), ("買入", "neutral", False),
    ("N/A", "bearish", False), (None, "bearish", False), ("買入", None, False),
])
def test_only_opposite_directions_conflict(rating, signal, conflict):
    fund = {"rating": rating} if rating else {}
    tech = {"signal": signal, "score": "39"} if signal else {}
    assert (bd.verdict_conflict(fund, tech) is not None) is conflict


def write(path: Path, fm: str) -> Path:
    path.write_text(f"---\n{fm}\n---\n\n# x\n", encoding="utf-8")
    return path


def test_the_newest_report_of_each_type_decides(tmp_path):
    new_f = write(tmp_path / "fundamental_analysis_2026-12-20_openai.md", "rating: 強烈買入")
    old_f = write(tmp_path / "fundamental_analysis_2026-12-19_openai.md", "rating: 持有")
    new_t = write(tmp_path / "technical_analysis_2026-12-20_openai.md", 'signal: bearish\nscore: 39')
    c = bd.latest_verdict_conflict([new_f, old_f], [new_t])
    assert c == {"rating": "強烈買入", "signal": "bearish", "score": "39"}
    assert bd.latest_verdict_conflict([old_f, new_f], [new_t]) is None      # newest-first order
    assert bd.latest_verdict_conflict([new_f], []) is None


@pytest.mark.parametrize("lang, label, signal", [("en", "Fundamental and technical disagree", "bearish"),
                                                  ("zh", "基本面與技術面結論相反", "偏空")])
def test_the_chip_reads_in_both_languages(lang, label, signal):
    chip = bd.verdict_conflict_chip({"rating": "強烈買入", "signal": "bearish", "score": "39"}, lang, "tkchip")
    assert 'class="tkchip tkchip--warn"' in chip and label in chip
    assert "強烈買入" in chip and signal in chip and "39/100" in chip
    assert bd.verdict_conflict_chip(None, lang, "tkchip") == ""


def test_hero_and_meta_bar_carry_the_chip_only_when_given(monkeypatch):
    monkeypatch.setattr(bd, "store_bars", lambda ticker: [])
    c = {"rating": "強烈買入", "signal": "bearish", "score": "39"}
    meta = bd.get_meta("nvda")
    assert "tkchip--warn" in bd.ticker_hero_block("nvda", meta, [], "en", c)
    assert "tkchip--warn" not in bd.ticker_hero_block("nvda", meta, [], "en")
    f = Path("fundamental_analysis_2026-12-20_openai.md")
    assert "rmeta__chip--warn" in bd.report_meta_block("nvda", meta, f, {}, "en", conflict=c)
    assert "rmeta__chip--warn" not in bd.report_meta_block("nvda", meta, f, {}, "en")

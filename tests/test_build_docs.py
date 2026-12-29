"""Unit tests for the deterministic helpers in build_docs.py.

The heavy build_* orchestrators read/write whole directory trees and run mmdc;
they're exercised by the CI build smoke. Here we pin the pure logic.
"""

import json
import re
from datetime import date, timedelta
from pathlib import Path

import pytest

import build_docs as bd
from analysis.data import prices

pytestmark = pytest.mark.unit


# ── _file_date ───────────────────────────────────────────────────────────────

def test_file_date_parses_embedded_date():
    assert bd._file_date(Path("fundamental_analysis_2026-06-30_claude.md")) == date(2026, 6, 30)


def test_file_date_none_when_absent():
    assert bd._file_date(Path("index.md")) is None


def test_file_date_none_when_invalid():
    assert bd._file_date(Path("report_2026-13-40.md")) is None


# ── within_retention ─────────────────────────────────────────────────────────

def test_within_retention_recent(monkeypatch):
    monkeypatch.setattr(bd, "TODAY_DATE", date(2026, 6, 30))
    monkeypatch.setattr(bd, "RETENTION_DAYS", 120)
    assert bd.within_retention(Path("r_2026-06-01.md")) is True


def test_within_retention_old(monkeypatch):
    monkeypatch.setattr(bd, "TODAY_DATE", date(2026, 6, 30))
    monkeypatch.setattr(bd, "RETENTION_DAYS", 120)
    assert bd.within_retention(Path("r_2025-01-01.md")) is False


def test_within_retention_undated_always_published(monkeypatch):
    monkeypatch.setattr(bd, "RETENTION_DAYS", 120)
    assert bd.within_retention(Path("index.md")) is True


def test_within_retention_disabled(monkeypatch):
    monkeypatch.setattr(bd, "RETENTION_DAYS", 0)
    assert bd.within_retention(Path("r_2000-01-01.md")) is True


# ── prerender_mermaid ────────────────────────────────────────────────────────

CONTENT = "intro\n```mermaid\ngraph TD; A-->B\n```\noutro"


def test_prerender_noop_without_mmdc(monkeypatch):
    monkeypatch.setattr(bd, "_MMDC", None)
    assert bd.prerender_mermaid(CONTENT) == CONTENT


def test_prerender_replaces_with_svg(monkeypatch):
    monkeypatch.setattr(bd, "_MMDC", "mmdc")
    monkeypatch.setattr(bd, "_render_mermaid_block", lambda d: "<svg>OK</svg>")
    out = bd.prerender_mermaid(CONTENT)
    assert "mermaid-svg" in out
    assert "<svg>OK</svg>" in out
    assert "```mermaid" not in out


def test_prerender_keeps_block_on_failure(monkeypatch):
    monkeypatch.setattr(bd, "_MMDC", "mmdc")
    monkeypatch.setattr(bd, "_render_mermaid_block", lambda d: None)
    out = bd.prerender_mermaid(CONTENT)
    assert "```mermaid" in out  # fallback keeps original


# ── sanitize_mermaid ─────────────────────────────────────────────────────────

def test_sanitize_quotes_parens_in_node_label():
    out = bd.sanitize_mermaid("graph TD\n    A[ADX (14) = 26.95] --> B")
    assert 'A["ADX (14) = 26.95"]' in out


def test_sanitize_quotes_rectangle_ending_in_paren():
    # The `)]` at the end is a rectangle close, not a cylinder shape.
    out = bd.sanitize_mermaid("graph TD\n    C1[MA20: $383 (價格下方)]")
    assert 'C1["MA20: $383 (價格下方)"]' in out


def test_sanitize_leaves_already_quoted_labels():
    src = 'graph TD\n    A["已引號 (x)"] --> B'
    assert bd.sanitize_mermaid(src) == src


def test_sanitize_quotes_pipe_edge_label():
    out = bd.sanitize_mermaid("graph LR\n    A -->|漲 ($1) -> $2| B")
    assert '-->|"漲 ($1) -> $2"|' in out


def test_sanitize_fixes_subgraph_title_and_lone_comment():
    out = bd.sanitize_mermaid("graph TD\n    subgraph 悲觀 (跌破)\n    % note\n    end")
    assert 'subgraph "悲觀 (跌破)"' in out
    assert "\n    %% note" in out


def test_sanitize_normalizes_uppercase_keywords():
    out = bd.sanitize_mermaid("graph TD\n    SUBGRAPH X\n    A[x]\n    END")
    assert "subgraph X" in out and "SUBGRAPH" not in out
    assert out.rstrip().endswith("end")


def test_sanitize_wraps_bare_node_with_spaces():
    out = bd.sanitize_mermaid("graph TD\n    樂觀情境 --> 股價突破 $20")
    assert '["股價突破 $20"]' in out


def test_sanitize_noop_for_non_flowchart():
    src = "pie title Pie\n    \"A (x)\" : 50"
    assert bd.sanitize_mermaid(src) == src


def test_sanitize_blocks_only_touches_fences():
    content = "text (a)\n```mermaid\ngraph TD\n    A[x (1)]\n```\nmore (b)"
    out = bd.sanitize_mermaid_blocks(content)
    assert 'A["x (1)"]' in out
    assert out.startswith("text (a)\n")  # prose parens untouched
    assert out.endswith("\nmore (b)")


# ── misc helpers ─────────────────────────────────────────────────────────────

def test_t_translation_lookup():
    assert bd.t("en", "sector") == "Sector"
    assert bd.t("zh", "sector") == "產業"


@pytest.mark.parametrize("raw,expected", [
    ("Apple Inc.", "apple-inc"),
    ("AAPL", "aapl"),
    ("Hello World!!!", "hello-world"),
])
def test_slugify(raw, expected):
    assert bd.slugify(raw) == expected


def test_get_meta_unknown_ticker_defaults():
    meta = bd.get_meta("zzzz")
    assert meta["name"] == "ZZZZ"
    assert meta["sector"] == "Equity"


# ── sample-build mode ────────────────────────────────────────────────────────

def test_sanitize_wraps_bare_node_no_space_arrow():
    out = bd.sanitize_mermaid("graph TD\n    短期-->AI 技術需求")
    assert "短期 --> " in out and '["AI 技術需求"]' in out


def test_sanitize_collapses_id_bracket_after_pipe_and_amp():
    # `id [label]` gaps after a pipe edge-label or `&` join must close so the
    # label gets quoted; a `&` INSIDE a quoted label must be left untouched.
    out = bd.sanitize_mermaid(
        'graph TD\n    A -->|lbl| B [C (x)]\n    D & E [F (y)] --> G\n'
        '    X --> H["MACD & RSI"]')
    assert 'B["C (x)"]' in out
    assert 'E["F (y)"]' in out
    assert 'H["MACD & RSI"]' in out  # unchanged — no double-spacing


def test_sample_helpers_toggle(monkeypatch):
    monkeypatch.setattr(bd, "SAMPLE_BUILD", False)
    assert bd._sample([1, 2, 3, 4, 5]) == [1, 2, 3, 4, 5]
    monkeypatch.setattr(bd, "SAMPLE_BUILD", True)
    monkeypatch.setattr(bd, "SAMPLE_LIMIT", 2)
    monkeypatch.setattr(bd, "SAMPLE_TICKERS", [])
    assert bd._sample([1, 2, 3, 4, 5]) == [1, 2]


def test_sample_dirs_respects_allowlist(monkeypatch, tmp_path):
    dirs = [tmp_path / n for n in ("aaa", "bbb", "ccc")]
    monkeypatch.setattr(bd, "SAMPLE_BUILD", True)
    monkeypatch.setattr(bd, "SAMPLE_LIMIT", 3)
    monkeypatch.setattr(bd, "SAMPLE_TICKERS", ["ccc"])
    assert [d.name for d in bd._sample_dirs(dirs)] == ["ccc"]
    monkeypatch.setattr(bd, "SAMPLE_TICKERS", [])
    monkeypatch.setattr(bd, "SAMPLE_LIMIT", 2)
    assert [d.name for d in bd._sample_dirs(dirs)] == ["aaa", "bbb"]


def _mk_report(dirpath: Path, name: str, body: str):
    dirpath.mkdir(parents=True, exist_ok=True)
    (dirpath / name).write_text(body, encoding="utf-8")


def _patch_sample_env(monkeypatch, tmp_path, src_stock, *, limit, tickers):
    docs = tmp_path / "docs"
    for attr, val in [
        ("ROOT", tmp_path), ("SRC_STOCK", src_stock),
        ("SRC_FUNDAMENTAL", tmp_path / "ai_gen_report" / "fundamental"),
        ("SRC_TECHNICAL", tmp_path / "ai_gen_report" / "technical"),
        ("DOCS", docs), ("DOCS_ZH", docs / "zh"),
        ("_INCREMENTAL", False), ("_MMDC", None),
        ("SAMPLE_BUILD", True), ("SAMPLE_LIMIT", limit), ("SAMPLE_TICKERS", tickers),
    ]:
        monkeypatch.setattr(bd, attr, val)
    return docs


def test_sample_build_reports_caps_and_sanitizes(tmp_path, monkeypatch):
    # 3 tickers × 3 dated reports, each with a flowchart whose node label has
    # unquoted parens. Same date (today → within retention), distinct provider.
    src_stock = tmp_path / "ai_gen_report" / "stock"
    diagram = "```mermaid\ngraph TD\n    A[ADX (14) = 26.95] --> B\n```"
    for tk in ("aaa", "bbb", "ccc"):
        for provider in ("claude", "gemini", "openai"):
            _mk_report(src_stock / tk,
                       f"technical_analysis_{bd.TODAY}_{provider}.md",
                       f"# {tk} report\n\n{diagram}\n")
    docs = _patch_sample_env(monkeypatch, tmp_path, src_stock, limit=2, tickers=[])

    bd.build_reports(lang="en")

    report_dirs = sorted(p.name for p in (docs / "reports").iterdir() if p.is_dir())
    assert report_dirs == ["aaa", "bbb"]                 # capped to 2 tickers
    for tk in report_dirs:
        mds = list((docs / "reports" / tk).glob("technical_*.md"))
        assert len(mds) == 2                             # capped to 2 files/ticker
        for md in mds:
            assert 'A["ADX (14) = 26.95"]' in md.read_text(encoding="utf-8")
    assert (docs / "reports" / "index.md").exists()


def test_sample_build_reports_respects_sample_tickers(tmp_path, monkeypatch):
    src_stock = tmp_path / "ai_gen_report" / "stock"
    for tk in ("aaa", "bbb", "ccc"):
        _mk_report(src_stock / tk,
                   f"technical_analysis_{bd.TODAY}_openai.md", "# report\n")
    docs = _patch_sample_env(monkeypatch, tmp_path, src_stock, limit=3, tickers=["ccc"])

    bd.build_reports(lang="en")

    report_dirs = sorted(p.name for p in (docs / "reports").iterdir() if p.is_dir())
    assert report_dirs == ["ccc"]


# ── price-target scenario table ───────────────────────────────────────────────

# 10.2-style: emoji rows, target is the first $ value, explicit probability col.
_MD_EMOJI = """\
### 10.2 目標價與隱含報酬率

| 情境 | 權重機率 | 目標價 | 當前股價 | 隱含報酬率 |
|---|---|---|---|---|
| 🔴 **悲觀** | 15% | $180.00 | $202.81 | -11.2% |
| 🟡 **基準** | **60%** | **$300.00** | $202.81 | +49.1% |
| 🟢 **樂觀** | 25% | $500.00 | $202.81 | +146.5% |
| **加權目標價** | 100% | **$333.00** | $202.81 | +64.4% |
"""

# 7.3-style: target sits behind an EPS $ column, so "first $" would be wrong —
# the parser must pick the 隱含目標價 column by name.
_MD_TARGET_NOT_FIRST = """\
### 7.3 情境目標價推導

| 情境 | 12M 預估 EPS | 預期 P/E | 隱含目標價 | 相對現價漲跌幅 | 發生機率 |
|------|-------------|----------|------------|----------------|----------|
| 🔴 **悲觀** | $15.53 | 27.0x | **$420.00** | -19.5% | 20% |
| 🟡 **基準** | $16.94 | 36.5x | **$620.00** | +18.8% | 60% |
| 🟢 **樂觀** | $18.35 | 41.0x | **$750.00** | +43.7% | 20% |
"""

# text-labelled rows (no emoji), still carries a probability column.
_MD_TEXT_LABELS = """\
### 7.3 情境目標價

| 情境 | 目標價 (USD) | 隱含報酬率 | 機率權重 |
|------|-------------|------------|----------|
| 悲觀情境 | $90 | +20.9% | 20% |
| 基準情境 | $105 | +41.1% | 60% |
| 樂觀情境 | $120 | +61.2% | 20% |
"""

# scenario targets but no probability column → default weights applied.
_MD_NO_PROB = """\
### 7.3 情境目標價推導

| 情境 | 隱含目標價 | 相對現價漲跌幅 | 觸發條件 |
|------|------------|----------------|----------|
| 🔴 悲觀 | $420.00 | -19.5% | 需求急凍 |
| 🟡 基準 | $620.00 | +18.8% | 穩健增長 |
| 🟢 樂觀 | $750.00 | +43.7% | 超預期 |
"""

# a risk matrix reuses the emojis but in the 2nd cell and has no 目標價 column;
# an investment-thesis table has all-🟢 rows. Neither is a scenario table.
_MD_DECOYS = """\
### 9 風險矩陣

| # | 風險項目 | 發生機率 | 財務衝擊 | 風險評分 |
|---|----------|----------|----------|----------|
| 1 | 🔴 地緣政治風險 | 中 (45%) | 極高 (-25%) | 🔴 8.5/10 |

### 投資論點

| 評級 | 投資論點 | 說明 |
|------|----------|------|
| 🟢 論點① | 護城河 | 技術領先 |
| 🟢 論點② | 資本效率 | ROIC 高 |
"""


def _write_md(tmp_path, body):
    p = tmp_path / "fundamental_analysis_2026-07-18_gemini.md"
    p.write_text(body, encoding="utf-8")
    return p


def test_parse_scenario_emoji_table(tmp_path):
    s = bd.parse_scenario_targets(_write_md(tmp_path, _MD_EMOJI))
    assert [r["key"] for r in s] == ["bear", "base", "bull"]
    assert [r["target"] for r in s] == [180.0, 300.0, 500.0]
    assert [r["prob"] for r in s] == [0.15, 0.60, 0.25]
    assert not any(r.get("prob_default") for r in s)


def test_parse_scenario_target_column_not_first_dollar(tmp_path):
    # EPS $ column precedes the target — must not be mistaken for the target.
    s = bd.parse_scenario_targets(_write_md(tmp_path, _MD_TARGET_NOT_FIRST))
    assert [r["target"] for r in s] == [420.0, 620.0, 750.0]
    assert [r["prob"] for r in s] == [0.20, 0.60, 0.20]


def test_parse_scenario_text_labels(tmp_path):
    s = bd.parse_scenario_targets(_write_md(tmp_path, _MD_TEXT_LABELS))
    assert [r["key"] for r in s] == ["bear", "base", "bull"]
    assert [r["target"] for r in s] == [90.0, 105.0, 120.0]
    assert [r["prob"] for r in s] == [0.20, 0.60, 0.20]


def test_parse_scenario_defaults_probs_when_absent(tmp_path):
    s = bd.parse_scenario_targets(_write_md(tmp_path, _MD_NO_PROB))
    assert [r["target"] for r in s] == [420.0, 620.0, 750.0]
    assert [r["prob"] for r in s] == [0.20, 0.60, 0.20]
    assert all(r["prob_default"] for r in s)


def test_parse_scenario_ignores_decoy_tables(tmp_path):
    assert bd.parse_scenario_targets(_write_md(tmp_path, _MD_DECOYS)) == []


def test_parse_scenario_missing_file(tmp_path):
    assert bd.parse_scenario_targets(tmp_path / "nope.md") == []


def _patch_store(monkeypatch, tmp_path, ticker, close, dates=("2026-07-18",)):
    """Point build_docs at a temp price store holding one ticker."""
    monkeypatch.setattr(bd, "PRICES_DIR", tmp_path)
    bars = [{"date": d, "open": close - 1, "high": close + 1, "low": close - 2,
             "close": close, "volume": 1_000_000, "div": None, "split": None}
            for d in dates]
    prices.write_store(ticker, bars, tmp_path)


# Kept under the old name so the many existing call sites read unchanged.
_patch_kline = _patch_store


def test_current_price_reads_latest_close(monkeypatch, tmp_path):
    _patch_store(monkeypatch, tmp_path, "xyz", 202.81)
    assert bd._current_price("xyz") == (202.81, "2026-07-18")


def test_current_price_uses_the_newest_bar(monkeypatch, tmp_path):
    monkeypatch.setattr(bd, "PRICES_DIR", tmp_path)
    prices.write_store("xyz", [
        {"date": "2026-07-17", "open": 90, "high": 95, "low": 89, "close": 91,
         "volume": 1, "div": None, "split": None},
        {"date": "2026-07-18", "open": 91, "high": 99, "low": 90, "close": 98,
         "volume": 1, "div": None, "split": None},
    ], tmp_path)
    assert bd._current_price("xyz") == (98.0, "2026-07-18")


def test_current_price_missing_returns_none(monkeypatch, tmp_path):
    monkeypatch.setattr(bd, "PRICES_DIR", tmp_path)
    assert bd._current_price("absent") is None


def test_target_price_block_renders_and_recomputes(monkeypatch, tmp_path):
    md = _write_md(tmp_path, _MD_EMOJI)
    _patch_kline(monkeypatch, tmp_path, "nvda", 200.0)
    out = bd.target_price_block("nvda", md, "zh")
    assert "目標價與隱含報酬率" in out
    # implied return recomputed against the live $200 price, not the report's.
    assert "-10.0%" in out          # 180/200 - 1
    assert "+150.0%" in out         # 500/200 - 1
    # weighted target = .15*180 + .60*300 + .25*500 = 332.0
    assert "$332.00" in out
    # weighted value column = probability × target (base = .60*300 = 180)
    assert "$180.00" in out


def test_target_price_block_english_headers(monkeypatch, tmp_path):
    md = _write_md(tmp_path, _MD_EMOJI)
    _patch_kline(monkeypatch, tmp_path, "nvda", 200.0)
    out = bd.target_price_block("nvda", md, "en")
    assert "Price Target & Implied Return" in out
    assert "| 🟡 Base |" in out


def test_target_price_block_default_prob_note(monkeypatch, tmp_path):
    md = _write_md(tmp_path, _MD_NO_PROB)
    _patch_kline(monkeypatch, tmp_path, "soxx", 500.0)
    out = bd.target_price_block("soxx", md, "zh")
    assert "預設" in out  # honest note about defaulted weights


def test_target_price_block_empty_without_kline(monkeypatch, tmp_path):
    md = _write_md(tmp_path, _MD_EMOJI)
    monkeypatch.setattr(bd, "PRICES_DIR", tmp_path)  # empty store
    assert bd.target_price_block("nvda", md, "zh") == ""


def test_target_price_block_empty_without_scenarios(monkeypatch, tmp_path):
    md = _write_md(tmp_path, _MD_DECOYS)
    _patch_kline(monkeypatch, tmp_path, "nvda", 200.0)
    assert bd.target_price_block("nvda", md, "zh") == ""


def test_target_price_block_none_path():
    assert bd.target_price_block("nvda", None, "zh") == ""


# ── derived chart payload ────────────────────────────────────────────────────
def _store_series(monkeypatch, tmp_path, ticker, n):
    """Write `n` consecutive daily bars for a ticker into a temp store."""
    monkeypatch.setattr(bd, "PRICES_DIR", tmp_path)
    start = date(2020, 1, 1)
    bars = [{"date": (start + timedelta(days=i)).isoformat(),
             "open": 100 + i, "high": 102 + i, "low": 98 + i, "close": 101 + i,
             "volume": 1_000_000 + i, "div": None, "split": None}
            for i in range(n)]
    prices.write_store(ticker, bars, tmp_path)
    return bars


def test_kline_payload_shape_matches_what_the_widget_consumes(monkeypatch, tmp_path):
    _store_series(monkeypatch, tmp_path, "amd", 5)
    data = json.loads(bd.kline_payload("amd"))
    assert data["ticker"] == "AMD"
    assert data["currency"] == "USD"
    # "updated" describes the data, not the build date, so a stale store reads
    # as stale rather than as fresh.
    assert data["updated"] == data["bars"][-1]["t"]
    assert set(data["bars"][0]) == {"t", "o", "h", "l", "c", "v"}


def test_kline_payload_caps_at_the_computed_window(monkeypatch, tmp_path):
    _store_series(monkeypatch, tmp_path, "amd", 1500)
    bars = json.loads(bd.kline_payload("amd"))["bars"]
    assert len(bars) == bd.kline_payload_bars()


def test_payload_window_covers_visible_lookback_and_retention(monkeypatch):
    """The as-of allowance is what keeps MA200 defined across the whole 360-bar
    view on the *oldest published* report. Without it a report at the far end of
    retention loses the overlay over its earliest bars."""
    monkeypatch.setattr(bd, "RETENTION_DAYS", 120)
    allowance = bd.kline_as_of_allowance()
    assert allowance >= 80          # ~120 calendar days of trading sessions
    assert bd.kline_payload_bars() == bd.KLINE_VISIBLE_BARS + allowance + bd.KLINE_LOOKBACK_BARS

    # The load-bearing property: after truncating to the oldest publishable date,
    # enough bars remain for a full 360-bar view *plus* the 200-bar MA lookback.
    remaining = bd.kline_payload_bars() - allowance
    assert remaining >= bd.KLINE_VISIBLE_BARS + bd.KLINE_LOOKBACK_BARS


def test_payload_window_is_bounded_when_retention_is_disabled(monkeypatch):
    monkeypatch.setattr(bd, "RETENTION_DAYS", 0)
    assert bd.kline_as_of_allowance() == bd.KLINE_MAX_AS_OF_BARS


def test_payload_window_shrinks_with_a_shorter_retention(monkeypatch):
    monkeypatch.setattr(bd, "RETENTION_DAYS", 30)
    short = bd.kline_payload_bars()
    monkeypatch.setattr(bd, "RETENTION_DAYS", 120)
    assert bd.kline_payload_bars() > short


def _store_weekday_series(monkeypatch, tmp_path, ticker, n):
    """`n` bars on weekdays only — a real trading calendar has ~5 sessions per
    week, so sizing must not be validated against a 7-day-a-week series."""
    monkeypatch.setattr(bd, "PRICES_DIR", tmp_path)
    bars, d, i = [], date(2018, 1, 1), 0
    while len(bars) < n:
        if d.weekday() < 5:
            bars.append({"date": d.isoformat(), "open": 100 + i, "high": 102 + i,
                         "low": 98 + i, "close": 101 + i, "volume": 1_000_000,
                         "div": None, "split": None})
            i += 1
        d += timedelta(days=1)
    prices.write_store(ticker, bars, tmp_path)
    return bars


def test_old_report_keeps_ma200_across_the_full_visible_range(monkeypatch, tmp_path):
    """End-to-end version of the above, against a real payload and a real as-of:
    a report at the retention limit must still leave 360 + 200 bars after clipping."""
    monkeypatch.setattr(bd, "RETENTION_DAYS", 120)
    _store_weekday_series(monkeypatch, tmp_path, "amd", 2000)
    bars = json.loads(bd.kline_payload("amd"))["bars"]

    # Oldest publishable report: 120 calendar days back from the newest bar.
    newest = date.fromisoformat(bars[-1]["t"])
    as_of = (newest - timedelta(days=120)).isoformat()
    kept = [b for b in bars if b["t"] <= as_of]

    assert len(kept) >= bd.KLINE_VISIBLE_BARS + bd.KLINE_LOOKBACK_BARS, (
        f"only {len(kept)} bars survive as-of {as_of}; MA200 would be undefined "
        f"over part of the 360-bar view"
    )


def test_kline_payload_keeps_the_newest_bars(monkeypatch, tmp_path):
    written = _store_series(monkeypatch, tmp_path, "amd", 900)
    bars = json.loads(bd.kline_payload("amd"))["bars"]
    assert bars[-1]["t"] == written[-1]["date"]


def test_kline_payload_none_without_store(monkeypatch, tmp_path):
    monkeypatch.setattr(bd, "PRICES_DIR", tmp_path)
    assert bd.kline_payload("absent") is None


def test_kline_payload_maps_taiwan_currency(monkeypatch, tmp_path):
    _store_series(monkeypatch, tmp_path, "2330.tw", 3)
    assert json.loads(bd.kline_payload("2330.tw"))["currency"] == "TWD"


def test_write_kline_payload_writes_and_is_idempotent(monkeypatch, tmp_path):
    _store_series(monkeypatch, tmp_path, "amd", 5)
    dst = tmp_path / "out"
    assert bd.write_kline_payload("amd", dst) is True
    first = (dst / "kline.json").read_text(encoding="utf-8")
    assert bd.write_kline_payload("amd", dst) is True
    assert (dst / "kline.json").read_text(encoding="utf-8") == first


def test_write_kline_payload_skips_when_no_data(monkeypatch, tmp_path):
    monkeypatch.setattr(bd, "PRICES_DIR", tmp_path)
    dst = tmp_path / "out"
    assert bd.write_kline_payload("absent", dst) is False
    assert not (dst / "kline.json").exists()


# ── kline_block() attributes ─────────────────────────────────────────────────
def test_kline_block_defaults_to_a_page_relative_src(monkeypatch, tmp_path):
    _store_series(monkeypatch, tmp_path, "amd", 5)
    out = bd.kline_block("amd")
    assert 'class="kline-widget"' in out
    assert 'data-ticker="AMD"' in out
    assert 'data-src="kline.json"' in out
    # No as-of on the live index chart.
    assert "data-as-of" not in out


def test_kline_block_report_page_variant(monkeypatch, tmp_path):
    _store_series(monkeypatch, tmp_path, "amd", 5)
    out = bd.kline_block("amd", src="../kline.json",
                         as_of="2026-07-31", ma="30+,60+,200")
    # Report bodies are served one level deeper than the ticker index.
    assert 'data-src="../kline.json"' in out
    assert 'data-as-of="2026-07-31"' in out
    assert 'data-ma="30+,60+,200"' in out


def test_kline_block_empty_without_store(monkeypatch, tmp_path):
    monkeypatch.setattr(bd, "PRICES_DIR", tmp_path)
    assert bd.kline_block("absent") == ""


def test_report_chart_block_only_for_technical_reports(monkeypatch, tmp_path):
    _store_series(monkeypatch, tmp_path, "amd", 5)
    tech = Path("technical_analysis_2026-07-31_gemini.md")
    fund = Path("fundamental_analysis_2026-07-31_gemini.md")
    out = bd.report_chart_block("amd", tech)
    assert 'data-as-of="2026-07-31"' in out
    assert 'data-src="../kline.json"' in out
    assert f'data-ma="{bd.REPORT_MA}"' in out
    assert bd.report_chart_block("amd", fund) == ""


def test_report_chart_block_undated_report_has_no_as_of(monkeypatch, tmp_path):
    _store_series(monkeypatch, tmp_path, "amd", 5)
    out = bd.report_chart_block("amd", Path("technical_analysis_latest.md"))
    assert out and "data-as-of" not in out


# ── legacy chart embeds ──────────────────────────────────────────────────────
_LEGACY_REPORT = """---
title: "AMD 技術分析 2026-08-03"
date: 2026-08-03
---

<details markdown="1">
<summary>📊 靜態圖表 (點擊展開)</summary>

![Technical Chart](technical_chart_2026-08-03.png)

</details>

<html>
<head><meta charset="utf-8" /></head>
<body>
    <div style="height:500px; width:100%;"><script src="https://cdn.plot.ly/plotly-3.7.0.min.js"></script>
    <div id="candlestick-chart" class="plotly-graph-div"></div>
    <script>Plotly.newPlot("candlestick-chart", [{"close": [1, 2, 3]}]);</script></div>
</body>
</html>

## 一、趨勢判斷

The report text.
"""


def test_strip_legacy_chart_embed_removes_png_and_plotly():
    out = bd.strip_legacy_chart_embed(_LEGACY_REPORT)
    assert "technical_chart_" not in out
    assert "candlestick-chart" not in out
    assert "plot.ly" not in out
    assert "<html>" not in out
    # The report itself survives intact.
    assert "## 一、趨勢判斷" in out
    assert "The report text." in out
    assert out.startswith("---\n")


def test_strip_legacy_chart_embed_is_idempotent():
    once = bd.strip_legacy_chart_embed(_LEGACY_REPORT)
    assert bd.strip_legacy_chart_embed(once) == once


def test_strip_legacy_chart_embed_leaves_clean_reports_alone():
    clean = "---\ndate: 2026-08-03\n---\n\n## Heading\n\nBody.\n"
    assert bd.strip_legacy_chart_embed(clean) == clean


# ── display math ────────────────────────────────────────────────────────────

def test_display_math_marks_an_own_line_equation_and_escapes_tex_specials():
    text = ("**逐步演算**：\n$$\\text{MOS} = \\frac{\\$58.90 - \\$58.60}{\\$58.90} = 0.5%$$\n"
            "- $$x_1 \\times 2$$\n")
    out = bd.display_math(text)
    assert "$$" not in out
    assert "\\(\\displaystyle \\text{MOS} = \\frac{\\$58.90 - \\$58.60}{\\$58.90} = 0.5\\%\\)" in out
    assert "- \\(\\displaystyle x_1 \\times 2\\)" in out     # a list item of its own


def test_display_math_keeps_a_mid_sentence_span_inline_and_joins_lines():
    out = bd.display_math("價值 $$a + b$$ 為合計。\n\n$$\\begin{aligned}\na &= 1 \\\\\nb &= 2\n\\end{aligned}$$\n")
    assert "價值 \\(a + b\\) 為合計。" in out
    assert "\\(\\displaystyle \\begin{aligned} a &= 1 \\\\ b &= 2 \\end{aligned}\\)" in out


# RKLB 2026-10-28 §8.3: the nine-step DCF derivation, written as inline $ … $.
_RKLB_STEPS = (
    "1. **營收** = $\\$890.0\\text{M} \\times (1 + 38.0\\%) = \\mathbf{\\$1,228.2M}$\n"
    "3. **稅** = 虧損年度以累積 NOL 抵減，計為 $\\mathbf{\\$0.0M}$\n"
    "9. **折現因子** = $1 \\div (1 + 0.1235)^1 = \\mathbf{0.890}$ $\\rightarrow$ "
    "**PV** = $-\\$213.4\\text{M} \\times 0.890 = \\mathbf{-\\$189.9M}$\n"
)


def test_display_math_converts_inline_dollar_math():
    out = bd.display_math(_RKLB_STEPS)
    assert "1. **營收** = \\(\\$890.0\\text{M} \\times (1 + 38.0\\%) = \\mathbf{\\$1{,}228.2M}\\)" in out
    assert "計為 \\(\\mathbf{\\$0.0M}\\)" in out
    assert ("= \\(1 \\div (1 + 0.1235)^1 = \\mathbf{0.890}\\) \\(\\rightarrow\\) "
            "**PV** = \\(-\\$213.4\\text{M} \\times 0.890 = \\mathbf{-\\$189.9M}\\)") in out
    # Every math dollar was consumed; only escaped ones (\\$, inside TeX) remain.
    assert "$" not in out.replace("\\$", "")


def test_display_math_braces_thousands_separators():
    out = bd.display_math("= $\\$1,228.2\\text{M} \\times 2 = \\mathbf{\\$2,456.4M}$, $f(1,2) \\times 3$\n")
    assert "\\$1{,}228.2" in out and "\\$2{,}456.4M" in out
    assert "f(1,2)" in out                                   # an argument list keeps its comma


def test_display_math_leaves_a_double_backtick_code_span_alone():
    text = "例：`` $$\\frac{1}{2}$$ `` 與 ``a`b``\n"
    assert bd.display_math(text) == text


def test_display_math_escapes_a_percent_after_a_row_break():
    """In "a \\\\% b" the backslashes are a row break; the % is still bare."""
    out = bd.display_math("$$\\begin{aligned} a &= 1 \\\\% b \\end{aligned}$$\n")
    assert "\\\\\\%" in out


def test_display_math_escapes_an_ampersand_in_text_even_in_an_environment():
    out = bd.display_math("$$\\begin{aligned} \\text{D&A} &= 1 \\end{aligned}$$\n")
    assert "\\text{D\\&A} &= 1" in out


def test_display_math_escapes_an_ampersand_outside_an_environment():
    out = bd.display_math("EBITDA = $\\$12.75\\text{B} + \\text{D&A } \\$0.76\\text{B}$\n")
    assert "\\text{D\\&A }" in out


@pytest.mark.parametrize("prose", [
    "現價 $58.60，目標價 $70.00，上行 19%。",
    "區間 $45 – $60 之間",
    "成本 $1.2B 與 $3.4B (\\text 未閉合",       # backslash, but a space before the closing $
    "價格 $5 \\times 2 $6",                       # closing $ followed by a digit
])
def test_display_math_leaves_prose_prices_alone(prose):
    assert bd.display_math(prose) == prose


def test_display_math_renders_markdown_to_arithmatex_spans():
    """End to end through Python-Markdown with the site's arithmatex config:
    each step becomes one span whose TeX survives Markdown's escapes."""
    markdown = pytest.importorskip("markdown")
    html = markdown.markdown(bd.display_math(_RKLB_STEPS), extensions=["pymdownx.arithmatex"],
                             extension_configs={"pymdownx.arithmatex": {
                                 "generic": True, "inline_syntax": ["round"], "block_syntax": ["square"]}})
    assert html.count('class="arithmatex"') == 5
    assert "\\(\\$890.0\\text{M} \\times (1 + 38.0\\%) = \\mathbf{\\$1{,}228.2M}\\)" in html
    assert "<li>" in html                                    # the numbered list survives


def test_display_math_leaves_code_and_prices_alone():
    text = "```\n$$1 + 1$$\n```\n現價 $58.60，目標 $70。`$$x$$`\n"
    assert bd.display_math(text) == text


# ── lists after a paragraph line ───────────────────────────────────────────

def test_separate_lists_breaks_a_list_off_its_label_line():
    text = "**逐步演算**：\n1. 營收\n2. EBIT\n\n說明：\n- a\n- b\n"
    assert bd.separate_lists(text) == "**逐步演算**：\n\n1. 營收\n2. EBIT\n\n說明：\n\n- a\n- b\n"


@pytest.mark.parametrize("text", [
    "---\ntitle: x\nlevels:\n- 1\n---\n",            # front matter
    "```\nlabel\n- not a list\n```\n",               # fenced code
    "- a\n- b\n  continued\n- c\n",                  # already a list
    "| a |\n- b\n",                                     # after a table row
    "> quote\n- b\n",
    "# 標題\n- b\n",
    "價格 -5% 與\n-5% 下跌\n",                          # "-5%" is not an item
])
def test_separate_lists_leaves_other_blocks_alone(text):
    assert bd.separate_lists(text) == text


def test_separate_lists_tracks_fence_length():
    """A ``` line inside a ```` fence is content: no blank line goes into the
    code, and the list after the real close is still separated."""
    text = "````\n```\nlabel\n- in code\n````\nlabel\n- item\n"
    assert bd.separate_lists(text) == "````\n```\nlabel\n- in code\n````\nlabel\n\n- item\n"


def test_rklb_nine_steps_render_as_a_list():
    markdown = pytest.importorskip("markdown")
    html = markdown.markdown(bd.separate_lists(bd.display_math(_RKLB_STEPS.replace("1. ", "**逐步演算**：\n1. ", 1))),
                             extensions=["pymdownx.arithmatex"],
                             extension_configs={"pymdownx.arithmatex": {
                                 "generic": True, "inline_syntax": ["round"], "block_syntax": ["square"]}})
    assert html.count("<li>") == 3 and "<ol" in html


def test_copy_file_swaps_a_legacy_embed_for_the_widget(monkeypatch, tmp_path):
    _store_series(monkeypatch, tmp_path, "amd", 5)
    monkeypatch.setattr(bd, "ROOT", tmp_path)  # copy_file logs paths relative to ROOT
    src = tmp_path / "technical_analysis_2026-07-31_gemini.md"
    src.write_text(_LEGACY_REPORT, encoding="utf-8")
    dst = tmp_path / "out" / src.name

    bd.copy_file(src, dst, extra_meta=bd.SEARCH_EXCLUDE_META,
                 chart_block=bd.report_chart_block("amd", src))
    out = dst.read_text(encoding="utf-8")

    assert "candlestick-chart" not in out and "technical_chart_" not in out
    assert 'class="kline-widget"' in out
    assert 'data-as-of="2026-07-31"' in out
    # Front matter still leads the file, or MkDocs won't parse it.
    assert out.startswith("---\n")
    # The widget precedes the report body.
    assert out.index("kline-widget") < out.index("## 一、趨勢判斷")


def test_copy_file_without_chart_block_is_unchanged_behaviour(monkeypatch, tmp_path):
    monkeypatch.setattr(bd, "ROOT", tmp_path)
    src = tmp_path / "technical_analysis_2026-07-31_gemini.md"
    src.write_text(_LEGACY_REPORT, encoding="utf-8")
    dst = tmp_path / "out" / src.name
    bd.copy_file(src, dst, extra_meta=bd.SEARCH_EXCLUDE_META)
    out = dst.read_text(encoding="utf-8")
    assert "kline-widget" not in out
    # Legacy markup is stripped regardless — the pipeline no longer emits it and
    # the Plotly CDN embed is dead weight on the page.
    assert "candlestick-chart" not in out


# ── front matter → header table ──────────────────────────────────────────────

_REPORT_FM = (
    '---\n'
    'title: "AMD 基本面深度分析 2026-07-28"\n'
    'date: 2026-07-28\n'
    'ticker: AMD\n'
    'generated_by: Google Gemini API (scripts/generate_analysis.py)\n'
    '---\n'
    '\n'
    '# AMD 基本面深度分析報告\n'
)


def test_split_frontmatter_separates_yaml_and_body():
    yaml_body, body = bd.split_frontmatter(_REPORT_FM)
    assert yaml_body.startswith('title: "AMD')
    assert body.lstrip("\n").startswith("# AMD")


def test_split_frontmatter_noop_without_block():
    assert bd.split_frontmatter("# Title\n") == ("", "# Title\n")


def test_frontmatter_table_renders_rows():
    table = bd.frontmatter_table(bd.split_frontmatter(_REPORT_FM)[0])
    assert table.startswith("| | |\n|---|---|\n")
    assert "| **title** | AMD 基本面深度分析 2026-07-28 |" in table  # quotes stripped
    assert "| **ticker** | AMD |" in table
    assert "| **generated_by** | Google Gemini API (scripts/generate_analysis.py) |" in table


def test_frontmatter_table_skips_nested_and_escapes_pipes():
    table = bd.frontmatter_table("search:\n  exclude: true\n# note\nlabel: a | b\n")
    assert "exclude" not in table  # nested key is not a scalar field
    assert "note" not in table
    assert r"| **label** | a \| b |" in table


def test_frontmatter_table_empty_without_fields():
    assert bd.frontmatter_table("search:\n  exclude: true\n") == ""


def test_copy_file_merges_meta_into_single_block(monkeypatch, tmp_path):
    monkeypatch.setattr(bd, "ROOT", tmp_path)  # copy_file logs paths relative to ROOT
    src = tmp_path / "r.md"
    src.write_text(_REPORT_FM, encoding="utf-8")
    dst = tmp_path / "out" / "r.md"
    bd.copy_file(src, dst, extra_meta=bd.SEARCH_EXCLUDE_META)
    out = dst.read_text(encoding="utf-8")
    # Exactly one front-matter block, so MkDocs strips it instead of rendering
    # the report's own block as body text.
    assert out.count("\n---\n") == 1
    assert out.startswith("---\nsearch:\n  exclude: true\ntitle: ")
    assert "| **ticker** | AMD |" in out


def test_copy_file_without_meta_leaves_frontmatter_alone(monkeypatch, tmp_path):
    monkeypatch.setattr(bd, "ROOT", tmp_path)
    src = tmp_path / "r.md"
    src.write_text(_REPORT_FM, encoding="utf-8")
    dst = tmp_path / "out" / "r.md"
    bd.copy_file(src, dst)
    assert dst.read_text(encoding="utf-8") == _REPORT_FM


# ── static chart embed ───────────────────────────────────────────────────────

_LEGACY_EMBED = (
    "<details>\n"
    "<summary>📊 靜態圖表 (點擊展開)</summary>\n"
    '<img src="technical_chart_2026-07-28.png" alt="Technical Chart" style="max-width:100%;">\n'
    "</details>\n"
)


def test_fix_static_chart_embed_converts_to_markdown_image():
    out = bd.fix_static_chart_embed(_LEGACY_EMBED)
    assert out == (
        '<details markdown="1">\n'
        "<summary>📊 靜態圖表 (點擊展開)</summary>\n"
        "\n"
        "![Technical Chart](technical_chart_2026-07-28.png)\n"
        "\n"
        "</details>\n"
    )


def test_fix_static_chart_embed_is_idempotent():
    once = bd.fix_static_chart_embed(_LEGACY_EMBED)
    assert bd.fix_static_chart_embed(once) == once


def test_fix_static_chart_embed_leaves_absolute_sources():
    html = '<img src="https://cdn.example.com/x.png" alt="Remote">'
    assert bd.fix_static_chart_embed(html) == html


def test_fix_static_chart_embed_noop_without_images():
    assert bd.fix_static_chart_embed("# Title\n") == "# Title\n"


# ── Market Data section ──────────────────────────────────────────────────────

def _store(monkeypatch, tmp_path, *keys, bars=40, start=date(2026, 1, 1)):
    """A temp price store holding `keys`, each with a rising `bars`-day series.

    Points FUNDAMENTALS_DIR at nothing: published_price_keys() goes through
    market_data_keys(), which unions both stores, so leaving the real
    data/fundamentals/ in play would make these assertions depend on it.
    """
    monkeypatch.setattr(bd, "PRICES_DIR", tmp_path)
    monkeypatch.setattr(bd, "FUNDAMENTALS_DIR", tmp_path / "__no_fundamentals__")
    bd._FUND_ROWS_CACHE.clear()
    for key in keys:
        series = [{"date": (start + timedelta(days=i)).isoformat(),
                   "open": 100.0 + i, "high": 101.0 + i, "low": 99.0 + i,
                   "close": 100.0 + i, "volume": 1_000_000, "div": None, "split": None}
                  for i in range(bars)]
        prices.write_store(key, series, tmp_path)


def test_price_keys_lists_the_store_and_keeps_dotted_names(monkeypatch, tmp_path):
    _store(monkeypatch, tmp_path, "nvda", "2330.tw")
    assert bd.price_keys() == ["2330.tw", "nvda"]


def test_price_keys_empty_when_the_store_is_absent(monkeypatch, tmp_path):
    monkeypatch.setattr(bd, "PRICES_DIR", tmp_path / "nope")
    assert bd.price_keys() == []


def test_published_price_keys_honours_sample_mode(monkeypatch, tmp_path):
    _store(monkeypatch, tmp_path, "aaa", "bbb", "ccc")
    monkeypatch.setattr(bd, "SAMPLE_BUILD", True)
    monkeypatch.setattr(bd, "SAMPLE_LIMIT", 2)
    monkeypatch.setattr(bd, "SAMPLE_TICKERS", [])
    assert bd.published_price_keys() == ["aaa", "bbb"]


def test_published_price_keys_drops_stores_with_no_bars(monkeypatch, tmp_path):
    """A ticker added to data/prices/ before the first update_prices.py run leaves
    a header-only CSV. build_market_data() writes no page for it, so listing it
    here would point every report page at a page that doesn't exist."""
    _store(monkeypatch, tmp_path, "nvda")
    (tmp_path / "empty.csv").write_text("date,open,high,low,close,volume,div,split\n",
                                        encoding="utf-8")
    assert bd.price_keys() == ["empty", "nvda"]      # the file is there…
    assert bd.published_price_keys() == ["nvda"]     # …but it is not published


def test_published_price_keys_follows_the_sample_ticker_allowlist(monkeypatch, tmp_path):
    """A sample build must publish price pages for the same names the report
    pages cover, or the cross-link is silently dropped from every one of them."""
    _store(monkeypatch, tmp_path, "aaa", "bbb", "ccc")
    monkeypatch.setattr(bd, "SAMPLE_BUILD", True)
    monkeypatch.setattr(bd, "SAMPLE_LIMIT", 3)
    monkeypatch.setattr(bd, "SAMPLE_TICKERS", ["ccc"])
    assert bd.published_price_keys() == ["ccc"]


def test_full_price_payload_carries_the_whole_store(monkeypatch, tmp_path):
    """Unlike kline.json this is not windowed — the 10Y range button needs it all."""
    _store(monkeypatch, tmp_path, "nvda", bars=30)
    bars = prices.load_store("nvda", tmp_path)
    payload = json.loads(bd.full_price_payload("nvda", bars))
    assert payload["ticker"] == "NVDA"
    assert payload["currency"] == "USD"
    assert len(payload["bars"]) == 30
    assert payload["updated"] == payload["bars"][-1]["t"]
    assert set(payload["bars"][0]) == {"t", "o", "h", "l", "c", "v"}


def test_analytics_payload_holds_every_series_the_widget_asks_for(monkeypatch, tmp_path):
    _store(monkeypatch, tmp_path, "nvda", bars=40)
    bars = prices.load_store("nvda", tmp_path)
    payload = json.loads(bd.analytics_payload("nvda", bars))
    # The data-series values in pchart_block() must all resolve.
    for key in ("drawdown", "volatility", "histogram"):
        assert payload[key], key
    assert payload["summary"]["bars"] == 40


def test_pct_cell_colours_by_sign():
    assert bd._pct_cell(3.456) == '<span class="pos">+3.46%</span>'
    assert bd._pct_cell(-3.456) == '<span class="neg">-3.46%</span>'
    assert bd._pct_cell(None) == "—"


def test_pct_plain_keeps_the_suffix_inside_the_helper():
    """A flat 52-week band gives range_position=None, a one-bar store gives
    volatility=None; both cells must read '—', not '—%'."""
    assert bd._pct_plain(71.6) == "71.60%"
    assert bd._pct_plain(77.0, 0) == "77%"
    assert bd._pct_plain(None) == "—"


def test_compact_volume_scales():
    assert bd._compact_volume(1_234_567_890) == "1.23B"
    assert bd._compact_volume(45_600_000) == "45.60M"
    assert bd._compact_volume(789) == "789"
    assert bd._compact_volume(None) == "—"


def test_heat_class_scales_with_magnitude_and_sign():
    assert bd._heat_class(0.5) == "g1"
    assert bd._heat_class(-0.5) == "r1"
    assert bd._heat_class(12.0) == "g4"
    assert bd._heat_class(-12.0) == "r4"
    assert bd._heat_class(None) == ""


def _both_stores(monkeypatch, tmp_path, *keys, bars=800, periods=8):
    """Both committed stores, holding the same tickers — the shape a real
    Market Data page is built from.

    The price series starts before the first reported quarter and runs past the
    last, because every valuation multiple joins a fundamentals row to the close
    on the day that period ended: a price store that misses those dates yields
    no P/E at all.
    """
    _store(monkeypatch, tmp_path / "prices", *keys, bars=bars,
           start=date(2024, 1, 1))
    _fund_store(monkeypatch, tmp_path / "fundamentals", *keys, periods=periods)
    # Each fixture blanks the *other* store so its own assertions are
    # deterministic; asking for both means putting both back.
    monkeypatch.setattr(bd, "PRICES_DIR", tmp_path / "prices")
    monkeypatch.setattr(bd, "FUNDAMENTALS_DIR", tmp_path / "fundamentals")
    bd._FUND_ROWS_CACHE.clear()


def test_build_market_data_writes_pages_payloads_and_downloads(monkeypatch, tmp_path):
    _both_stores(monkeypatch, tmp_path, "nvda", "amd")
    monkeypatch.setattr(bd, "DOCS", tmp_path / "docs")
    monkeypatch.setattr(bd, "ROOT", tmp_path)
    bd.build_market_data(lang="en")

    out = tmp_path / "docs" / "data"
    assert (out / "index.md").exists()
    assert (out / "market_data.zip").exists()
    for key in ("nvda", "amd"):
        assert (out / key / "index.md").exists()
        assert (out / key / "prices.json").exists()
        assert (out / key / "analytics.json").exists()
        assert (out / key / "fundamentals.json").exists()
        # The raw CSVs are the point of the section — both land next to the page,
        # under names that keep the ticker and say which table they are.
        assert (out / key / f"{key}.csv").exists()
        assert (out / key / f"{key}_financials.csv").exists()

    index = (out / "index.md").read_text(encoding="utf-8")
    # Index links reach one directory down; the ticker page links alongside.
    assert "[Prices](nvda/nvda.csv)" in index
    assert "[Financials](nvda/nvda_financials.csv)" in index
    # Pages are linked as .md so mkdocs --strict can verify the target.
    assert "[NVDA](nvda/index.md)" in index

    page = (out / "nvda" / "index.md").read_text(encoding="utf-8")
    assert "[**nvda.csv**](nvda.csv)" in page
    assert "[**nvda_financials.csv**](nvda_financials.csv)" in page

    manifest = json.loads((out / "index.json").read_text(encoding="utf-8"))
    assert manifest["count"] == 2
    assert manifest["price_columns"] == list(prices.FIELDS)
    assert {t["ticker"] for t in manifest["tickers"]} == {"NVDA", "AMD"}


def test_market_data_page_is_one_page_of_tabs(monkeypatch, tmp_path):
    """The merge's whole point: price and fundamentals for one ticker on one
    page, rather than two pages cross-linking at each other."""
    _both_stores(monkeypatch, tmp_path, "nvda")
    monkeypatch.setattr(bd, "DOCS", tmp_path / "docs")
    monkeypatch.setattr(bd, "ROOT", tmp_path)
    bd.build_market_data(lang="en")

    page = (tmp_path / "docs" / "data" / "nvda" / "index.md").read_text(encoding="utf-8")
    for key in ("md_tab_overview", "md_tab_price", "md_tab_financials",
                "md_tab_valuation", "md_tab_intrinsic", "md_tab_data"):
        assert f'=== "{bd.t("en", key)}"' in page, key
    # Both halves' charts are on it.
    assert 'data-src="analytics.json"' in page
    assert 'data-src="fundamentals.json"' in page
    # The tab bar is styled off this hook and must sit immediately before the
    # set, so the count in it has to match the tabs actually emitted.
    assert '<div class="tabcue">' in page
    assert "<b>6 tabs</b>" in page


def test_market_data_page_drops_the_tabs_it_has_no_store_for(monkeypatch, tmp_path):
    """An ETF has prices and no SEC filings; the page shows what it has rather
    than four charts reading 'unavailable'."""
    _store(monkeypatch, tmp_path / "prices", "spy")
    monkeypatch.setattr(bd, "DOCS", tmp_path / "docs")
    monkeypatch.setattr(bd, "ROOT", tmp_path)
    bd.build_market_data(lang="en")

    page = (tmp_path / "docs" / "data" / "spy" / "index.md").read_text(encoding="utf-8")
    assert f'=== "{bd.t("en", "md_tab_price")}"' in page
    assert f'=== "{bd.t("en", "md_tab_financials")}"' not in page
    assert f'=== "{bd.t("en", "md_tab_valuation")}"' not in page
    assert "price data only" in page
    # The hint counts what was emitted, not a fixed five.
    assert "<b>3 tabs</b>" in page


def test_market_data_keys_unions_both_stores(monkeypatch, tmp_path):
    """A ticker in either store gets a page; sampling happens once, over the
    union, so the two halves can never cover different names."""
    _store(monkeypatch, tmp_path / "prices", "nvda", "spy")
    _fund_store(monkeypatch, tmp_path / "fundamentals", "nvda", "amzn")
    monkeypatch.setattr(bd, "PRICES_DIR", tmp_path / "prices")
    monkeypatch.setattr(bd, "FUNDAMENTALS_DIR", tmp_path / "fundamentals")
    bd._FUND_ROWS_CACHE.clear()
    assert bd.market_data_keys() == ["amzn", "nvda", "spy"]


def test_market_data_zip_is_deterministic(monkeypatch, tmp_path):
    """Non-deterministic bytes would rewrite a multi-MB file on every build."""
    _both_stores(monkeypatch, tmp_path, "nvda")
    first = bd._store_zip_bytes(["nvda"], ["nvda"])
    assert bd._store_zip_bytes(["nvda"], ["nvda"]) == first
    # Namespaced, because a ticker has a CSV in each store.
    import io
    import zipfile
    names = zipfile.ZipFile(io.BytesIO(first)).namelist()
    assert names == ["prices/nvda.csv", "fundamentals/nvda.csv"]


def test_build_market_data_zh_links_to_the_english_downloads(monkeypatch, tmp_path):
    """Downloads are language-neutral, so ZH points at the EN copy rather than
    duplicating several megabytes of CSV."""
    _both_stores(monkeypatch, tmp_path, "nvda")
    monkeypatch.setattr(bd, "DOCS_ZH", tmp_path / "docs" / "zh")
    monkeypatch.setattr(bd, "ROOT", tmp_path)
    bd.build_market_data(lang="zh")

    out = tmp_path / "docs" / "zh" / "data"
    assert not (out / "nvda" / "nvda.csv").exists()
    assert not (out / "market_data.zip").exists()
    # …but the chart payloads are local, so the ZH page renders under mkdocs serve.
    assert (out / "nvda" / "prices.json").exists()
    assert (out / "nvda" / "fundamentals.json").exists()
    body = (out / "nvda" / "index.md").read_text(encoding="utf-8")
    assert f"{bd.SITE_BASE}/data/nvda/nvda.csv" in body
    assert f"{bd.SITE_BASE}/data/nvda/nvda_financials.csv" in body


def test_build_market_data_handles_an_empty_store(monkeypatch, tmp_path):
    monkeypatch.setattr(bd, "PRICES_DIR", tmp_path / "empty")
    monkeypatch.setattr(bd, "FUNDAMENTALS_DIR", tmp_path / "empty")
    bd._FUND_ROWS_CACHE.clear()
    monkeypatch.setattr(bd, "DOCS", tmp_path / "docs")
    monkeypatch.setattr(bd, "ROOT", tmp_path)
    bd.build_market_data(lang="en")
    assert "No market data found." in (
        tmp_path / "docs" / "data" / "index.md").read_text(encoding="utf-8")


def test_legacy_urls_still_resolve(monkeypatch, tmp_path):
    """/prices/<t>/ and /fundamentals/<t>/ were linked from outside the site
    before the merge, so each keeps a stub that forwards to the merged page."""
    _both_stores(monkeypatch, tmp_path, "nvda")
    monkeypatch.setattr(bd, "DOCS", tmp_path / "docs")
    monkeypatch.setattr(bd, "ROOT", tmp_path)
    bd.build_legacy_redirects(lang="en")

    docs = tmp_path / "docs"
    for legacy in ("prices", "fundamentals"):
        stub = (docs / legacy / "nvda" / "index.md").read_text(encoding="utf-8")
        assert 'http-equiv="refresh"' in stub
        assert "../../data/nvda/" in stub
        # A crawler that does not act on a meta refresh still gets a link.
        assert "(../../data/nvda/index.md)" in stub
        # The stubs answer old links; they are not a second copy of the nav.
        assert "hide: true" in (docs / legacy / ".pages").read_text(encoding="utf-8")


def test_monthly_heatmap_is_newest_year_first(monkeypatch, tmp_path):
    bars = ([{"date": f"2025-{m:02d}-28", "open": 100.0, "high": 101.0, "low": 99.0,
              "close": 100.0 + m, "volume": 1, "div": None, "split": None}
             for m in range(1, 13)] +
            [{"date": "2026-01-30", "open": 100.0, "high": 101.0, "low": 99.0,
              "close": 200.0, "volume": 1, "div": None, "split": None}])
    rows = [ln for ln in bd.monthly_heatmap(bars, "en") if ln.startswith("| **")]
    assert rows[0].startswith("| **2026**")
    assert rows[1].startswith("| **2025**")


def test_kline_block_emits_the_requested_ranges(monkeypatch, tmp_path):
    _patch_store(monkeypatch, tmp_path, "nvda", 100.0)
    block = bd.kline_block("nvda", src="prices.json", ranges="30,2520")
    assert 'data-ranges="30,2520"' in block
    assert 'data-src="prices.json"' in block


def test_kline_block_omits_ranges_when_not_asked(monkeypatch, tmp_path):
    _patch_store(monkeypatch, tmp_path, "nvda", 100.0)
    assert "data-ranges" not in bd.kline_block("nvda")


def test_nav_drops_investor_day_and_carries_one_market_data_tab(monkeypatch, tmp_path):
    """One tab, not two: /prices/ and /fundamentals/ survive only as redirect
    stubs, and build_legacy_redirects() hides them from the nav."""
    monkeypatch.setattr(bd, "DOCS", tmp_path / "docs")
    monkeypatch.setattr(bd, "ROOT", tmp_path)
    bd.build_nav_pages(lang="en")
    nav = (tmp_path / "docs" / ".pages").read_text(encoding="utf-8")
    assert "  - data\n" in nav
    assert "  - prices\n" not in nav
    assert "  - fundamentals\n" not in nav
    assert "investor_day" not in nav


def test_en_nav_carries_the_zh_tree(monkeypatch, tmp_path):
    """Without `- zh` on the EN root, awesome-pages drops docs/zh/ from the nav
    entirely — a `nav:` with no `...` is exhaustive. Every ZH page then renders
    the *English* tab row, and each of those tabs links back into the English
    tree, so the translated ZH sections are built but unreachable."""
    monkeypatch.setattr(bd, "DOCS", tmp_path / "docs")
    monkeypatch.setattr(bd, "ROOT", tmp_path)
    bd.build_nav_pages(lang="en")
    nav = (tmp_path / "docs" / ".pages").read_text(encoding="utf-8")
    assert "  - zh\n" in nav
    # A title on the EN root would rename the whole site, not a section.
    assert not nav.startswith("title:")


# ── report verdict strip ──────────────────────────────────────────────────────

FUND_FIELDS = {"rating": "強烈買入", "price": "141.85", "price_date": "2026-12-28",
               "fair_value": "277.14", "mos_recomputed_pct": "48.8", "score": "8.5"}
TECH_FIELDS = {"signal": "bearish", "price": "141.85", "score": "33",
               "levels": "R1 171.23; R2 188.92; R3 193.17; S1 124.30; S2 118.25"}


def test_verdict_strip_quotes_a_fundamental_reports_front_matter():
    html = bd.report_verdict_block(FUND_FIELDS, "en")
    assert 'rverdict__v is-up">Strong buy<' in html
    # Quoted as written: nothing here is recomputed from price and fair value.
    for figure in ("141.85", "2026-12-28", "277.14", "48.8%", "8.5"):
        assert figure in html
    assert bd.t("en", "verdict_of").format(n=10) in html


def test_verdict_strip_reads_the_nearest_levels_of_a_technical_report():
    html = bd.report_verdict_block(TECH_FIELDS, "en")
    assert 'rverdict__v is-down">bearish<' in html
    assert ">124.30<" in html and ">171.23<" in html
    assert "188.92" not in html and "118.25" not in html
    assert bd.t("en", "verdict_of").format(n=100) in html


def test_verdict_strip_tones_only_a_directional_verdict():
    assert "is-down" in bd.report_verdict_block({"rating": "賣出"}, "en")
    hold = bd.report_verdict_block({"rating": "持有"}, "en")
    assert "is-up" not in hold and "is-down" not in hold
    assert "is-down" in bd.report_verdict_block({**FUND_FIELDS, "mos_recomputed_pct": "-12.5"}, "en")


def test_verdict_strip_is_absent_without_a_verdict():
    """Market news, funds rated N/A and older reports carry neither field; a
    strip of price alone would be a verdict strip with no verdict."""
    assert bd.report_verdict_block({"price": "10.00"}, "en") == ""
    assert bd.report_verdict_block({"rating": "N/A", "price": "10.00"}, "en") == ""
    assert bd.report_verdict_block({"signal": "sideways"}, "en") == ""


def test_verdict_strip_skips_missing_figures():
    html = bd.report_verdict_block({"rating": "買入", "fair_value": "N/A"}, "zh")
    assert html.count("rverdict__tile") == 1
    assert bd.t("zh", "rating_buy") in html


# ── hub card sparkline ───────────────────────────────────────────────────────

def _bars(closes):
    return [{"close": c} for c in closes]


def test_sparkline_plots_only_the_last_window_and_tones_by_its_direction(monkeypatch):
    closes = [999.0] * 10 + [float(i) for i in range(1, bd.SPARK_BARS + 1)]
    monkeypatch.setattr(bd, "store_bars", lambda key: _bars(closes))
    svg = bd.sparkline_svg("nvda", "en")
    assert 'class="hub-spark is-up"' in svg
    line = svg.split('<polyline class="hub-spark__line" points="')[1].split('"')[0].split()
    assert len(line) == bd.SPARK_BARS
    # Lowest close sits on the bottom padding, highest on the top one.
    assert line[0].endswith(f",{bd.SPARK_H - 2:.1f}") and line[-1].endswith(",2.0")
    monkeypatch.setattr(bd, "store_bars", lambda key: _bars(closes[:10] + closes[:9:-1]))
    assert 'class="hub-spark is-down"' in bd.sparkline_svg("nvda", "en")


def test_sparkline_survives_a_flat_or_missing_series(monkeypatch):
    monkeypatch.setattr(bd, "store_bars", lambda key: _bars([5.0, 5.0, 5.0]))
    assert "NaN" not in bd.sparkline_svg("x", "en") and "hub-spark" in bd.sparkline_svg("x", "en")
    monkeypatch.setattr(bd, "store_bars", lambda key: _bars([5.0]))
    assert bd.sparkline_svg("x", "en") == ""
    monkeypatch.setattr(bd, "store_bars", lambda key: [])
    assert bd.sparkline_svg("x", "en") == ""


def test_home_tab_is_titled_home_in_both_languages(monkeypatch, tmp_path):
    """Untitled, the first tab takes the page's own title and repeats the site
    name that already sits beside the logo directly above it."""
    monkeypatch.setattr(bd, "DOCS", tmp_path / "docs")
    monkeypatch.setattr(bd, "DOCS_ZH", tmp_path / "docs" / "zh")
    monkeypatch.setattr(bd, "ROOT", tmp_path)
    bd.build_nav_pages(lang="en")
    bd.build_nav_pages(lang="zh")
    assert f"  - {bd.t('en', 'nav_home')}: index.md\n" in (tmp_path / "docs" / ".pages").read_text(encoding="utf-8")
    assert f"  - {bd.t('zh', 'nav_home')}: index.md\n" in (tmp_path / "docs" / "zh" / ".pages").read_text(encoding="utf-8")


def test_zh_nav_is_titled_and_does_not_nest_itself(monkeypatch, tmp_path):
    monkeypatch.setattr(bd, "DOCS_ZH", tmp_path / "docs" / "zh")
    monkeypatch.setattr(bd, "ROOT", tmp_path)
    bd.build_nav_pages(lang="zh")
    nav = (tmp_path / "docs" / "zh" / ".pages").read_text(encoding="utf-8")
    assert nav.startswith(f"title: {bd.t('zh', 'lang_name')}\n")
    assert "  - data\n" in nav
    # The ZH root must not list itself, or the tab row recurses.
    assert "  - zh\n" not in nav


def test_section_nav_titles_are_localised(monkeypatch, tmp_path):
    """The tab row reads these .pages titles. Without them awesome-pages falls
    back to the directory name and the ZH tabs read "Sec", "Download Scripts"."""
    monkeypatch.setattr(bd, "DOCS_ZH", tmp_path / "docs" / "zh")
    monkeypatch.setattr(bd, "ROOT", tmp_path)
    zh = tmp_path / "docs" / "zh"
    for sub in ["sec", "investor_day", "data", "reports", "market_news"]:
        (zh / sub).mkdir(parents=True)
    bd.build_nav_pages(lang="zh")

    assert f"title: {bd.t('zh', 'sec_filings')}" in (zh / "sec" / ".pages").read_text(encoding="utf-8")
    assert f"title: {bd.t('zh', 'investor_day')}" in (zh / "investor_day" / ".pages").read_text(encoding="utf-8")
    assert f"title: {bd.t('zh', 'md')}" in (zh / "data" / ".pages").read_text(encoding="utf-8")
    # scripts.md has an English-only body, so the nav titles the entry itself.
    nav = (zh / ".pages").read_text(encoding="utf-8")
    assert f"  - {bd.t('zh', 'download_scripts')}: scripts.md\n" in nav


# ── Financials section ───────────────────────────────────────────────────────
def _fund_store(monkeypatch, tmp_path, *keys, periods=8):
    """A fundamentals store with `periods` quarters per key.

    Points PRICES_DIR at nothing, for the mirror of the reason _store() points
    FUNDAMENTALS_DIR at nothing.
    """
    from analysis.data import fundamentals as F
    monkeypatch.setattr(bd, "FUNDAMENTALS_DIR", tmp_path)
    monkeypatch.setattr(bd, "PRICES_DIR", tmp_path / "__no_prices__")
    bd._FUND_ROWS_CACHE.clear()
    ends = [f"202{4 + i // 4}-{(i % 4) * 3 + 3:02d}-30" for i in range(periods)]
    for key in keys:
        rows = []
        for i, end in enumerate(ends):
            r = {"period_end": end, "fy": 2024 + i // 4, "fp": f"Q{i % 4 + 1}",
                 "form": "10-Q", "filed": end}
            for m in F.METRICS:
                r[m] = None
            r.update(revenue=100.0 * (i + 1), gross_profit=50.0 * (i + 1),
                     operating_income=20.0 * (i + 1), net_income=10.0 * (i + 1),
                     eps_diluted=1.0 * (i + 1), shares_diluted=10.0,
                     ocf=30.0 * (i + 1), capex=5.0 * (i + 1),
                     total_assets=1000.0, total_equity=500.0,
                     rnd_expense=8.0, sga_expense=12.0,
                     cash_and_equiv=100.0, long_term_debt=200.0)
            rows.append(r)
        F.write_store(key, rows, tmp_path)
    return ends


def test_fundamental_keys_lists_the_store(monkeypatch, tmp_path):
    _fund_store(monkeypatch, tmp_path, "nvda", "amzn")
    assert bd.fundamental_keys() == ["amzn", "nvda"]


def test_fundamental_keys_empty_when_the_store_is_absent(monkeypatch, tmp_path):
    monkeypatch.setattr(bd, "FUNDAMENTALS_DIR", tmp_path / "nope")
    assert bd.fundamental_keys() == []


def test_published_fundamental_keys_drops_stores_with_no_rows(monkeypatch, tmp_path):
    """A header-only CSV gets no page, so listing it would point every report
    page at a page that was never written."""
    from analysis.data import fundamentals as F
    _fund_store(monkeypatch, tmp_path, "nvda")
    (tmp_path / "empty.csv").write_text(F.HEADER + "\n", encoding="utf-8")
    bd._FUND_ROWS_CACHE.clear()
    assert bd.fundamental_keys() == ["empty", "nvda"]
    assert bd.published_fundamental_keys() == ["nvda"]


def test_published_fundamental_keys_follows_the_sample_allowlist(monkeypatch, tmp_path):
    _fund_store(monkeypatch, tmp_path, "aaa", "bbb", "ccc")
    monkeypatch.setattr(bd, "SAMPLE_BUILD", True)
    monkeypatch.setattr(bd, "SAMPLE_LIMIT", 3)
    monkeypatch.setattr(bd, "SAMPLE_TICKERS", ["ccc"])
    assert bd.published_fundamental_keys() == ["ccc"]


def test_every_chart_on_the_page_resolves_against_its_payload(monkeypatch, tmp_path):
    """Each chart names its payload and its series in the markup; a key the
    payload lacks is a chart that silently renders as 'unavailable'.

    The merged page draws from two payloads, so each widget is checked against
    the one its own data-src names — which is also what catches a chart pointed
    at the wrong file.
    """
    import re
    _both_stores(monkeypatch, tmp_path, "nvda")
    rows = bd.fundamental_rows("nvda")
    bars = bd.store_bars("nvda")
    payloads = {
        "fundamentals.json": bd.fundamentals_payload_dict("nvda", rows, bars),
        "analytics.json": bd.analytics_payload_dict("nvda", bars),
    }

    page = "\n".join(bd.market_data_ticker_page(
        "nvda", bd.get_meta("nvda"), bd.price_analytics.summary(bars),
        bd.fundamental_analytics.summary(rows, bars), bars,
        payloads["analytics.json"], payloads["fundamentals.json"],
        "nvda.csv", "nvda_financials.csv", "en"))

    widgets = re.findall(r'data-src="([^"]+)"[^>]*data-series="([^"]+)"', page)
    assert widgets, "the page drew no charts at all"
    missing = sorted(
        (src, name)
        for src, attr in widgets
        for name in (x.strip() for x in attr.split(","))
        if name not in payloads[src]
    )
    assert not missing, missing


def test_fundamentals_payload_omits_a_metric_the_filer_never_tags(monkeypatch, tmp_path):
    import json
    _fund_store(monkeypatch, tmp_path, "nvda")
    rows = bd.fundamental_rows("nvda")
    for r in rows:
        r["gross_profit"] = None
    payload = json.loads(bd.fundamentals_payload("nvda", rows, []))
    assert payload["gross_profit"] == []
    assert payload["margin_gross"] == []
    assert payload["revenue"], "an untagged metric must not empty the others"


def test_market_data_page_for_a_ticker_with_filings_and_no_prices(monkeypatch, tmp_path):
    """The mirror of the ETF case: statements but no OHLCV, so no price half and
    no valuation, since every multiple needs a share price."""
    docs = tmp_path / "docs"
    monkeypatch.setattr(bd, "DOCS", docs)
    monkeypatch.setattr(bd, "ROOT", tmp_path)  # write() logs paths relative to ROOT
    monkeypatch.setattr(bd, "SAMPLE_BUILD", False)
    _fund_store(monkeypatch, tmp_path / "store", "nvda")

    bd.build_market_data(lang="en")

    assert (docs / "data" / "index.md").exists()
    assert (docs / "data" / "index.json").exists()
    assert (docs / "data" / "nvda" / "fundamentals.json").exists()
    assert (docs / "data" / "nvda" / "nvda_financials.csv").exists()
    page = (docs / "data" / "nvda" / "index.md").read_text(encoding="utf-8")
    assert f'=== "{bd.t("en", "md_tab_financials")}"' in page
    assert f'=== "{bd.t("en", "md_tab_price")}"' not in page
    assert f'=== "{bd.t("en", "md_tab_valuation")}"' not in page
    assert "<b>3 tabs</b>" in page


def test_valuation_charts_carry_their_own_historical_average(monkeypatch, tmp_path):
    """A P/E reads differently against a 26x average than a 40x one, so each
    multiple is drawn with its own mean as a dashed line — computed in Python
    over exactly the points the chart draws."""
    _both_stores(monkeypatch, tmp_path, "nvda")
    rows = bd.fundamental_rows("nvda")
    bars = bd.store_bars("nvda")
    payload = bd.fundamentals_payload_dict("nvda", rows, bars)
    block = "\n".join(bd._valuation_tab(payload, "en"))

    expected = bd.price_analytics.series_average(payload["pe"])
    assert expected is not None
    assert f'data-ref="{expected:g}"' in block


def test_pchart_block_omits_unset_optional_attributes():
    """A single-series widget must emit the markup it always has, or every
    existing chart changes shape for no reason."""
    block = bd.pchart_block(src="analytics.json", series="drawdown",
                            kind="area", title="Drawdown", color="red")
    assert "data-labels" not in block
    assert "data-format" not in block
    assert "data-note" not in block
    assert "data-ref" not in block
    assert 'data-series="drawdown"' in block


def test_pchart_block_emits_the_explainer_and_axis_captions():
    """Lightweight Charts prints axis values but has no axis titles, and a P/E
    river is unreadable without one line saying what a P/E band is."""
    block = bd.pchart_block(src="fundamentals.json", series="pe", kind="area",
                            title="P/E", unit="×", note="Price over earnings.",
                            ylabel="× (multiple)", xlabel="Fiscal quarter",
                            ref=26.4, ref_label="avg")
    assert 'data-note="Price over earnings."' in block
    assert 'data-ylabel="× (multiple)"' in block
    assert 'data-xlabel="Fiscal quarter"' in block
    assert 'data-ref="26.4"' in block
    assert 'data-ref-label="avg"' in block


def test_glossary_defines_the_terms_the_charts_use():
    """Every abbreviation the page prints has an entry, in both languages."""
    for lang in ("en", "zh"):
        body = "\n".join(bd.glossary_block(lang))
        for term in ("TTM", "ROE", "ROIC", "P/E", "EV/EBITDA"):
            assert term in body, (lang, term)


def test_pchart_block_emits_multi_series_attributes():
    block = bd.pchart_block(src="fundamentals.json", series="revenue,revenue_yoy",
                            kind="bars+line", title="Revenue",
                            color="green,blue", labels="Revenue,YoY",
                            fmt="money", unit="", fmt2="percent")
    assert 'data-series="revenue,revenue_yoy"' in block
    assert 'data-labels="Revenue,YoY"' in block
    assert 'data-format="money"' in block
    assert 'data-format2="percent"' in block


# ── Financials snapshot on the report page ───────────────────────────────────
def test_snapshot_renders_the_ttm_line_and_three_charts(monkeypatch, tmp_path):
    _fund_store(monkeypatch, tmp_path, "nvda")
    monkeypatch.setattr(bd, "store_bars", lambda key: [
        {"date": "2025-12-30", "close": 50.0}])

    block = bd.fundamentals_snapshot_block("nvda", "en")

    assert "Financials (TTM)" in block
    # Exactly the three headline charts — the other thirteen stay one click away.
    assert block.count('class="pchart"') == 3
    for series in ("revenue,revenue_yoy",
                   "margin_gross,margin_operating,margin_net",
                   "pe"):
        assert f'data-series="{series}"' in block, series
    assert "[:material-finance: All financial charts]" in block


def test_snapshot_reads_the_market_data_sections_payload(monkeypatch, tmp_path):
    """No second copy of the payload: the block points at the one
    build_market_data() already writes, so the two can never disagree.

    The path is relative to the report page's directory URL
    (/reports/<ticker>/), which resolves the same way in the ZH tree because the
    payload is written into both.
    """
    _fund_store(monkeypatch, tmp_path, "nvda")
    monkeypatch.setattr(bd, "store_bars", lambda key: [])
    block = bd.fundamentals_snapshot_block("nvda", "en")
    assert 'data-src="../../data/nvda/fundamentals.json"' in block
    assert block.count('data-src="../../data/nvda/fundamentals.json"') == 3


def test_snapshot_is_empty_without_a_store(monkeypatch, tmp_path):
    monkeypatch.setattr(bd, "FUNDAMENTALS_DIR", tmp_path / "nope")
    bd._FUND_ROWS_CACHE.clear()
    assert bd.fundamentals_snapshot_block("tsm", "en") == ""


def test_snapshot_is_empty_when_the_store_has_too_few_periods(monkeypatch, tmp_path):
    """A TTM figure needs four quarters; three would understate the year."""
    _fund_store(monkeypatch, tmp_path, "sndk", periods=2)
    monkeypatch.setattr(bd, "store_bars", lambda key: [])
    block = bd.fundamentals_snapshot_block("sndk", "en")
    # summary() still returns, but every TTM cell is absent rather than wrong.
    assert "—" in block


def test_snapshot_localises(monkeypatch, tmp_path):
    _fund_store(monkeypatch, tmp_path, "nvda")
    monkeypatch.setattr(bd, "store_bars", lambda key: [])
    assert "財報摘要" in bd.fundamentals_snapshot_block("nvda", "zh")


def _tile_values(block: str) -> "list[str]":
    """The KPI tile values, in order, out of a .tkstats grid."""
    return re.findall(r'<span class="tkstat__v[^"]*">([^<]*)</span>', block)


def test_snapshot_shows_a_dash_not_a_zero_for_an_untagged_line(monkeypatch, tmp_path):
    """AMZN tags no quarterly gross profit; 0% would assert something false."""
    _fund_store(monkeypatch, tmp_path, "amzn")
    monkeypatch.setattr(bd, "store_bars", lambda key: [])
    rows = bd.fundamental_rows("amzn")
    for r in rows:
        r["gross_profit"] = None
    block = bd.fundamentals_snapshot_block("amzn", "en")
    revenue, yoy, gross, net = _tile_values(block)[:4]
    assert gross == "—", block          # untagged, so absent…
    assert net == "10.00%", block       # …while the lines it does tag still read
    assert "$" in revenue and "%" in yoy


def test_snapshot_ttm_figures_are_tiles_not_a_seven_column_table(monkeypatch,
                                                                tmp_path):
    """One row of seven columns is a table only in the technical sense: nothing
    is being compared down any column, and it scrolled sideways on a phone."""
    _fund_store(monkeypatch, tmp_path, "nvda")
    monkeypatch.setattr(bd, "store_bars", lambda key: [
        {"date": "2025-12-30", "close": 50.0}])
    block = bd.fundamentals_snapshot_block("nvda", "en")
    assert 'class="tkstats tkstats--fin"' in block
    assert len(_tile_values(block)) == 7
    # The charts below it are still Markdown; only the figures moved.
    assert "|---|" not in block


def test_snapshot_tiles_carry_the_sign_as_a_class_not_a_glyph_colour(
        monkeypatch, tmp_path):
    """_pct_cell's coloured span is for table cells; a tile colours itself, so
    the growth figure has to arrive signed and classed."""
    _fund_store(monkeypatch, tmp_path, "nvda")
    monkeypatch.setattr(bd, "store_bars", lambda key: [])
    block = bd.fundamentals_snapshot_block("nvda", "en")
    assert '<span class="tkstat__v is-up">+' in block
    assert '<span class="pos">' not in block


# ── EN ↔ ZH page mirroring ───────────────────────────────────────────────────
# docs/overrides/partials/alternate.html maps the language switcher to the same
# page in the other tree. Dated report/news leaves are English-only, so for
# those it falls back one directory up — to the ticker index, which is
# translated. That fallback is only safe while *every* page without a ZH twin
# of its own sits directly inside a directory that has one; this pins it, so a
# future section that nests its leaves two deep fails here rather than shipping
# a 404 behind the language button.

def test_every_unmirrored_page_has_a_mirrored_parent(tmp_path, monkeypatch):
    src_stock = tmp_path / "ai_gen_report" / "stock"
    news = tmp_path / "ai_gen_report" / "market_news"
    for tk in ("aaa", "bbb"):
        _mk_report(src_stock / tk,
                   f"technical_analysis_{bd.TODAY}_gemini.md", "# t\n")
        _mk_report(src_stock / tk,
                   f"fundamental_analysis_{bd.TODAY}_gemini.md", "# f\n")
        _mk_report(news / tk, f"market_news_{bd.TODAY}_openai.md", "# n\n")
    docs = _patch_sample_env(monkeypatch, tmp_path, src_stock,
                             limit=5, tickers=[])
    monkeypatch.setattr(bd, "SRC_MARKET_NEWS", news)

    for lang in ("en", "zh"):
        bd.build_reports(lang=lang)
        bd.build_market_news(lang=lang)

    def tree(root: Path) -> set:
        return {str(p.relative_to(root)) for p in root.rglob("*.md")
                if "zh/" not in str(p.relative_to(root))}

    en = tree(docs) - tree(docs / "zh")
    zh = tree(docs / "zh")
    assert en, "the fixture must produce English-only leaves to be meaningful"
    for page in sorted(en):
        parent = "/".join(page.split("/")[:-1])
        twin = f"{parent}/index.md" if parent else "index.md"
        assert twin in zh, (
            f"{page} has no ZH twin and its parent {twin!r} has none either — "
            "the language switcher would 404 or bounce to the site root"
        )


def test_lang_text_halves_carry_the_same_keys():
    """t(lang, key) has no fallback: a key present in one half only renders as
    a KeyError in whichever tree forgot it."""
    en, zh = set(bd.LANG_TEXT["en"]), set(bd.LANG_TEXT["zh"])
    assert en - zh == set(), f"missing from zh: {sorted(en - zh)}"
    assert zh - en == set(), f"missing from en: {sorted(zh - en)}"


# ── ticker hero & scenario rail ──────────────────────────────────────────────
# Both are raw HTML built in Python, so what they contain — and where the
# markers land on their axes — is checkable arithmetic rather than a look.

def _hero(monkeypatch, tmp_path, ticker="amd", n=400, lang="en"):
    _store_series(monkeypatch, tmp_path, ticker, n)
    return bd.ticker_hero_block(ticker, bd.get_meta(ticker), ["📊 3"], lang)


def test_hero_carries_the_identity_chips(monkeypatch, tmp_path):
    block = _hero(monkeypatch, tmp_path)
    assert '<span class="tkchip tkchip--sym">AMD</span>' in block
    assert "Semiconductors" in block
    assert "📊 3" in block
    assert bd.TODAY in block


def test_hero_carries_the_flag_the_h1_gave_up(monkeypatch, tmp_path):
    """The flag moved out of the h1, where the clipped gradient painted the
    twemoji its own black on a near-black background."""
    block = _hero(monkeypatch, tmp_path)
    flag = bd.get_meta("amd")["flag"]
    assert f'<span class="tkhero__mark">{flag}</span>' in block


def test_hero_tiles_are_the_six_the_grid_is_sized_for(monkeypatch, tmp_path):
    block = _hero(monkeypatch, tmp_path)
    labels = re.findall(r'<span class="tkstat__k">([^<]*)</span>', block)
    assert labels == ["Last close (USD)", "1D", "1M", "YTD", "1Y",
                      "Volatility (1Y)", "52W Range"]


def test_hero_tiles_colour_by_sign(monkeypatch, tmp_path):
    """_store_series climbs by $1/day, so every period return is positive."""
    block = _hero(monkeypatch, tmp_path)
    assert '<span class="tkstat__v is-down">' not in block
    assert block.count('<span class="tkstat__v is-up">+') >= 3


def test_hero_range_marker_is_a_clamped_percentage(monkeypatch, tmp_path):
    block = _hero(monkeypatch, tmp_path)
    (pos,) = re.findall(r'tkrange__dot" style="left:([\d.]+)%', block)
    # A store that only ever rises closes just under its own 52-week high —
    # the band's top is that day's intraday high, not its close.
    assert 99.0 <= float(pos) <= 100.0


def test_hero_range_marker_never_leaves_the_rail(monkeypatch, tmp_path):
    """range_position is a ratio over the stored band, so a fresh split or a
    bad bar can push it outside 0–100; the marker is clamped, not clipped."""
    _store_series(monkeypatch, tmp_path, "amd", 10)
    monkeypatch.setattr(bd.price_analytics, "summary", lambda bars: {
        "last_close": 1.0, "last_date": "2026-01-01", "returns": {},
        "ytd": None, "low_52w": 1.0, "high_52w": 2.0,
        "range_position": 412.0, "volatility_1y": None})
    block = bd.ticker_hero_block("amd", bd.get_meta("amd"), [], "en")
    assert 'style="left:100.0%"' in block


def test_hero_degrades_to_chips_when_the_store_is_empty(monkeypatch, tmp_path):
    monkeypatch.setattr(bd, "PRICES_DIR", tmp_path / "nope")
    block = bd.ticker_hero_block("amd", bd.get_meta("amd"), [], "en")
    assert "tkchip--sym" in block
    assert "tkstats" not in block          # no empty grid, no zeroed tiles


def test_hero_localises(monkeypatch, tmp_path):
    block = _hero(monkeypatch, tmp_path, lang="zh")
    assert "最新收盤" in block and "波動率" in block
    assert "Last close" not in block


_RAIL_SCENARIOS = [
    {"key": "bear", "emoji": "🔴", "en": "Bear", "zh": "悲觀",
     "target": 100.0, "prob": 0.25},
    {"key": "base", "emoji": "🟡", "en": "Base", "zh": "基準",
     "target": 200.0, "prob": 0.50},
    {"key": "bull", "emoji": "🟢", "en": "Bull", "zh": "樂觀",
     "target": 300.0, "prob": 0.25},
]


def _lefts(rail: str, cls: str) -> "list[float]":
    return [float(v) for v in
            re.findall(rf'{cls}[^"]*" style="left:([\d.]+)%', rail)]


def test_rail_orders_the_three_cases_left_to_right():
    rail = bd.scenario_rail(_RAIL_SCENARIOS, 150.0, 200.0, "en")
    ticks = _lefts(rail, "tkrail__tick is-")
    assert ticks == sorted(ticks)
    assert len(ticks) == 3


def test_rail_pads_the_scale_so_the_extremes_stay_visible():
    """A bear case at the very left edge would render as half a tick."""
    rail = bd.scenario_rail(_RAIL_SCENARIOS, 150.0, 200.0, "en")
    ticks = _lefts(rail, "tkrail__tick is-")
    assert 0 < ticks[0] < 10 and 90 < ticks[-1] < 100


def test_rail_puts_todays_price_where_it_actually_sits():
    """Current price below the bear case has to read as below it — that is the
    whole reason the spread is drawn rather than tabulated."""
    rail = bd.scenario_rail(_RAIL_SCENARIOS, 90.0, 200.0, "en")
    (now,) = _lefts(rail, "tkrail__now")
    bear = _lefts(rail, "tkrail__tick is-")[0]
    assert now < bear


def test_rail_marks_the_weighted_target_and_its_implied_return():
    rail = bd.scenario_rail(_RAIL_SCENARIOS, 160.0, 200.0, "en")
    assert '<i class="is-up">+25.0%</i>' in rail
    rail_down = bd.scenario_rail(_RAIL_SCENARIOS, 250.0, 200.0, "en")
    assert '<i class="is-down">-20.0%</i>' in rail_down


def test_rail_is_empty_when_every_point_coincides():
    """Nothing to draw, and a zero-width scale would divide by zero."""
    flat = [dict(s, target=100.0) for s in _RAIL_SCENARIOS]
    assert bd.scenario_rail(flat, 100.0, 100.0, "en") == ""


def test_rail_localises_the_scenario_labels():
    rail = bd.scenario_rail(_RAIL_SCENARIOS, 150.0, 200.0, "zh")
    assert "悲觀" in rail and "樂觀" in rail
    assert ">Bear<" not in rail


def test_target_price_block_leads_with_the_rail(monkeypatch, tmp_path):
    monkeypatch.setattr(bd, "PRICES_DIR", tmp_path)
    prices.write_store("nvda", [{"date": "2026-07-18", "open": 200, "high": 205,
                                 "low": 199, "close": 202.81, "volume": 1,
                                 "div": None, "split": None}], tmp_path)
    block = bd.target_price_block("nvda", _write_md(tmp_path, _MD_EMOJI), "zh")
    assert block.index("tkrail") < block.index("|---|")


# ── CSV downloads ────────────────────────────────────────────────────────────

def test_csv_links_are_downloads_not_navigations():
    """Both files are served fine — the CSV URL returns 200 text/csv — but a
    browser renders JSON in its viewer and *navigates away* for text/csv,
    dropping a file silently. `download` makes the click unambiguous, and names
    the saved file after the store rather than the URL's last segment."""
    body = "\n".join(bd._data_tab(
        "2330.tw", {"bars": 2434}, {"periods": 40},
        "2330.tw.csv", "2330.tw_financials.csv", "en"))
    assert '(2330.tw.csv){download="2330.tw.csv"}' in body
    assert ('(2330.tw_financials.csv){download="2330.tw_financials.csv"}'
            in body)
    # The JSON payloads stay plain links: the browser shows them in place,
    # which is the useful behaviour for a payload you want to peek at.
    assert "prices.json){download" not in body
    assert "fundamentals.json){download" not in body


def test_zip_link_is_a_download():
    page = "\n".join(bd.market_data_index_page([], 38, "", "en"))
    assert '(market_data.zip){download="market_data.zip"}' in page


# ── report meta bar, hub cards, landing-page payload ─────────────────────────
# All raw HTML built in Python (see hub.css); the assertions are on the links
# and figures, which are arithmetic over the fixture rather than a look.

_FM_FIELDS = (
    'title: "AMD 基本面深度分析 2026-07-28"\n'
    "date: 2026-07-28\n"
    "ticker: AMD\n"
    "analysis_type: fundamental-analysis\n"
    "provider: gemini\n"
    "model: gemini-2.5-flash\n"
    "language: zh-TW\n"
    "search:\n  exclude: true\n"
)


def test_frontmatter_fields_reads_scalars_only():
    fields = bd.frontmatter_fields(_FM_FIELDS)
    assert fields["title"] == "AMD 基本面深度分析 2026-07-28"  # quotes stripped
    assert fields["model"] == "gemini-2.5-flash"
    assert "exclude" not in fields and "search" not in fields


def test_report_type_key_and_label():
    f = Path("fundamental_analysis_2026-10-03_gemini.md")
    assert bd.report_type_key(f) == "fundamental_analysis"
    assert bd.report_type_label(f, "en") == "Fundamental Analysis"   # emoji dropped
    assert bd.report_type_label(f, "zh") == "基本面分析"
    assert bd.report_type_key(Path("stock_eval_2026-10-03_openai.md")) == "stock_eval"
    assert bd.report_type_label(Path("stock_eval_2026-10-03_openai.md"), "en") == "Stock Eval"
    assert bd.report_type_label(Path("market_news_2026-10-03_gemini.md"), "en") == "Market News"


def test_report_meta_block_links_against_the_directory_url():
    f = Path("fundamental_analysis_2026-07-28_gemini.md")
    older = Path("fundamental_analysis_2026-07-27_gemini.md")
    block = bd.report_meta_block("amd", bd.get_meta("amd"), f,
                                 bd.frontmatter_fields(_FM_FIELDS), "en",
                                 prev=older, nxt=None)
    # Raw HTML: the page lives at reports/amd/<stem>/, so the ticker index is
    # one level up and a sibling report is ../<stem>/.
    assert 'href="../"' in block
    assert 'href="../fundamental_analysis_2026-07-27_gemini/" rel="prev"' in block
    assert "<b>2026-07-27</b>" in block
    # No newer report: the step is rendered inert, not as a dangling link.
    assert 'rel="next"' not in block
    assert 'class="rmeta__step is-off"' in block
    assert "Fundamental Analysis" in block
    assert "gemini · gemini-2.5-flash" in block
    assert "zh-TW" in block
    assert "All AMD reports" in block


def test_report_meta_block_zh_strings():
    f = Path("technical_analysis_2026-07-28_gemini.md")
    block = bd.report_meta_block("amd", bd.get_meta("amd"), f, {}, "zh")
    assert "技術分析" in block
    assert "AMD 全部報告" in block
    assert "較舊" in block and "較新" in block


def test_copy_file_uses_meta_block_instead_of_the_table(monkeypatch, tmp_path):
    monkeypatch.setattr(bd, "ROOT", tmp_path)
    src = tmp_path / "r.md"
    src.write_text(_REPORT_FM, encoding="utf-8")
    dst = tmp_path / "out" / "r.md"
    bd.copy_file(src, dst, extra_meta=bd.SEARCH_EXCLUDE_META,
                 meta_block='<nav class="rmeta">META</nav>')
    out = dst.read_text(encoding="utf-8")
    assert out.count("\n---\n") == 1
    assert '<nav class="rmeta">META</nav>' in out
    assert "| **ticker** |" not in out            # the table is gone
    assert out.index("rmeta") < out.index("# AMD")  # bar sits above the report


def test_hub_card_search_haystack_and_badges():
    card = bd.hub_card(href="amd/", flag="🔴", ticker="amd", name="Advanced Micro Devices",
                       sector="Semiconductors", badges=[("📊 3", "amd/fundamental_x/"), ("🌐 1", None)],
                       latest="2026-07-28", change=2.5, lang="en")
    assert 'data-search="amd advanced micro devices semiconductors"' in card
    assert '<a class="hub-card__link" href="amd/"' in card
    assert '<a class="hub-badge" href="amd/fundamental_x/">📊 3</a>' in card
    assert '<span class="hub-badge">🌐 1</span>' in card          # no target → not a link
    assert 'hub-card__chg is-up">+2.50%' in card
    assert "2026-07-28" in card


def test_hub_card_without_meta_or_price_degrades():
    card = bd.hub_card(href="xyz/", flag="📊", ticker="xyz", name="XYZ", sector="Equity",
                       badges=[], latest=None, change=None, lang="en")
    assert "hub-card__name" not in card      # name == ticker: not repeated
    assert "hub-card__chg" not in card       # unpriced: no change pill
    assert "hub-card__latest" not in card


def test_hub_filter_block_carries_the_count():
    block = bd.hub_filter_block("en", 38)
    assert "<b data-hub-count>38</b> / 38" in block
    assert "data-hub-filter" in block


def test_build_reports_index_is_a_card_grid_with_stats(tmp_path, monkeypatch):
    src_stock = tmp_path / "ai_gen_report" / "stock"
    for tk in ("aaa", "bbb"):
        _mk_report(src_stock / tk, f"technical_analysis_{bd.TODAY}_gemini.md", "# t\n")
        _mk_report(src_stock / tk, f"fundamental_analysis_{bd.TODAY}_gemini.md", "# f\n")
    docs = _patch_sample_env(monkeypatch, tmp_path, src_stock, limit=5, tickers=[])
    monkeypatch.setattr(bd, "SRC_MARKET_NEWS", tmp_path / "ai_gen_report" / "market_news")

    bd.build_reports(lang="en")

    index = (docs / "reports" / "index.md").read_text(encoding="utf-8")
    assert "hub-stats" in index and "hub-grid" in index
    assert 'href="aaa/"' in index and 'href="bbb/"' in index
    assert f'href="aaa/fundamental_analysis_{bd.TODAY}_gemini/"' in index  # badge → newest
    assert "!!! warning" not in index                 # disclaimer is the one-line notice
    assert "hub-notice" in index
    assert "## 🇹🇼" not in index and "**📊 Fundamental Analysis:**" not in index  # no per-ticker dump
    # The report pages carry the meta bar with older/newer neighbours.
    page = (docs / "reports" / "aaa" / f"fundamental_analysis_{bd.TODAY}_gemini.md").read_text(encoding="utf-8")
    assert 'class="rmeta"' in page
    assert 'rel="prev"' not in page and 'rel="next"' not in page   # one report per type


def test_build_reports_index_zh_badges_point_at_the_en_pages(tmp_path, monkeypatch):
    src_stock = tmp_path / "ai_gen_report" / "stock"
    _mk_report(src_stock / "aaa", f"technical_analysis_{bd.TODAY}_gemini.md", "# t\n")
    docs = _patch_sample_env(monkeypatch, tmp_path, src_stock, limit=5, tickers=[])
    monkeypatch.setattr(bd, "SRC_MARKET_NEWS", tmp_path / "ai_gen_report" / "market_news")

    bd.build_reports(lang="zh")

    index = (docs / "zh" / "reports" / "index.md").read_text(encoding="utf-8")
    assert f'href="{bd.SITE_BASE}/reports/aaa/technical_analysis_{bd.TODAY}_gemini/"' in index
    assert 'href="aaa/"' in index   # the card itself stays in the ZH tree
    assert "涵蓋標的" in index


def test_build_market_news_pages(tmp_path, monkeypatch):
    src_stock = tmp_path / "ai_gen_report" / "stock"
    news = tmp_path / "ai_gen_report" / "market_news"
    _mk_report(src_stock / "aaa", f"technical_analysis_{bd.TODAY}_gemini.md", "# t\n")
    d1 = (bd.TODAY_DATE - timedelta(days=1)).isoformat()
    _mk_report(news / "aaa", f"market_news_{bd.TODAY}_gemini.md",
               "---\nprovider: gemini\nmodel: g\n---\n# n\n")
    _mk_report(news / "aaa", f"market_news_{d1}_gemini.md", "# n\n")
    docs = _patch_sample_env(monkeypatch, tmp_path, src_stock, limit=5, tickers=[])
    monkeypatch.setattr(bd, "SRC_MARKET_NEWS", news)

    bd.build_reports(lang="en")
    bd.build_market_news(lang="en")

    # The report page links across to the news page, which exists.
    ticker_page = (docs / "reports" / "aaa" / "index.md").read_text(encoding="utf-8")
    assert "(../../market_news/aaa/index.md)" in ticker_page
    news_index = (docs / "market_news" / "aaa" / "index.md").read_text(encoding="utf-8")
    assert news_index.startswith("# AAA (AAA) — Market News")  # no flag in the h1
    assert 'class="tkhero"' in news_index
    assert "(../../reports/aaa/index.md)" in news_index
    assert f"- [{bd.TODAY} · Gemini](market_news_{bd.TODAY}_gemini.md){{.report-link}}" in news_index
    assert "| Last updated | Reports |" not in news_index     # the date/date table is gone
    top = (docs / "market_news" / "index.md").read_text(encoding="utf-8")
    assert "hub-grid" in top and f'href="aaa/market_news_{bd.TODAY}_gemini/"' in top
    # Newest brief steps to the older one and has nothing newer.
    newest = (docs / "market_news" / "aaa" / f"market_news_{bd.TODAY}_gemini.md").read_text(encoding="utf-8")
    assert f'href="../market_news_{d1}_gemini/" rel="prev"' in newest
    assert 'rel="next"' not in newest
    assert "Market News" in newest


def test_news_available_follows_retention_and_source(tmp_path, monkeypatch):
    news = tmp_path / "ai_gen_report" / "market_news"
    _mk_report(news / "aaa", f"market_news_{bd.TODAY}_gemini.md", "# n\n")
    _mk_report(news / "old", "market_news_2000-01-01_gemini.md", "# n\n")
    monkeypatch.setattr(bd, "SRC_MARKET_NEWS", news)
    monkeypatch.setattr(bd, "SAMPLE_BUILD", False)
    monkeypatch.setattr(bd, "RETENTION_DAYS", 120)
    assert bd.news_available("aaa") is True
    assert bd.news_available("AAA") is True
    assert bd.news_available("old") is False      # outside the window
    assert bd.news_available("zzz") is False      # no directory


def test_hub_payload_is_derived_from_the_stores(tmp_path, monkeypatch):
    src_stock = tmp_path / "ai_gen_report" / "stock"
    news = tmp_path / "ai_gen_report" / "market_news"
    _mk_report(src_stock / "amd", f"fundamental_analysis_{bd.TODAY}_gemini.md",
               "---\ntitle: \"AMD 基本面\"\nprovider: gemini\nmodel: g-1\n---\n# f\n")
    _mk_report(src_stock / "amd", f"technical_analysis_{bd.TODAY}_gemini.md", "# t\n")
    _mk_report(src_stock / "zzz", f"technical_analysis_{bd.TODAY}_gemini.md", "# t\n")  # unpriced
    _mk_report(news / "amd", f"market_news_{bd.TODAY}_gemini.md", "# n\n")
    _patch_sample_env(monkeypatch, tmp_path, src_stock, limit=5, tickers=[])
    monkeypatch.setattr(bd, "SRC_MARKET_NEWS", news)
    _store_series(monkeypatch, tmp_path, "amd", 400)

    payload = bd.hub_payload()

    assert payload["stats"] == {"tickers": 2, "reports": 3, "per_day": 3,
                                "latest_day": bd.TODAY, "types": 2, "news_tickers": 1}
    assert [t["sym"] for t in payload["tape"]] == ["AMD"]      # only priced tickers
    assert payload["tape"][0]["href"] == "reports/amd/"
    assert {"chg_1m", "ytd", "chg_1y", "sector"} <= set(payload["tape"][0])
    assert set(payload["breadth"]) == {"1d", "1m", "ytd", "1y"}
    types = {t["slug"]: t["count"] for t in payload["types"]}
    assert len(types) == 12                                    # every ANALYSIS_TYPES entry
    assert types["fundamental-analysis"] == 1 and types["technical-analysis"] == 2
    assert types["stock-valuation"] == 0                       # in pipeline, not published
    assert len(payload["latest"]) == 3
    assert all(not k.startswith("_") for r in payload["latest"] for k in r)
    hero = payload["hero"]
    assert hero["ticker"] == "AMD" and hero["price"] and hero["href"].startswith("reports/amd/")
    assert hero["chg_1d"] is not None and "range_position" in hero
    # The fundamental report's front matter reaches the card.
    amd_f = next(r for r in payload["latest"] if r["type"] == "fundamental_analysis")
    assert amd_f["title"] == "AMD 基本面" and amd_f["model"] == "g-1"
    assert amd_f["type_label"] == "Fundamental Analysis"
    json.dumps(payload)   # serialisable as written to hub.json


def test_hub_payload_without_reports_is_empty_but_valid(tmp_path, monkeypatch):
    src_stock = tmp_path / "ai_gen_report" / "stock"
    _patch_sample_env(monkeypatch, tmp_path, src_stock, limit=5, tickers=[])
    monkeypatch.setattr(bd, "SRC_MARKET_NEWS", tmp_path / "none")
    payload = bd.hub_payload()
    assert payload["stats"]["tickers"] == 0 and payload["tape"] == []
    assert payload["latest"] == [] and payload["hero"] is None
    assert payload["breadth"]["1d"] == {"up": 0, "down": 0, "flat": 0, "best": None,
                                        "worst": None, "span": None, "scale": "linear"}


def test_breadth_counts_extremes_and_skips_missing_values():
    tape = [{"sym": "A", "chg": 2.0}, {"sym": "B", "chg": -3.5},
            {"sym": "C", "chg": 0.0}, {"sym": "D", "chg": None}, {"sym": "E", "chg": 1.0}]
    b = bd._breadth(tape, "chg")
    assert (b["up"], b["down"], b["flat"]) == (2, 1, 1)          # D is not counted
    assert b["best"] == {"sym": "A", "v": 2.0}
    assert b["worst"] == {"sym": "B", "v": -3.5}
    assert b["span"] == 3.5 and b["scale"] == "linear"


def test_breadth_switches_to_symlog_for_a_runaway_move():
    tape = [{"sym": s, "ytd": v} for s, v in
            [("A", 12.0), ("B", -8.0), ("C", 20.0), ("D", 5.0), ("E", 410.0)]]
    assert bd._breadth(tape, "ytd")["scale"] == "symlog"


def test_build_market_news_merges_legacy_folders_newest_first(tmp_path, monkeypatch):
    """A ticker with both dated files and legacy <date>/README.md folders must
    still put the newest brief first, whichever layout it came from."""
    src_stock = tmp_path / "ai_gen_report" / "stock"
    news = tmp_path / "ai_gen_report" / "market_news"
    older = (bd.TODAY_DATE - timedelta(days=3)).isoformat()
    _mk_report(news / "aaa", f"market_news_{older}_gemini.md", "# old file\n")
    _mk_report(news / "aaa" / bd.TODAY, "README.md", "# new legacy\n")   # newer, legacy layout
    _patch_sample_env(monkeypatch, tmp_path, src_stock, limit=5, tickers=[])
    monkeypatch.setattr(bd, "SRC_MARKET_NEWS", news)

    bd.build_market_news(lang="en")

    docs = tmp_path / "docs"
    top = (docs / "market_news" / "index.md").read_text(encoding="utf-8")
    assert f'href="aaa/{bd.TODAY}/"' in top                   # badge → the legacy brief
    assert f"<i>Latest</i> {bd.TODAY}" in top
    page = (docs / "market_news" / "aaa" / "index.md").read_text(encoding="utf-8")
    assert page.index(f"[{bd.TODAY}]") < page.index(f"[{older} · Gemini]")


def test_hub_css_lets_the_filter_hide_cards():
    """`.hub-card` is display:flex, which would beat the UA's display:none for
    the `hidden` attribute hub.js sets — the rule below has to exist."""
    css = (Path(__file__).resolve().parents[1] / "docs" / "stylesheets" / "hub.css").read_text(encoding="utf-8")
    assert re.search(r"\.hub-card\[hidden\]\s*\{\s*display:\s*none;", css)


# ── annual, strength and intrinsic-value views (§6c) ─────────────────────────
def test_nice_ticks_include_zero_and_round_steps():
    assert bd._nice_ticks(0.0, 97.0) == [0, 25, 50, 75, 100]
    ticks = bd._nice_ticks(-12.0, 30.0)
    assert ticks[0] <= -12 and ticks[-1] >= 30 and 0 in ticks


def test_annual_bars_svg_hangs_a_loss_below_the_baseline():
    import re
    svg = bd.annual_bars_svg(["FY24", "FY25"],
                             [("Net income", "green", [-50.0, 100.0])])
    rects = re.findall(r'<rect class="fs-green" x="[^"]+" y="([^"]+)" '
                       r'width="[^"]+" height="([^"]+)"', svg)
    (y_loss, h_loss), (y_gain, h_gain) = [(float(y), float(h)) for y, h in rects]
    # The loss starts at the baseline and hangs down; the gain ends on it.
    assert y_loss == pytest.approx(y_gain + h_gain, abs=0.2)
    assert h_gain == pytest.approx(2 * h_loss, abs=0.2)
    assert "<title>FY24 · Net income: -$50.00</title>" in svg


def test_annual_chart_drops_a_series_the_company_never_reports():
    card = bd.annual_chart(title="Cash flow", note="n", cats=["FY25"],
                           series=[("FCF", "blue", [10.0]),
                                   ("Dividends", "violet", [None])])
    assert "FCF" in card and "Dividends" not in card
    # Static card: no data-src, so price-charts.js leaves it alone.
    assert "data-src" not in card
    assert bd.annual_chart(title="x", note="n", cats=["FY25"],
                           series=[("Dividends", "violet", [None])]) == ""


def test_market_data_page_carries_the_new_views(monkeypatch, tmp_path):
    _both_stores(monkeypatch, tmp_path, "nvda", periods=12)
    rows = bd.fundamental_rows("nvda")
    bars = bd.store_bars("nvda")
    payload = bd.fundamentals_payload_dict("nvda", rows, bars)
    fstats = bd.fundamental_analytics.summary(rows, bars)

    fin = "\n".join(bd._financials_tab(payload, fstats, "en"))
    assert '<div class="fgrid">' in fin and "fbars__svg" in fin
    assert '<div class="fscore">' in fin

    val = "\n".join(bd._valuation_tab(payload, "en"))
    assert '<div class="vrange">' in val

    iv = "\n".join(bd._intrinsic_tab(payload, fstats, "en"))
    assert '<div class="dcf">' in iv and "dcf__gauge" in iv
    assert bd.t("en", "iv_reverse") in iv
    assert bd.t("en", "iv_per_share") in iv
    # No market store in the fixture → no beta → no WACC table, not a broken one.
    assert bd.t("en", "iv_wacc") not in iv


def test_intrinsic_tab_explains_a_loss_maker_instead_of_valuing_it(monkeypatch, tmp_path):
    _both_stores(monkeypatch, tmp_path, "nvda")
    rows = [dict(r, eps_diluted=-1.0, ocf=-50.0) for r in bd.fundamental_rows("nvda")]
    bars = bd.store_bars("nvda")
    payload = bd.fundamentals_payload_dict("nvda", rows, bars)
    iv = "\n".join(bd._intrinsic_tab(payload, None, "en"))
    assert bd.t("en", "iv_no_base_title") in iv
    assert '<div class="dcf">' not in iv


def test_wacc_table_appears_with_a_market_store(monkeypatch, tmp_path):
    _both_stores(monkeypatch, tmp_path, "nvda", "vti", periods=12)
    rows = bd.fundamental_rows("nvda")
    bars = bd.store_bars("nvda")
    payload = bd.fundamentals_payload_dict("nvda", rows, bars, bd.store_bars("vti"))
    assert payload["intrinsic"]["wacc"] is not None
    iv = "\n".join(bd._intrinsic_tab(payload, None, "zh"))
    assert bd.t("zh", "iv_wacc") in iv


def test_strength_block_reads_no_debt_rather_than_a_dash():
    fstats = {"strength_ttm": {"debt": None, "cash_to_debt": None,
                               "equity_to_asset": 0.6, "current_ratio": 2.0},
              "altman_z": 3.5, "piotroski": None}
    block = "\n".join(bd.strength_block(fstats, "en"))
    assert block.count(bd.t("en", "fs_no_debt")) == 3
    assert "is-good" in block


def test_dcf_gauge_needle_tracks_price_over_fair_value():
    import re
    def needle_x(price):
        svg = bd.dcf_gauge(price, 100.0, "en")
        return float(re.search(r'class="dcf__needle"[^>]*x2="([^"]+)"', svg).group(1))
    assert needle_x(50.0) < needle_x(100.0) < needle_x(150.0)
    assert needle_x(100.0) == pytest.approx(120.0, abs=0.1)   # dead centre at 1×
    assert needle_x(900.0) == needle_x(200.0)                 # pinned past 2×


def test_sensitivity_grid_bolds_the_base_case(monkeypatch, tmp_path):
    _both_stores(monkeypatch, tmp_path, "nvda", periods=12)
    rows = bd.fundamental_rows("nvda")
    bars = bd.store_bars("nvda")
    payload = bd.fundamentals_payload_dict("nvda", rows, bars)
    m = payload["intrinsic"]
    # Force a growth rate with more than four decimals, as a real CAGR has.
    m["growth"]["rate"] = 0.123457
    m["sensitivity"] = bd.intrinsic_value.sensitivity(
        m["bases"][m["primary"]]["base"], 0.123457)
    iv = "\n".join(bd._intrinsic_tab(payload, None, "en"))
    sens = iv.split(bd.t("en", "iv_sens_corner"))[1].split("###")[0]
    assert sens.count('**<span class="') == 1

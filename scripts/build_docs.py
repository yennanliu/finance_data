#!/usr/bin/env python3
"""
build_docs.py — Finance Hub docs builder
=========================================
Generates the `docs/` directory content from source files:

  • ai_gen_report/fundamental/ → docs/reports/<ticker>/
  • ai_gen_report/technical/   → docs/reports/<ticker>/
  • ai_gen_report/stock/       → docs/reports/<ticker>/  (other analysis types, legacy HTML)
  • ai_gen_report/market_news/ → docs/market_news/<ticker>/
  • notebook_llm/              → docs/notebooks/<ticker>/
  • 10-k/                      → docs/sec/10k.md   (index only, PDFs not copied)
  • 10-q/                      → docs/sec/10q.md   (index only, PDFs not copied)
  • 13-f/                      → docs/sec/13f.md
  • investor_day/              → docs/investor_day/
  • data/prices/ + data/fundamentals/
                               → docs/data/<ticker>/  (charts + CSV downloads)
  • README.md                  → enriches docs/index.md

Run locally:   python scripts/build_docs.py
Run in CI:     automatically called before `mkdocs build`
"""

from __future__ import annotations

import hashlib
import html
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import date
from pathlib import Path

# The price store and the statistics derived from it. Safe to import at module
# scope: the analysis package defers every heavy dependency (pandas, yfinance,
# plotly) to inside its functions, and both of these modules are pure standard
# library — so the docs build stays dependency-light and offline.
from analysis.data import (fundamental_analytics, fundamentals,
                          intrinsic_value, price_analytics, prices)

# ── Paths ────────────────────────────────────────────────────────────────────
ROOT       = Path(__file__).resolve().parent.parent
DOCS       = ROOT / "docs"
DOCS_ZH    = ROOT / "docs" / "zh"
SITE       = ROOT / "site"

SRC_STOCK    = ROOT / "ai_gen_report" / "stock"
SRC_FUNDAMENTAL = ROOT / "ai_gen_report" / "fundamental"
SRC_TECHNICAL   = ROOT / "ai_gen_report" / "technical"
PRICES_DIR      = ROOT / "data" / "prices"           # committed OHLCV store; chart payloads are derived from it
FUNDAMENTALS_DIR = ROOT / "data" / "fundamentals"    # committed quarterly statements; ratios are derived from it
SRC_MARKET_NEWS = ROOT / "ai_gen_report" / "market_news"
SRC_NOTEBOOK = ROOT / "notebook_llm"
SRC_10K      = ROOT / "10-k"
SRC_10Q      = ROOT / "10-q"
SRC_13F      = ROOT / "13-f"
SRC_6K       = ROOT / "6-k"
SRC_INV_DAY  = ROOT / "investor_day"

TODAY = date.today().isoformat()
# Fixed once at module load so retention filtering is identical across the
# sequential EN/ZH builds even if the run crosses midnight.
TODAY_DATE = date.fromisoformat(TODAY)

# ── Site root path (must match site_url in mkdocs.yml) ───────────────────────
# Used to build absolute cross-language links so the ZH index can link to the
# EN report pages instead of duplicating all files.
SITE_BASE = "/finance_data"

# ── Publishing controls ───────────────────────────────────────────────────────
# Perf fix #4 — retention window. Reports / market-news older than this many
# days are NOT mirrored into the published site (the source files under
# ai_gen_report/ are never touched, so this is fully reversible). This caps the
# deploy payload, build time, and search-index size as daily reports accumulate.
# Set REPORT_RETENTION_DAYS=0 to publish everything.
RETENTION_DAYS = int(os.environ.get("REPORT_RETENTION_DAYS", "120"))

# Perf fix #1 — search-index slimming. Merged into the front matter of dated
# report / news / notebook *body* pages so the MkDocs Material search plugin
# skips their (very large) full text. Index & landing pages stay searchable, so
# tickers and report titles remain discoverable while search_index.json stays
# small. These are YAML lines, not a full block — copy_file merges them with
# whatever front matter the source file already carries.
SEARCH_EXCLUDE_META = "search:\n  exclude: true"

_DATE_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")

# A ticker's newest daily-type report older than this gets a notice on its page.
# MRVL and SKHY left the technical schedule, and their pages kept opening on
# July and August reports with nothing to say they were no longer updated.
STALE_REPORT_DAYS = 7
SCHEDULE_FILE = ROOT / "scripts" / ".ticker_schedule.json"
_SCHEDULE_KIND = {"fundamental_analysis": "fundamental", "technical_analysis": "technical"}


def _file_date(f: Path) -> "date | None":
    """Parse a YYYY-MM-DD date embedded in a filename; None if absent/invalid."""
    m = _DATE_RE.search(f.name)
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def within_retention(f: Path) -> bool:
    """True if f should be published: recent enough, undated, or retention off.

    Undated files (hand-written pages, indexes) always publish.
    """
    if RETENTION_DAYS <= 0:
        return True
    d = _file_date(f)
    if d is None:
        return True
    return (TODAY_DATE - d).days <= RETENTION_DAYS


# Number of most-recent reports shown directly per section; the rest are tucked
# into a collapsible "Show N older reports" block so daily reports don't produce
# a giant wall of links.
RECENT_COUNT = 8


def by_date_desc(files: list[Path]) -> list[Path]:
    """Sort report files newest-first by the date embedded in the filename,
    falling back to reverse filename order for undated files."""
    return sorted(files, key=lambda f: (_file_date(f) or date.min, f.name), reverse=True)


# Report category is carried in the filename prefix that generate_analysis.py
# writes (see ANALYSIS_TYPES' filename_prefix). Naming the rule once keeps the
# per-ticker page and the top-level index from ever disagreeing about which
# section a report belongs in.
TECHNICAL_PREFIX = "technical_"
FUNDAMENTAL_PREFIX = "fundamental_"


def split_by_type(md_files: list[Path]) -> "tuple[list[Path], list[Path], list[Path]]":
    """Split report files into (technical, fundamental, other), newest-first."""
    return (
        by_date_desc([f for f in md_files if f.name.startswith(TECHNICAL_PREFIX)]),
        by_date_desc([f for f in md_files if f.name.startswith(FUNDAMENTAL_PREFIX)]),
        by_date_desc([f for f in md_files
                      if not f.name.startswith((TECHNICAL_PREFIX, FUNDAMENTAL_PREFIX))]),
    )


def report_label(f: Path) -> str:
    """Human-friendly label for a dated report file: 'YYYY-MM-DD · Provider'.

    Drops the redundant analysis-type prefix (the section heading already says
    it) and falls back to a title-cased stem for files without an embedded date.
    """
    m = _DATE_RE.search(f.stem)
    if not m:
        return f.stem.replace("_", " ").title()
    date_str = m.group(0)
    provider = f.stem[m.end():].strip("_-").replace("_", " ").title()
    return f"{date_str} · {provider}" if provider else date_str

# ── Build mode ────────────────────────────────────────────────────────────────
# Pass --clean to force a full rebuild (deletes docs/ subdirs first).
# Default (incremental) skips files that haven't changed, cutting build time
# significantly on large repos.
_INCREMENTAL = "--clean" not in sys.argv

# ── Sample-build mode ─────────────────────────────────────────────────────────
# When SAMPLE_BUILD is set, cap the number of tickers/companies and the number
# of files built per directory so CI can exercise the whole pipeline on a tiny
# subset in seconds (see .github/workflows/sample_build.yml). This is a smoke
# test of the build code — it is never used by the production deploy from main.
SAMPLE_BUILD = os.environ.get("SAMPLE_BUILD", "").strip().lower() in ("1", "true", "yes")
SAMPLE_LIMIT = max(1, int(os.environ.get("SAMPLE_LIMIT", "3") or "3"))
# Optional comma-separated allowlist of tickers/companies to build in sample
# mode (matched case-insensitively against directory names). Lets CI target
# mermaid-heavy pages deterministically. Empty → just take the first N dirs.
SAMPLE_TICKERS = [s.strip().lower() for s in os.environ.get("SAMPLE_TICKERS", "").split(",") if s.strip()]


def _sample(items):
    """Cap a list to SAMPLE_LIMIT items in sample-build mode; else pass through."""
    items = list(items)
    return items[:SAMPLE_LIMIT] if SAMPLE_BUILD else items


def _sample_dirs(dirs):
    """Cap a list of ticker/company directories in sample mode. Honours
    SAMPLE_TICKERS when any match; otherwise falls back to the first N dirs."""
    if not SAMPLE_BUILD:
        return dirs
    dirs = list(dirs)
    if SAMPLE_TICKERS:
        picked = [d for d in dirs if d.name.lower() in SAMPLE_TICKERS]
        if picked:
            return picked[:SAMPLE_LIMIT]
    return dirs[:SAMPLE_LIMIT]


# Reports live across three roots: ai_gen_report/{fundamental,technical}/<ticker>
# (dedicated per-type dirs) and ai_gen_report/stock/<ticker> (other analysis
# types + legacy HTML). These helpers merge them per-ticker so the rest of
# build_reports() can keep treating a ticker as one flat file list.
def report_roots() -> list[Path]:
    """The report source roots, read live off module globals (not cached at
    import time) so tests can monkeypatch SRC_STOCK/SRC_FUNDAMENTAL/SRC_TECHNICAL."""
    return [SRC_FUNDAMENTAL, SRC_TECHNICAL, SRC_STOCK]


def merged_ticker_dirs() -> list[Path]:
    """Union of ticker names across the report roots, as sorted virtual Paths
    (only `.name` is meaningful — use ticker_files() to get real file lists)."""
    names = {d.name.lower() for root in report_roots() if root.exists() for d in root.iterdir() if d.is_dir()}
    return [Path(name) for name in sorted(names)]


def ticker_files(ticker: str) -> list[Path]:
    """All report files for a ticker, merged across the report roots."""
    files: list[Path] = []
    for root in report_roots():
        d = root / ticker
        if d.is_dir():
            files.extend(f for f in d.iterdir() if f.is_file())
    return sorted(files, key=lambda f: f.name)


# ── Language-specific text ────────────────────────────────────────────────────
LANG_TEXT = {
    "en": {
        # Name of this language, as the nav tab and language switcher label it.
        "lang_name": "English",
        "verdict_conflict": "⚠ Fundamental and technical disagree",
        "verdict_conflict_title": "Latest fundamental rating: {rating} · latest technical signal: {signal} ({score}/100). Each report stands alone; read both.",
        "signal_bullish": "bullish",
        "signal_bearish": "bearish",
        "signal_neutral": "neutral",
        "rating_strong_buy": "Strong buy",
        "rating_buy": "Buy",
        "rating_hold": "Hold",
        "rating_reduce": "Reduce",
        "rating_sell": "Sell",
        "verdict_label": "The report's verdict and the figures it was written against",
        "verdict_rating": "Rating",
        "verdict_signal": "Signal",
        "verdict_price": "Price",
        "verdict_fair": "Fair value",
        "verdict_mos": "Margin of safety",
        "verdict_score": "Score",
        "verdict_of": "of {n}",
        "verdict_support": "Support (S1)",
        "verdict_resistance": "Resistance (R1)",
        "hub_spark": "Last {n} closes",
        "last_updated": "Last updated",
        "last_built": "Last built",
        "sector": "Sector",
        "available_reports": "Available Reports",
        "latest_reports": "🆕 Latest Reports",
        "open_latest": "Open latest",
        "latest": "Latest",
        "show_older": "Show {n} older reports",
        "markdown_reports": "📄 Markdown Reports",
        "html_reports": "🌐 Interactive HTML Reports",
        "fundamental_analysis": "📊 Fundamental Analysis",
        "technical_analysis": "📈 Technical Analysis",
        "other_reports": "🗂️ Other Reports",
        "price_target": "🎯 Price Target & Implied Return",
        "pt_scenario": "Scenario",
        "pt_prob": "Probability",
        "pt_target": "12M Target",
        "pt_current": "Current Price",
        "pt_return": "Implied Return",
        "pt_weighted": "Weighted Value",
        "pt_weighted_target": "Weighted Target",
        "pt_note": ("Scenario targets from the latest fundamental report ({report}); "
                    "current price as of {price_date} close. "
                    "Weighted value = probability × target."),
        "pt_note_default": "Probabilities are default Bear/Base/Bull weights (the report gave no probability column).",
        "analysis_reports": "Analysis Reports",
        "reports_nav_title": "AI Gen Reports",
        "market_news": "Market News",
        "market_news_desc": "AI-generated daily market news and stock-specific headline analysis",
        "ai_generated": "AI-generated investment research reports",
        "disclaimer": "Disclaimer",
        "disclaimer_text": "All reports are for educational purposes only and do not constitute investment advice.",
        "report_index": "Report Index",
        "ticker": "Ticker",
        "company": "Company",
        "files": "Files",
        "reports": "Reports",
        "ai_notebooks": "NotebookLLM",
        "deep_dive": "Deep-dive analysis generated with Google NotebookLM",
        "research_docs": "📑 Research Documents",
        "notes_outlines": "📝 Notes & Outlines",
        "about_notebooklm": "About NotebookLLM Reports",
        "notebooklm_desc": "These documents are AI-synthesised research reports created using Google NotebookLM from primary source materials (10-K filings, investor presentations, earnings calls). They provide deep-dive analysis from a structured, document-grounded AI perspective.",
        "sec_filings": "SEC Filings",
        "annual_reports": "10-K Annual Reports",
        "sec_annual_desc": "SEC annual filings (Form 10-K) stored locally",
        "total": "Total",
        "companies": "companies",
        "last_indexed": "Last indexed",
        "file_location": "File Location",
        "file_location_desc": "10-K PDFs are stored in the `10-k/` directory of the repository. Clone the repo to access them locally",
        "company_index": "Company Index",
        "years": "Years",
        "view_filings": "View Filings",
        "annual_filings_for": "Annual Filings for",
        "quarterly_filings_for": "Quarterly Filings for",
        "year": "Year",
        "period": "Period",
        "filename": "Filename",
        "view": "View",
        "back_to_index": "Back to 10-K Index",
        "back_to_10q_index": "Back to 10-Q Index",
        "download_more": "Download More Filings",
        "download_desc": "Use the included Python scripts to download additional 10-K filings",
        "download_desc_10q": "Use the included Python scripts to download additional 10-Q filings",
        "quarterly_reports": "10-Q Quarterly Reports",
        "sec_quarterly_desc": "SEC quarterly filings (Form 10-Q) stored locally",
        "file_location_desc_10q": "10-Q PDFs are stored in the `10-q/` directory of the repository. Clone the repo to access them locally",
        "quarterly_desc": "Quarterly SEC filings",
        "institutional_holdings": "13-F Institutional Holdings",
        "institutional_desc": "13-F filings track institutional investment managers' holdings",
        "current_reports": "6-K Current Reports",
        "foreign_desc": "Foreign private issuer current reports",
        "investor_day": "Investor Day Materials",
        "investor_day_desc": "Company presentations from investor days and analyst events",
        "presentations": "Presentations",
        "download_scripts": "Download Scripts",
        "nav_home": "Home",
        "scripts_desc": "Python and Bash tools for batch-downloading SEC filings",
        # ── Price Data section ──
        "p_download": "📥 Download",
        "p_per_ticker_desc": "Per-ticker CSV links are in the table below, and on each ticker's page.",
        "p_columns": "CSV columns",
        "p_columns_desc": (
            "One row per trading session, oldest first. Prices are split- and "
            "dividend-adjusted, so a return computed from `close` is a total return. "
            "`div` and `split` carry the event on the day it happened and are empty otherwise."
        ),
        "p_coverage": "Coverage",
        "p_last": "Last",
        "p_52w_range": "52W Range",
        "p_avg_vol": "Avg Vol (30D)",
        "p_bars": "Bars",
        "p_returns": "📈 Returns",
        "p_key_stats": "📊 Key Statistics",
        "p_metric": "Metric",
        "p_value": "Value",
        "p_last_close": "Last close",
        "p_52w_high": "52-week high",
        "p_52w_low": "52-week low",
        "p_of_range": "of range",
        "p_vol_short": "Volatility (1Y)",
        "p_from_high": "From 52-week high",
        "p_range_pos": "Position in 52-week range",
        "p_ath": "Highest price on record",
        "p_max_dd": "Max drawdown (stored history)",
        "p_vol_1y": "Annualised volatility (1Y)",
        "p_cagr": "CAGR (stored history)",
        "p_drawdown": "📉 Drawdown from Peak",
        "p_volatility": "🌡️ Rolling Volatility",
        "p_distribution": "🎲 Daily Return Distribution",
        "p_monthly": "🗓️ Monthly Returns",
        "p_monthly_desc": (
            "Calendar-month returns; the year column chains its months, so it only "
            "appears for years covered from January onward."
        ),
        "p_year": "Year",
        "p_year_total": "Total",
        "p_csv_desc": "raw daily OHLCV, {n:,} rows",
        "p_prices_json_desc": "the full history in the JSON shape the candlestick chart consumes",
        "p_analytics_json_desc": "pre-computed drawdown, rolling volatility and return histogram",
        "p_disclaimer": (
            "Price data is sourced from Yahoo Finance and provided as-is for research and "
            "educational use. It is not verified against an official exchange feed and must "
            "not be relied on for trading decisions."
        ),
        # ── Financials section ──
        "f_coverage": "Coverage",
        "f_coverage_desc": (
            "Only SEC registrants filing US-GAAP have XBRL facts to read, so ETFs, "
            "non-US listings and IFRS filers (TSM, GRAB, NU, NBIS) are absent rather "
            "than empty."
        ),
        "f_statements": "💰 Statements",
        "f_profitability": "📊 Profitability",
        "f_valuation": "⚖️ Valuation",
        "f_revenue": "Revenue",
        "f_yoy": "YoY",
        "f_eps_basic": "EPS (basic)",
        "f_eps_diluted": "EPS (diluted)",
        "f_operating_income": "Operating Income",
        "f_net_income": "Net Income",
        "f_opex": "Operating Expenses",
        "f_rnd": "R&D",
        "f_sga": "SG&A",
        "f_cash_flow": "Cash Flow",
        "f_ocf": "Operating CF",
        "f_fcf": "Free CF",
        "f_cash_debt": "Cash & Debt",
        "f_cash": "Cash & investments",
        "f_debt": "Total debt",
        "f_margins": "Margins",
        "f_gross_margin": "Gross",
        "f_operating_margin": "Operating",
        "f_net_margin": "Net",
        "f_row_gross_margin": "Gross margin",
        "f_row_operating_margin": "Operating margin",
        "f_row_net_margin": "Net margin",
        "f_returns": "Return on Capital",
        "f_ros": "Return on Sales",
        "f_pe": "P/E",
        "f_ps": "P/S",
        "f_pb": "P/B",
        "f_ev_sales": "EV/Sales",
        "f_ev_ebitda": "EV/EBITDA",
        "f_pe_bands": "P/E Bands",
        "f_price": "Price",
        "f_periods": "Periods",
        "f_latest_quarter": "Latest quarter",
        "f_ttm": "TTM",
        "f_key_figures": "📋 Key Figures",
        "f_filed": "Filed",
        "f_source_filing": "Source filing",
        "f_csv_desc": "reported quarterly statements, {n} periods",
        "f_json_desc": "every derived series the charts on this page consume",
        "f_quarterly_note": (
            "Figures are per fiscal quarter. Filers report cash flow and many income "
            "items year-to-date and stop tagging the fourth quarter separately, so a "
            "discrete quarter is reconciled by differencing consecutive year-to-date "
            "figures — arithmetic on reported numbers, not an estimate. A blank cell "
            "means the company does not tag that concept."
        ),
        "f_snapshot": "💵 Financials (TTM)",
        "f_snapshot_note": (
            "Trailing twelve months from the company's own SEC filings, as of "
            "{period} ({form}). Valuation multiples use the close on that date."
        ),
        "f_see_all": "All financial charts",
        "f_disclaimer": (
            "Figures come from SEC XBRL filings and are provided as-is for research and "
            "educational use. Concept mapping across filers is imperfect and restatements "
            "are not tracked; verify against the filing itself before relying on any number."
        ),
        # ── Market Data: the merged Price + Financials section ──
        "md": "Market Data",
        "md_desc": "{n} tickers · daily prices and reported quarterly statements",
        "md_intro": (
            "Price and fundamentals for the same company, on one page. Both come from "
            "committed datasets in this repository — daily OHLCV under `data/prices/`, "
            "refreshed nightly from Yahoo Finance, and reported quarterly statements "
            "under `data/fundamentals/`, taken from each company's own SEC filings via "
            "the XBRL `companyfacts` API. Every chart and every ratio below is derived "
            "from those two files at build time, so the picture and the download can "
            "never disagree."
        ),
        "md_no_data": "No market data found.",
        "md_tab_overview": "🧭 Overview",
        "md_tab_price": "📈 Price",
        "md_tab_financials": "💰 Financials",
        "md_tab_valuation": "⚖️ Valuation",
        "md_tab_data": "📥 Data & glossary",
        "md_tabs_hint": (
            "<b>{n} tabs</b> — the rest of this page is behind them. "
            "Click to switch between price history, financial statements, "
            "valuation, intrinsic value and the raw data."
        ),
        "md_back_to_index": "← Back to Market Data",
        "md_more": "Full price history, financial statements & CSV downloads",
        "md_price_only": "No SEC fundamentals for this ticker — price data only.",
        "md_price_missing": "No price store for this ticker — financial statements only.",
        "md_moved": "This page has moved",
        "md_moved_body": "Price Data and Financials are now one **Market Data** section.",
        "md_open": "Open the Market Data page",
        "md_file_prices": "Prices",
        "md_file_financials": "Financials",
        "md_zip": "market_data.zip",
        "md_zip_desc": "every ticker's price and financials CSV in one archive ({n} tickers)",
        "md_manifest_desc": (
            "machine-readable summary of every ticker — last close, returns, "
            "volatility, TTM revenue, margins, multiples and file URLs"
        ),
        # Axis captions. Lightweight Charts prints the axis values but has no
        # concept of an axis title, so these are drawn as DOM text beside the
        # canvas — the "what am I looking at" the charts were missing.
        "ax_quarter": "Fiscal quarter",
        "ax_session": "Trading session",
        "ax_month": "Month",
        "ax_return_bucket": "Daily return bucket",
        "ax_usd": "USD",
        "ax_usd_share": "USD per share",
        "ax_pct": "% of revenue",
        "ax_pct_plain": "%",
        "ax_growth": "YoY growth %",
        "ax_annualised": "Annualised %",
        "ax_multiple": "× (multiple)",
        "ax_sessions": "Sessions",
        "ax_drawdown": "% below peak",
        # ── What each chart means ──
        "f_revenue_note": (
            "Total sales booked in each fiscal quarter (bars, left-to-right in time) "
            "against the same quarter a year earlier (line). The year-on-year line "
            "strips out seasonality, which a quarter-on-quarter comparison cannot."
        ),
        "f_operating_income_note": (
            "Profit from running the business — revenue less cost of sales and operating "
            "expenses, before interest and tax. This is the line that says whether the "
            "core operation makes money."
        ),
        "f_net_income_note": (
            "The bottom line: what is left for shareholders after every cost, including "
            "interest, tax and one-offs. It moves around more than operating income "
            "because one-offs land here."
        ),
        "f_eps_note": (
            "Net income divided by the share count, assuming every option and "
            "convertible is exercised. Buybacks lift it without the business earning "
            "more; issuance dilutes it without the business earning less."
        ),
        "f_opex_note": (
            "What the company spends to run and grow itself, split into research & "
            "development and selling, general & administrative. The bands stack, so the "
            "outer edge is the combined total."
        ),
        "f_cash_flow_note": (
            "Cash actually generated by operations, and what survives after capital "
            "spending (free cash flow = operating cash flow − capex). Profit is an "
            "opinion; cash flow is closer to a fact."
        ),
        "f_cash_debt_note": (
            "Cash and short-term investments against total borrowings. Cash above debt "
            "is a net-cash balance sheet — the company could repay everything tomorrow."
        ),
        "f_margins_note": (
            "How much of each revenue dollar survives: after the direct cost of the "
            "product (gross), after the cost of running the company (operating), and "
            "after everything including tax (net). Computed on trailing twelve months."
        ),
        "f_returns_note": (
            "How hard the capital works. ROE = profit ÷ shareholders' equity, ROA = "
            "profit ÷ all assets, ROIC = after-tax operating profit ÷ the debt and "
            "equity actually invested. ROIC is the one that ignores how the business "
            "was financed."
        ),
        "f_ros_note": (
            "Operating profit as a share of revenue — the same idea as operating margin, "
            "kept alongside the return series for comparison."
        ),
        "f_pe_note": (
            "Price ÷ trailing-twelve-month earnings per share: how many dollars the "
            "market pays for one dollar of annual profit. 20× means it would take twenty "
            "years of today's earnings to repay today's price. High means the market "
            "expects growth — or that earnings are temporarily depressed."
        ),
        "f_ps_note": (
            "Price ÷ trailing-twelve-month revenue per share. The multiple of last "
            "resort for a company that has sales but no profit yet, since it says "
            "nothing about whether those sales ever convert to cash."
        ),
        "f_pb_note": (
            "Price ÷ book value per share, where book value is assets minus "
            "liabilities. Meaningful for banks and asset-heavy businesses; close to "
            "meaningless where the real assets are brands and code, which the balance "
            "sheet never records."
        ),
        "f_ev_sales_note": (
            "Enterprise value ÷ revenue. Enterprise value is market cap plus debt minus "
            "cash — what it would cost to buy the whole business outright — so unlike "
            "P/S it is not flattered by a large cash pile."
        ),
        "f_ev_ebitda_note": (
            "Enterprise value ÷ earnings before interest, tax, depreciation and "
            "amortisation. The standard acquisition yardstick, because it compares "
            "companies before their financing and accounting choices diverge."
        ),
        "p_drawdown_note": (
            "How far the close sits below its own running all-time high. Zero means a "
            "new high; −40% means you would need a 67% gain just to get back to even."
        ),
        "p_volatility_note": (
            "The standard deviation of daily returns over the last {window} sessions, "
            "scaled to a year. 30% roughly means a one-in-three chance of ending the "
            "year more than 30% away from where it started."
        ),
        "p_distribution_note": (
            "How many sessions landed in each daily-move bucket. Fat tails on either "
            "side mean the average day is a poor description of a typical day."
        ),
        "f_pe_bands_note": (
            "The monthly close (blue) against what the price would have been at this "
            "ticker's own historical P/E levels. Above the top band the market is "
            "paying more for these earnings than it ever has; below the bottom band, "
            "less. The bands say what has been paid, not what it is worth."
        ),
        # ── Glossary ──
        "g_title": "📖 How to read these charts",
        "g_intro": (
            "Every term used on this page, in one place. Ratios are computed on "
            "trailing twelve months (the last four reported quarters) unless stated "
            "otherwise, so a single seasonal quarter never distorts them."
        ),
        "g_term": "Term",
        "g_means": "What it means",
        "g_rows": [
            ("TTM", "Trailing twelve months — the last four reported quarters added together. Used instead of a single quarter so seasonality and one-off quarters do not distort a ratio."),
            ("YoY", "Year-on-year: this quarter against the same quarter a year earlier."),
            ("Gross margin", "Revenue less the direct cost of the product, as a share of revenue. What the product itself earns before any company overhead."),
            ("Operating margin", "Operating profit as a share of revenue — after R&D and SG&A, before interest and tax."),
            ("Net margin", "Net profit as a share of revenue, after everything including tax."),
            ("EPS (diluted)", "Net income per share, assuming every option and convertible is exercised."),
            ("FCF", "Free cash flow: operating cash flow minus capital expenditure. The cash left over for dividends, buybacks and debt repayment."),
            ("ROE", "Return on equity: profit ÷ shareholders' equity. Flattered by debt, since borrowing shrinks the denominator."),
            ("ROA", "Return on assets: profit ÷ total assets. Unflattered by debt, and correspondingly lower."),
            ("ROIC", "Return on invested capital: after-tax operating profit ÷ (debt + equity). The cleanest read on whether the business earns more than its capital costs."),
            ("P/E", "Price ÷ earnings per share. Dollars paid for one dollar of annual profit. Undefined when earnings are negative."),
            ("P/S", "Price ÷ revenue per share. Used where there is no profit to divide by."),
            ("P/B", "Price ÷ book value per share (assets − liabilities). Informative for banks; close to meaningless for software."),
            ("EV", "Enterprise value: market cap + total debt − cash. What buying the whole business outright would cost."),
            ("EV/EBITDA", "Enterprise value ÷ earnings before interest, tax, depreciation and amortisation. Compares companies before financing and accounting choices diverge."),
            ("Drawdown", "How far below its own running all-time high the price sits, in percent."),
            ("Volatility", "Standard deviation of daily returns, annualised. A measure of how far the price typically wanders, not of which direction."),
            ("CAGR", "Compound annual growth rate: the single yearly rate that turns the first close into the last."),
            ("Max drawdown", "The deepest peak-to-trough fall in the stored history — the worst loss a buy-and-hold holder would have sat through."),
            ("EBITDA", "Earnings before interest, tax, depreciation and amortisation: operating income plus D&A. A rough proxy for cash earnings before financing choices."),
            ("SBC", "Stock-based compensation: pay in shares rather than cash. A real cost to shareholders through dilution, though it never leaves the bank account."),
            ("WACC", "Weighted average cost of capital: the return lenders and shareholders together require, weighted by how much of each funds the business."),
            ("Beta", "How much a stock moves with the market: 1.5 means it has tended to move 1.5% for every 1% market move. Drives the cost of equity."),
            ("DCF", "Discounted cash flow: the value today of future per-share earnings or cash flow, each year discounted by the required return."),
            ("Margin of safety", "(Fair value − price) ÷ fair value. Positive means trading below the model's value; negative means above it."),
            ("Reverse DCF", "The growth rate today's price implies, found by running the DCF backwards from the price."),
            ("Altman Z-score", "A weighted mix of five balance-sheet and earnings ratios that predicts financial distress. Above 2.99 safe, below 1.81 distress."),
            ("Piotroski F-score", "Nine pass/fail tests of profitability, leverage and efficiency, year over year. 7–9 is strong, 0–3 weak."),
            ("Percentile rank", "The share of a multiple's own history at or below today's reading. 90 means dearer than nine periods in ten."),
        ],
        "g_avg": "avg",
        # ── Annual / strength / intrinsic-value views (section 6c) ──
        "md_tab_intrinsic": "🎯 Intrinsic value",
        "ax_fiscal_year": "Fiscal year",
        "f_annual": "Annual overview",
        "f_annual_desc": (
            "Each complete fiscal year side by side — the long view the quarterly charts "
            "below break down. Hover a bar for its exact figure. A series the company "
            "never reports (a dividend it does not pay) is left out rather than drawn at zero."
        ),
        "fa_rev": "Revenue, EBITDA & net income",
        "fa_rev_note": (
            "Sales, operating earnings before depreciation (EBITDA), and the bottom "
            "line. The gap between the bars is where costs, interest and tax go."
        ),
        "fa_cash_debt": "Cash vs. debt",
        "fa_cash_debt_note": (
            "Cash and short-term investments against total borrowings at each fiscal "
            "year end. Green taller than red is a net-cash balance sheet."
        ),
        "fa_cash_flow": "Cash flow, dividends & stock compensation",
        "fa_cash_flow_note": (
            "Operating cash flow, what is left after capex (free cash flow), accounting "
            "profit, cash paid as dividends, and stock-based compensation — a real cost "
            "that never touches cash, so it flatters cash flow."
        ),
        "fa_payout": "Shareholder returns",
        "fa_payout_note": (
            "Free cash flow against what went back to shareholders as dividends and "
            "buybacks. Returning more than the business generates has to be funded "
            "by debt or the cash pile."
        ),
        "fa_roic": "ROIC vs. WACC",
        "fa_roic_note": (
            "After-tax return on invested capital against the weighted average cost "
            "of that capital, each year. The line is the spread: above zero the business "
            "creates value on every dollar invested, below zero it destroys it."
        ),
        "l_revenue": "Revenue",
        "l_ebitda": "EBITDA",
        "l_net_income": "Net income",
        "l_cash": "Cash",
        "l_debt": "Debt",
        "l_ocf": "Operating cash flow",
        "l_fcf": "Free cash flow",
        "l_dividends": "Dividends",
        "l_sbc": "Stock-based comp.",
        "l_buybacks": "Buybacks",
        "l_roic": "ROIC %",
        "l_wacc": "WACC %",
        "l_spread": "ROIC − WACC",
        "vr_title": "Valuation vs. its own history",
        "vr_desc": (
            "Each multiple at today's price, on a rail running from its lowest to its "
            "highest TTM reading in the stored history. The tick is the median. Green "
            "is the cheapest third of its history, red the dearest — relative to "
            "itself, not to the market."
        ),
        "vr_rank": "above {n:.0f}% of its history",
        "vr_median": "median",
        "f_strength": "Financial strength",
        "f_strength_desc": (
            "Balance-sheet ratios on the latest twelve months, each marked strong / "
            "fair / weak against a conventional screening threshold. The thresholds are "
            "rules of thumb: a utility and a software company carry debt differently."
        ),
        "fs_cash_to_debt": "Cash-to-debt",
        "fs_cash_to_debt_note": "Cash and short-term investments ÷ total debt. Above 1 could repay everything today.",
        "fs_equity_to_asset": "Equity-to-asset",
        "fs_equity_to_asset_note": "Shareholders' equity ÷ total assets — how much of the balance sheet is owned outright.",
        "fs_debt_to_equity": "Debt-to-equity",
        "fs_debt_to_equity_note": "Total debt ÷ shareholders' equity. Higher means more of the business is financed by lenders.",
        "fs_debt_to_ebitda": "Debt-to-EBITDA",
        "fs_debt_to_ebitda_note": "Years of EBITDA it would take to repay all debt. Lenders get nervous above 4.",
        "fs_interest_coverage": "Interest coverage",
        "fs_interest_coverage_note": "Operating income ÷ interest expense. Below 3 a bad year threatens the interest bill.",
        "fs_current_ratio": "Current ratio",
        "fs_current_ratio_note": "Current assets ÷ current liabilities: can the next twelve months' bills be paid?",
        "fs_altman_z": "Altman Z-score",
        "fs_altman_z_note": "Bankruptcy-risk score. Above 2.99 is Altman's safe zone, below 1.81 distress.",
        "fs_piotroski": "Piotroski F-score",
        "fs_piotroski_note": "Nine pass/fail tests of profitability, leverage and efficiency, this year against last.",
        "fs_no_debt": "No debt",
        "tone_good": "Strong",
        "tone_fair": "Fair",
        "tone_weak": "Weak",
        "pio_title": "Piotroski F-score — the nine tests",
        "pio_test": "Test (this year vs. last)",
        "pio_result": "Passed",
        "pio_roa_positive": "Return on assets is positive",
        "pio_ocf_positive": "Operating cash flow is positive",
        "pio_roa_improving": "Return on assets improved",
        "pio_accruals": "Operating cash flow exceeds net income",
        "pio_leverage_falling": "Long-term debt ÷ assets fell",
        "pio_liquidity_improving": "Current ratio improved",
        "pio_no_dilution": "Share count did not grow",
        "pio_gross_margin_improving": "Gross margin improved",
        "pio_asset_turnover_improving": "Asset turnover improved",
        "iv_dcf": "DCF fair value",
        "iv_dcf_desc": (
            "A two-stage discounted cash flow on a per-share base: ten years at a "
            "growth-stage rate taken from the company's own history, ten more at a "
            "terminal rate, each year discounted back to today. It answers \"what "
            "is this worth if the past decade's growth roughly continues?\" — not "
            "\"what will it do?\""
        ),
        "iv_fair_value": "Fair value",
        "iv_price": "Price",
        "iv_mos": "Margin of safety",
        "iv_ratio": "price ÷ fair value = {r:.2f}×",
        "iv_verdict_sig_under": "Significantly undervalued",
        "iv_verdict_under": "Modestly undervalued",
        "iv_verdict_over": "Modestly overvalued",
        "iv_verdict_sig_over": "Significantly overvalued",
        "iv_gauge_under": "Undervalued",
        "iv_gauge_over": "Overvalued",
        "iv_input": "Input",
        "iv_value": "Value",
        "iv_basis": "Based on",
        "iv_basis_eps": "EPS (diluted, TTM)",
        "iv_basis_fcf": "Free cash flow per share (TTM)",
        "iv_base": "Per-share base",
        "iv_discount": "Discount rate",
        "iv_growth_stage": "Growth stage",
        "iv_terminal_stage": "Terminal stage",
        "iv_stage": "{years} years at {rate}",
        "iv_growth_src": "{years}Y {metric} CAGR",
        "iv_growth_clamped": "clamped from {raw}",
        "iv_growth_none": "no positive growth history; modelled flat",
        "iv_growth_value": "Growth-stage value",
        "iv_terminal_value": "Terminal-stage value",
        "iv_no_base_title": "No DCF for a loss-making company",
        "iv_negative_base": (
            "Both trailing EPS and free cash flow per share are negative. Discounting a "
            "loss forward does not produce a low fair value, it produces a meaningless "
            "one, so none is shown. Price ÷ sales on the Valuation tab is the usable "
            "yardstick until one of them turns positive."
        ),
        "iv_reverse": "Reverse DCF — what the price implies",
        "iv_reverse_desc": (
            "Run the same model backwards: the growth-stage rate at which fair value "
            "equals today's price. Compare it with what the company has actually "
            "delivered. An implied rate far above the history means the price needs "
            "the future to be much better than the past."
        ),
        "iv_implied": "Price implies",
        "iv_hist": "Actual",
        "iv_beyond": "> 100% / yr",
        "iv_sens": "Sensitivity",
        "iv_sens_desc": (
            "Fair value as the discount rate (rows) and growth-stage rate (columns) move "
            "around the base case, in bold. Green cells are above today's price of "
            "{price}, red below. If only the corner cells justify the price, so does "
            "only an optimistic set of assumptions."
        ),
        "iv_sens_corner": "Discount ↓ · Growth →",
        "iv_per_share": "Per-share data",
        "iv_per_share_desc": (
            "Compound annual growth over five, three and one fiscal years, then the "
            "last three fiscal years and the trailing twelve months, every figure per "
            "diluted share and split-adjusted. Price is the close on each fiscal year "
            "end, so its growth is a price return."
        ),
        "ps_eps": "EPS (diluted)",
        "ps_revenue": "Revenue / share",
        "ps_operating_income": "Operating income / share",
        "ps_ebitda": "EBITDA / share",
        "ps_fcf": "Free cash flow / share",
        "ps_dividends": "Dividends / share",
        "ps_book_value": "Book value / share",
        "ps_price": "Price",
        "iv_wacc": "Cost of capital (WACC)",
        "iv_wacc_desc": (
            "What investors require for funding the business, weighted by how it is "
            "funded. Equity's cost comes from CAPM, with beta measured on three years "
            "of weekly returns against {proxy}; debt's from the interest it actually "
            "paid, after tax."
        ),
        "w_rf": "Risk-free rate (10Y Treasury, assumed)",
        "w_beta": "Beta",
        "w_erp": "Equity risk premium (assumed)",
        "w_ke": "Cost of equity",
        "w_kd": "Cost of debt (pre-tax)",
        "w_tax": "Tax rate",
        "w_weights": "Weights: equity / debt",
        "w_roic_above": (
            "ROIC over the last twelve months is **{roic}**, above the **{wacc}** "
            "WACC: each dollar reinvested earns more than it costs."
        ),
        "w_roic_below": (
            "ROIC over the last twelve months is **{roic}**, below the **{wacc}** "
            "WACC: at today's returns, growth that needs capital destroys value."
        ),
        "iv_unavailable": "Not enough reported history to value this company yet.",
        "iv_disclaimer": (
            "A DCF is a model, not a measurement. Every output on this tab moves with "
            "its assumptions — the discount rate, the growth rate, the risk-free rate, "
            "the equity risk premium — all printed beside the result so you can redo it "
            "with your own. Not investment advice."
        ),
        # ── Hub index pages, report meta bar ──
        "hub_tickers": "Tickers covered",
        "hub_reports": "Reports published",
        "hub_types": "Report types",
        "hub_briefs": "News briefs",
        "hub_latest": "Latest",
        "hub_window": "Rolling {days}-day window",
        "hub_filter": "Filter by ticker, company or sector…",
        "hub_filter_label": "Filter tickers",
        "hub_no_match": "No ticker matches that filter.",
        "hub_sorted": "Sorted by ticker",
        "hub_open": "Open",
        "hub_read_latest": "Read latest brief",
        "hub_news_timeline": "Daily briefs",
        "hub_news_timeline_desc": "One brief per trading day, newest first.",
        "meta_back": "All {ticker} reports",
        "meta_back_news": "All {ticker} briefs",
        "meta_prev": "Older",
        "meta_next": "Newer",
        "meta_date": "Date",
        "meta_model": "Model",
        "meta_lang": "Language",
        "meta_generated": "Generated",
        "meta_nav_label": "Report navigation",
        "meta_stale_dropped": "No longer updated: {ticker} is not on the daily {type} schedule. This is its last {type} report, from {date} ({days} days ago).",
        "meta_stale_old": "This is the newest {type} report for {ticker}, from {date} ({days} days ago).",
    },
    "zh": {
        "lang_name": "繁體中文",
        # ── Hub index pages, report meta bar ──
        "hub_tickers": "涵蓋標的",
        "hub_reports": "已發布報告",
        "hub_types": "報告類型",
        "hub_briefs": "新聞摘要",
        "hub_latest": "最新",
        "hub_window": "滾動 {days} 天視窗",
        "hub_filter": "以代號、公司或產業篩選…",
        "hub_filter_label": "篩選標的",
        "hub_no_match": "沒有符合條件的標的。",
        "hub_sorted": "依代號排序",
        "hub_open": "開啟",
        "hub_read_latest": "閱讀最新摘要",
        "hub_news_timeline": "每日摘要",
        "hub_news_timeline_desc": "每個交易日一份，最新在前。",
        "meta_back": "{ticker} 全部報告",
        "meta_back_news": "{ticker} 全部新聞摘要",
        "meta_prev": "較舊",
        "meta_next": "較新",
        "meta_date": "日期",
        "meta_model": "模型",
        "meta_lang": "語言",
        "meta_generated": "生成",
        "meta_nav_label": "報告導覽",
        "meta_stale_dropped": "已停止更新：{ticker} 不在每日{type}排程中。這是最後一份{type}報告，日期 {date}（{days} 天前）。",
        "meta_stale_old": "這是 {ticker} 最新的{type}報告，日期 {date}（{days} 天前）。",
        "verdict_conflict": "⚠ 基本面與技術面結論相反",
        "verdict_conflict_title": "最新基本面評級：{rating}・最新技術面訊號：{signal}（{score}/100）。兩份報告各自獨立，請一併閱讀。",
        "signal_bullish": "偏多",
        "signal_bearish": "偏空",
        "signal_neutral": "中性",
        "rating_strong_buy": "強烈買入",
        "rating_buy": "買入",
        "rating_hold": "持有",
        "rating_reduce": "減碼",
        "rating_sell": "賣出",
        "verdict_label": "報告結論與撰寫當下的數據",
        "verdict_rating": "評級",
        "verdict_signal": "訊號",
        "verdict_price": "股價",
        "verdict_fair": "合理價值",
        "verdict_mos": "安全邊際",
        "verdict_score": "評分",
        "verdict_of": "滿分 {n}",
        "verdict_support": "支撐 (S1)",
        "verdict_resistance": "壓力 (R1)",
        "hub_spark": "最近 {n} 個收盤價",
        "last_updated": "最後更新",
        "last_built": "最後建置",
        "sector": "產業",
        "available_reports": "可用報告",
        "latest_reports": "🆕 最新報告",
        "open_latest": "查看最新",
        "latest": "最新",
        "show_older": "顯示其他 {n} 份報告",
        "markdown_reports": "📄 Markdown 報告",
        "html_reports": "🌐 互動式 HTML 報告",
        "fundamental_analysis": "📊 基本面分析",
        "technical_analysis": "📈 技術分析",
        "other_reports": "🗂️ 其他報告",
        "price_target": "🎯 目標價與隱含報酬率",
        "pt_scenario": "情境",
        "pt_prob": "發生機率",
        "pt_target": "12M 目標價",
        "pt_current": "當前股價",
        "pt_return": "隱含報酬率",
        "pt_weighted": "權重期望值",
        "pt_weighted_target": "加權目標價",
        "pt_note": ("情境目標價取自最新基本面報告（{report}）；當前股價為 {price_date} 收盤價。"
                    "權重期望值 = 發生機率 × 目標價。"),
        "pt_note_default": "發生機率採用預設的悲觀／基準／樂觀權重（報告未提供機率欄位）。",
        "analysis_reports": "分析報告",
        "reports_nav_title": "AI 生成報告",
        "market_news": "市場新聞",
        "market_news_desc": "AI 生成的每日市場新聞與個股消息彙整",
        "ai_generated": "AI 生成的投資研究報告",
        "disclaimer": "免責聲明",
        "disclaimer_text": "所有報告僅供教育目的，不構成投資建議。",
        "report_index": "報告索引",
        "ticker": "股票代號",
        "company": "公司",
        "files": "檔案",
        "reports": "報告",
        "ai_notebooks": "NotebookLLM",
        "deep_dive": "使用 Google NotebookLM 生成的深度分析",
        "research_docs": "📑 研究文件",
        "notes_outlines": "📝 筆記與大綱",
        "about_notebooklm": "關於 NotebookLLM 報告",
        "notebooklm_desc": "這些文件是使用 Google NotebookLM 從主要來源資料（10-K 文件、投資者簡報、財報電話會議）創建的 AI 綜合研究報告。它們從結構化、基於文件的 AI 視角提供深度分析。",
        "sec_filings": "SEC 文件",
        "annual_reports": "10-K 年度報告",
        "sec_annual_desc": "本地儲存的 SEC 年度文件（Form 10-K）",
        "total": "總計",
        "companies": "家公司",
        "last_indexed": "最後索引",
        "file_location": "檔案位置",
        "file_location_desc": "10-K PDF 檔案儲存在存儲庫的 `10-k/` 目錄中。複製存儲庫以在本地訪問它們",
        "company_index": "公司索引",
        "years": "年份",
        "view_filings": "查看文件",
        "annual_filings_for": "年度文件 —",
        "quarterly_filings_for": "季度文件 —",
        "year": "年份",
        "period": "期間",
        "filename": "檔案名稱",
        "view": "查看",
        "back_to_index": "返回 10-K 索引",
        "back_to_10q_index": "返回 10-Q 索引",
        "download_more": "下載更多文件",
        "download_desc": "使用包含的 Python 腳本下載額外的 10-K 文件",
        "download_desc_10q": "使用包含的 Python 腳本下載額外的 10-Q 文件",
        "quarterly_reports": "10-Q 季度報告",
        "sec_quarterly_desc": "本地儲存的 SEC 季度文件（Form 10-Q）",
        "file_location_desc_10q": "10-Q PDF 檔案儲存在存儲庫的 `10-q/` 目錄中。複製存儲庫以在本地訪問它們",
        "quarterly_desc": "季度 SEC 文件",
        "institutional_holdings": "13-F 機構持股",
        "institutional_desc": "13-F 文件追蹤機構投資管理者的持股",
        "current_reports": "6-K 當前報告",
        "foreign_desc": "外國私人發行人當前報告",
        "investor_day": "投資者日資料",
        "investor_day_desc": "來自投資者日和分析師活動的公司簡報",
        "presentations": "簡報",
        "download_scripts": "下載腳本",
        "nav_home": "首頁",
        "scripts_desc": "用於批量下載 SEC 文件的 Python 和 Bash 工具",
        # ── Price Data section ──
        "p_download": "📥 下載",
        "p_per_ticker_desc": "個別標的的 CSV 連結請見下方表格，或各標的頁面。",
        "p_columns": "CSV 欄位",
        "p_columns_desc": (
            "每個交易日一列，由舊到新。價格已還原股票分割與股利，"
            "因此以 `close` 計算的報酬率即為總報酬。"
            "`div` 與 `split` 僅在事件發生當日有值，其餘為空。"
        ),
        "p_coverage": "涵蓋標的",
        "p_last": "最新價",
        "p_52w_range": "52 週區間",
        "p_avg_vol": "30 日均量",
        "p_bars": "資料筆數",
        "p_returns": "📈 報酬率",
        "p_key_stats": "📊 關鍵統計",
        "p_metric": "指標",
        "p_value": "數值",
        "p_last_close": "最新收盤",
        "p_52w_high": "52 週高點",
        "p_52w_low": "52 週低點",
        "p_of_range": "區間位置",
        "p_vol_short": "波動率（1 年）",
        "p_from_high": "距 52 週高點",
        "p_range_pos": "於 52 週區間位置",
        "p_ath": "歷史最高價",
        "p_max_dd": "最大回撤（資料期間）",
        "p_vol_1y": "年化波動率（1 年）",
        "p_cagr": "年化報酬率 CAGR（資料期間）",
        "p_drawdown": "📉 距高點回撤",
        "p_volatility": "🌡️ 滾動波動率",
        "p_distribution": "🎲 日報酬分布",
        "p_monthly": "🗓️ 月報酬",
        "p_monthly_desc": (
            "各日曆月份的報酬率；年度欄位由各月份連乘而得，"
            "因此僅在資料自 1 月起完整涵蓋的年度才會顯示。"
        ),
        "p_year": "年度",
        "p_year_total": "全年",
        "p_csv_desc": "原始每日 OHLCV，共 {n:,} 列",
        "p_prices_json_desc": "K線圖使用的完整歷史 JSON",
        "p_analytics_json_desc": "預先計算的回撤、滾動波動率與報酬分布",
        "p_disclaimer": (
            "股價資料來自 Yahoo Finance，僅供研究與教育用途，未與官方交易所行情核對，"
            "不得作為交易決策依據。"
        ),
        # ── Financials section ──
        "f_coverage": "資料涵蓋範圍",
        "f_coverage_desc": (
            "僅有向 SEC 申報且採用 US-GAAP 的發行人具備可讀取的 XBRL 資料，"
            "因此 ETF、非美股掛牌與採用 IFRS 的發行人（TSM、GRAB、NU、NBIS）並未收錄，"
            "而非顯示為空白。"
        ),
        "f_statements": "💰 財務報表",
        "f_profitability": "📊 獲利能力",
        "f_valuation": "⚖️ 估值",
        "f_revenue": "營收",
        "f_yoy": "年增率",
        "f_eps_basic": "每股盈餘",
        "f_eps_diluted": "稀釋每股盈餘",
        "f_operating_income": "營業利益",
        "f_net_income": "淨利",
        "f_opex": "營業費用",
        "f_rnd": "研發費用",
        "f_sga": "管銷費用",
        "f_cash_flow": "現金流",
        "f_ocf": "營運現金流量",
        "f_fcf": "自由現金流量",
        "f_cash_debt": "現金與債務",
        "f_cash": "現金及短期投資",
        "f_debt": "總負債",
        "f_margins": "三率",
        "f_gross_margin": "毛利率",
        "f_operating_margin": "營業利益率",
        "f_net_margin": "淨利率",
        "f_row_gross_margin": "毛利率",
        "f_row_operating_margin": "營業利益率",
        "f_row_net_margin": "淨利率",
        "f_returns": "經營報酬率",
        "f_ros": "營收報酬率",
        "f_pe": "本益比",
        "f_ps": "股價營收比",
        "f_pb": "股價淨值比",
        "f_ev_sales": "EV/Sales",
        "f_ev_ebitda": "EV/EBITDA",
        "f_pe_bands": "本益比河流圖",
        "f_price": "股價",
        "f_periods": "期數",
        "f_latest_quarter": "最新一季",
        "f_ttm": "近四季",
        "f_key_figures": "📋 重點數據",
        "f_filed": "申報日",
        "f_source_filing": "來源文件",
        "f_csv_desc": "已申報之季度財務報表，共 {n} 期",
        "f_json_desc": "本頁圖表所使用之全部推導序列",
        "f_quarterly_note": (
            "數字以會計季度為單位。發行人之現金流量與多項損益項目係以年初至今累計方式申報，"
            "且通常不單獨標記第四季，因此單季數字係以相鄰累計數相減還原——"
            "此為對已申報數字的算術運算，並非估計值。空白表示該公司未標記該科目。"
        ),
        "f_snapshot": "💵 財報摘要（近四季）",
        "f_snapshot_note": (
            "取自該公司向 SEC 申報之文件，截至 {period}（{form}）。"
            "估值倍數以該日收盤價計算。"
        ),
        "f_see_all": "查看完整財報圖表",
        "f_disclaimer": (
            "數據來自 SEC XBRL 申報文件，僅供研究與教育用途。跨發行人之科目對應並不完美，"
            "且未追蹤財報重編；引用任何數字前請與原始申報文件核對。"
        ),
        # ── Market Data: the merged Price + Financials section ──
        "md": "市場數據",
        "md_desc": "{n} 檔標的 · 每日股價與已申報之季度財務報表",
        "md_intro": (
            "同一家公司的股價與財報，整合於同一頁。兩者皆取自本專案已提交的資料集——"
            "`data/prices/` 下的每日 OHLCV（每晚自 Yahoo Finance 更新），"
            "以及 `data/fundamentals/` 下、透過 XBRL `companyfacts` API 取得的季度財務報表。"
            "以下所有圖表與比率皆於建置時由這兩份檔案推導，因此圖表與下載檔永遠一致。"
        ),
        "md_no_data": "查無市場數據。",
        "md_tab_overview": "🧭 總覽",
        "md_tab_price": "📈 股價",
        "md_tab_financials": "💰 財報",
        "md_tab_valuation": "⚖️ 估值",
        "md_tab_data": "📥 資料與名詞",
        "md_tabs_hint": (
            "<b>共 {n} 個分頁</b>——本頁其餘內容都在其中，"
            "點擊即可在股價走勢、財務報表、估值、內在價值與原始資料之間切換。"
        ),
        "md_back_to_index": "← 返回市場數據",
        "md_more": "完整股價歷史、財務報表與 CSV 下載",
        "md_price_only": "此標的無 SEC 財報資料，僅提供股價數據。",
        "md_price_missing": "此標的無股價資料，僅提供財務報表。",
        "md_moved": "本頁已搬移",
        "md_moved_body": "「股價資料」與「財報數據」已合併為 **市場數據** 專區。",
        "md_open": "前往市場數據頁面",
        "md_file_prices": "股價",
        "md_file_financials": "財報",
        "md_zip": "market_data.zip",
        "md_zip_desc": "所有標的之股價與財報 CSV 合併封存（共 {n} 檔）",
        "md_manifest_desc": (
            "每檔標的之機器可讀摘要——最新收盤價、報酬率、波動度、"
            "近四季營收、利潤率、估值倍數與檔案網址"
        ),
        "ax_quarter": "財報季度",
        "ax_session": "交易日",
        "ax_month": "月份",
        "ax_return_bucket": "單日漲跌幅區間",
        "ax_usd": "美元",
        "ax_usd_share": "美元／股",
        "ax_pct": "占營收比重 %",
        "ax_pct_plain": "%",
        "ax_growth": "年增率 %",
        "ax_annualised": "年化 %",
        "ax_multiple": "× 倍數",
        "ax_sessions": "交易日數",
        "ax_drawdown": "距高點 %",
        "f_revenue_note": (
            "每一會計季度認列的總營收（柱狀，由左至右為時間），"
            "以及與去年同季相比的年增率（折線）。年增率可排除季節性影響，這是季對季比較做不到的。"
        ),
        "f_operating_income_note": (
            "本業經營所產生的獲利——營收扣除銷貨成本與營業費用，但尚未計入利息與稅負。"
            "這條線決定了核心業務本身是否賺錢。"
        ),
        "f_net_income_note": (
            "最終獲利：扣除包含利息、稅負與一次性項目在內的所有成本後，歸屬股東的金額。"
            "由於一次性項目落在這一層，其波動通常大於營業利益。"
        ),
        "f_eps_note": (
            "淨利除以股數，並假設所有選擇權與可轉債均已行使。"
            "庫藏股會在公司沒有多賺的情況下推升此數字；增資則會在公司沒有少賺的情況下稀釋它。"
        ),
        "f_opex_note": (
            "維持營運與成長所投入的費用，分為研發費用與管銷費用。"
            "兩段為堆疊呈現，因此外緣代表兩者合計。"
        ),
        "f_cash_flow_note": (
            "營運實際產生的現金，以及扣除資本支出後所剩下的部分"
            "（自由現金流量 = 營運現金流量 − 資本支出）。獲利是一種看法，現金流則更接近事實。"
        ),
        "f_cash_debt_note": (
            "現金及短期投資與總借款的對比。現金高於債務即為淨現金狀態——公司明天就能全數償還。"
        ),
        "f_margins_note": (
            "每一元營收最後留下多少：扣除產品直接成本後（毛利率）、"
            "扣除營運成本後（營業利益率）、以及扣除包含稅負在內的一切之後（淨利率）。以近四季計算。"
        ),
        "f_returns_note": (
            "資本的運用效率。ROE = 獲利 ÷ 股東權益，ROA = 獲利 ÷ 總資產，"
            "ROIC = 稅後營業利益 ÷ 實際投入的債權與股權。ROIC 是唯一不受融資方式影響的指標。"
        ),
        "f_ros_note": (
            "營業利益占營收的比重——與營業利益率同義，"
            "此處與經營報酬率並列以便對照。"
        ),
        "f_pe_note": (
            "股價 ÷ 近四季每股盈餘：市場為每一元年度獲利所支付的價格。"
            "20× 表示以今日盈餘水準需二十年才能回收今日股價。"
            "數值偏高代表市場預期成長——或代表盈餘暫時受壓抑。"
        ),
        "f_ps_note": (
            "股價 ÷ 近四季每股營收。對於有營收但尚無獲利的公司，這是不得已的估值方式，"
            "因為它完全無法說明這些營收是否終將轉化為現金。"
        ),
        "f_pb_note": (
            "股價 ÷ 每股淨值（資產減負債）。對銀行與重資產業具參考價值；"
            "對於真正資產是品牌與程式碼、而資產負債表從不記錄的公司則近乎無意義。"
        ),
        "f_ev_sales_note": (
            "企業價值 ÷ 營收。企業價值 = 市值 + 負債 − 現金，即買下整間公司的代價，"
            "因此不像股價營收比會被大量現金部位美化。"
        ),
        "f_ev_ebitda_note": (
            "企業價值 ÷ 稅息折舊攤銷前獲利。併購評價的標準尺度，"
            "因為它在各公司融資與會計選擇分歧之前就完成比較。"
        ),
        "p_drawdown_note": (
            "收盤價距離其自身歷史新高的幅度。0 代表創新高；"
            "−40% 則代表需要上漲 67% 才能回到原點。"
        ),
        "p_volatility_note": (
            "近 {window} 個交易日之日報酬標準差，年化後表示。"
            "30% 大致代表約三分之一的機率，一年後價格會偏離起點超過 30%。"
        ),
        "p_distribution_note": (
            "各單日漲跌幅區間的交易日數。兩側的厚尾代表「平均的一天」"
            "並不能代表「典型的一天」。"
        ),
        "f_pe_bands_note": (
            "月收盤價（藍線）對照該檔標的自身歷史本益比水準所對應的價格。"
            "高於最上緣代表市場為這些盈餘付出的價格高於以往；低於最下緣則相反。"
            "河流圖說明的是市場付過多少，而非其應有價值。"
        ),
        "g_title": "📖 圖表與名詞說明",
        "g_intro": (
            "本頁所使用的名詞彙整於此。除另有說明外，所有比率皆以近四季"
            "（最近四個已申報季度）計算，因此單一季節性季度不會造成失真。"
        ),
        "g_term": "名詞",
        "g_means": "意義",
        "g_rows": [
            ("TTM（近四季）", "最近四個已申報季度的合計。改用近四季而非單季，可避免季節性與一次性項目扭曲比率。"),
            ("YoY（年增率）", "本季與去年同季相比。"),
            ("毛利率", "營收扣除產品直接成本後占營收的比重，即產品本身在分攤公司管銷前所賺取的部分。"),
            ("營業利益率", "營業利益占營收的比重——已扣除研發與管銷費用，尚未計入利息與稅負。"),
            ("淨利率", "淨利占營收的比重，已扣除包含稅負在內的所有項目。"),
            ("稀釋每股盈餘", "假設所有選擇權與可轉債均已行使後的每股淨利。"),
            ("自由現金流量", "營運現金流量減資本支出，即可用於股利、庫藏股與償債的現金。"),
            ("ROE（股東權益報酬率）", "獲利 ÷ 股東權益。舉債會縮小分母，因而美化此數字。"),
            ("ROA（資產報酬率）", "獲利 ÷ 總資產。不受舉債美化，數值因此較低。"),
            ("ROIC（投入資本報酬率）", "稅後營業利益 ÷（負債 + 股東權益）。判斷本業報酬是否高於資金成本最乾淨的指標。"),
            ("本益比 P/E", "股價 ÷ 每股盈餘，即為每一元年度獲利所付出的價格。盈餘為負時無意義。"),
            ("股價營收比 P/S", "股價 ÷ 每股營收。適用於尚無獲利可供相除的公司。"),
            ("股價淨值比 P/B", "股價 ÷ 每股淨值（資產 − 負債）。對銀行具參考價值，對軟體業則近乎無意義。"),
            ("企業價值 EV", "市值 + 總負債 − 現金，即買下整間公司的代價。"),
            ("EV/EBITDA", "企業價值 ÷ 稅息折舊攤銷前獲利，可在融資與會計選擇分歧前完成跨公司比較。"),
            ("回撤 Drawdown", "股價距離其自身歷史新高的百分比。"),
            ("波動度 Volatility", "日報酬標準差之年化值。衡量價格通常擺盪的幅度，而非方向。"),
            ("年化報酬率 CAGR", "將期初收盤價變為期末收盤價所需的單一年度複合成長率。"),
            ("最大回撤", "資料期間內最深的高點至低點跌幅——長期持有者實際承受過的最大虧損。"),
            ("EBITDA", "稅息折舊攤銷前獲利：營業利益加上折舊攤銷，是融資決策前現金獲利的粗略替代指標。"),
            ("股票酬勞 SBC", "以股票而非現金支付的薪酬。雖不經過銀行帳戶，但會透過稀釋成為股東的真實成本。"),
            ("WACC（加權平均資金成本）", "債權人與股東合計要求的報酬率，依兩者各自出資的比例加權。"),
            ("Beta", "股價隨大盤波動的程度：1.5 代表大盤每動 1%，它往往動 1.5%。決定股權成本。"),
            ("DCF（現金流折現）", "未來每股盈餘或現金流以要求報酬率逐年折現後，在今天的價值。"),
            ("安全邊際", "（合理價值 − 股價）÷ 合理價值。為正代表股價低於模型價值，為負代表高於。"),
            ("反向 DCF", "從今日股價倒推 DCF，求出股價所隱含的成長率。"),
            ("Altman Z 分數", "由五項資產負債表與獲利比率加權組成、用以預測財務危機的分數。高於 2.99 安全，低於 1.81 危險。"),
            ("Piotroski F 分數", "針對獲利、槓桿與效率的九項逐年通過／未通過檢驗。7–9 分為強，0–3 分為弱。"),
            ("百分位排名", "倍數自身歷史中低於或等於今日讀數的比例。90 代表比十個期間中的九個都貴。"),
        ],
        "g_avg": "平均",
        # ── 年度／財務體質／內在價值 ──
        "md_tab_intrinsic": "🎯 內在價值",
        "ax_fiscal_year": "會計年度",
        "f_annual": "年度總覽",
        "f_annual_desc": (
            "逐一並列每個完整會計年度——即下方季度圖表所拆解的長期視角。"
            "滑鼠移到長條上可看到精確數字。公司從未申報的項目（例如不發放的股利）"
            "會直接省略，而不是畫成零。"
        ),
        "fa_rev": "營收、EBITDA 與淨利",
        "fa_rev_note": "營收、折舊前營業獲利（EBITDA）與最終淨利。長條之間的落差，就是成本、利息與稅負的去處。",
        "fa_cash_debt": "現金 vs. 負債",
        "fa_cash_debt_note": "各會計年度末的現金與短期投資，對照總借款。綠色高於紅色即為淨現金的資產負債表。",
        "fa_cash_flow": "現金流、股利與股票酬勞",
        "fa_cash_flow_note": (
            "營運現金流、扣除資本支出後的自由現金流、會計淨利、以現金發放的股利，"
            "以及股票酬勞——這是不經過現金的真實成本，因此會美化現金流。"
        ),
        "fa_payout": "股東回饋",
        "fa_payout_note": "自由現金流對照以股利與庫藏股回饋股東的金額。回饋超過本業產生的現金，就必須靠舉債或動用現金部位支應。",
        "fa_roic": "ROIC vs. WACC",
        "fa_roic_note": (
            "每年的稅後投入資本報酬率，對照該資本的加權平均成本。折線為兩者之差："
            "高於零代表每投入一元都在創造價值，低於零則是在毀損價值。"
        ),
        "l_revenue": "營收",
        "l_ebitda": "EBITDA",
        "l_net_income": "淨利",
        "l_cash": "現金",
        "l_debt": "負債",
        "l_ocf": "營運現金流",
        "l_fcf": "自由現金流",
        "l_dividends": "股利",
        "l_sbc": "股票酬勞",
        "l_buybacks": "庫藏股",
        "l_roic": "ROIC %",
        "l_wacc": "WACC %",
        "l_spread": "ROIC − WACC",
        "vr_title": "估值 vs. 自身歷史",
        "vr_desc": (
            "以今日股價計算的各項倍數，放在一條從資料期間內最低到最高近四季讀數的軌道上，"
            "刻度為中位數。綠色代表處於自身歷史最便宜的三分之一，紅色則為最昂貴的三分之一——"
            "這是與自己比較，而非與大盤比較。"
        ),
        "vr_rank": "高於歷史 {n:.0f}% 的時間",
        "vr_median": "中位數",
        "f_strength": "財務體質",
        "f_strength_desc": (
            "以近四季計算的資產負債表比率，各自依常見篩選門檻標示為強／中／弱。"
            "門檻僅為經驗法則：公用事業與軟體公司承擔負債的方式本就不同。"
        ),
        "fs_cash_to_debt": "現金負債比",
        "fs_cash_to_debt_note": "現金與短期投資 ÷ 總負債。大於 1 代表今天就能償還全部借款。",
        "fs_equity_to_asset": "權益資產比",
        "fs_equity_to_asset_note": "股東權益 ÷ 總資產——資產負債表中真正屬於股東的比例。",
        "fs_debt_to_equity": "負債權益比",
        "fs_debt_to_equity_note": "總負債 ÷ 股東權益。越高代表越多業務是由債權人出資。",
        "fs_debt_to_ebitda": "負債 / EBITDA",
        "fs_debt_to_ebitda_note": "以 EBITDA 償還全部負債所需的年數。超過 4 年債權人就會開始緊張。",
        "fs_interest_coverage": "利息保障倍數",
        "fs_interest_coverage_note": "營業利益 ÷ 利息費用。低於 3 倍時，一個壞年度就可能付不出利息。",
        "fs_current_ratio": "流動比率",
        "fs_current_ratio_note": "流動資產 ÷ 流動負債：未來十二個月的帳單付得出來嗎？",
        "fs_altman_z": "Altman Z 分數",
        "fs_altman_z_note": "破產風險分數。高於 2.99 為安全區，低於 1.81 為危險區。",
        "fs_piotroski": "Piotroski F 分數",
        "fs_piotroski_note": "針對獲利、槓桿與效率的九項通過／未通過檢驗，今年對比去年。",
        "fs_no_debt": "無負債",
        "tone_good": "強",
        "tone_fair": "中",
        "tone_weak": "弱",
        "pio_title": "Piotroski F 分數——九項檢驗",
        "pio_test": "檢驗項目（今年 vs. 去年）",
        "pio_result": "通過",
        "pio_roa_positive": "資產報酬率為正",
        "pio_ocf_positive": "營運現金流為正",
        "pio_roa_improving": "資產報酬率改善",
        "pio_accruals": "營運現金流高於淨利",
        "pio_leverage_falling": "長期負債 ÷ 資產下降",
        "pio_liquidity_improving": "流動比率改善",
        "pio_no_dilution": "股數未增加",
        "pio_gross_margin_improving": "毛利率改善",
        "pio_asset_turnover_improving": "資產周轉率改善",
        "iv_dcf": "DCF 合理價值",
        "iv_dcf_desc": (
            "以每股數字為基礎的兩階段現金流折現：前十年以公司自身歷史推得的成長率成長，"
            "再以永續成長率延續十年，每一年都折現回今天。它回答的是「如果過去十年的成長大致延續，"
            "這家公司值多少？」——而不是「它將會如何表現？」"
        ),
        "iv_fair_value": "合理價值",
        "iv_price": "股價",
        "iv_mos": "安全邊際",
        "iv_ratio": "股價 ÷ 合理價值 = {r:.2f}×",
        "iv_verdict_sig_under": "顯著低估",
        "iv_verdict_under": "略為低估",
        "iv_verdict_over": "略為高估",
        "iv_verdict_sig_over": "顯著高估",
        "iv_gauge_under": "低估",
        "iv_gauge_over": "高估",
        "iv_input": "輸入",
        "iv_value": "數值",
        "iv_basis": "基準",
        "iv_basis_eps": "稀釋 EPS（近四季）",
        "iv_basis_fcf": "每股自由現金流（近四季）",
        "iv_base": "每股基準值",
        "iv_discount": "折現率",
        "iv_growth_stage": "成長期",
        "iv_terminal_stage": "永續期",
        "iv_stage": "{years} 年，年成長 {rate}",
        "iv_growth_src": "{years} 年{metric}年複合成長率",
        "iv_growth_clamped": "原為 {raw}，已限制於上下限內",
        "iv_growth_none": "無正成長歷史，以零成長建模",
        "iv_growth_value": "成長期價值",
        "iv_terminal_value": "永續期價值",
        "iv_no_base_title": "虧損公司不適用 DCF",
        "iv_negative_base": (
            "近四季 EPS 與每股自由現金流皆為負值。將虧損往未來折現得到的不是偏低的合理價值，"
            "而是沒有意義的數字，因此不予顯示。在其中一項轉正之前，估值頁籤上的股價營收比"
            "才是可用的衡量標準。"
        ),
        "iv_reverse": "反向 DCF——股價隱含了什麼",
        "iv_reverse_desc": (
            "將同一個模型倒過來算：在什麼成長率之下，合理價值會剛好等於今日股價。"
            "再拿它與公司實際交出的成績比較。隱含成長率遠高於歷史，代表股價需要未來比過去好上許多。"
        ),
        "iv_implied": "股價隱含成長",
        "iv_hist": "實際",
        "iv_beyond": "> 每年 100%",
        "iv_sens": "敏感度分析",
        "iv_sens_desc": (
            "折現率（列）與成長期成長率（欄）在基準情境（粗體）附近變動時的合理價值。"
            "綠色高於今日股價 {price}，紅色則低於。若只有角落的格子能支撐股價，"
            "代表只有一組樂觀的假設才能支撐它。"
        ),
        "iv_sens_corner": "折現率 ↓ · 成長率 →",
        "iv_per_share": "每股數據",
        "iv_per_share_desc": (
            "五年、三年與一年的年複合成長率，接著是最近三個會計年度與近四季，"
            "所有數字皆為稀釋後每股、並已還原分割。股價為各會計年度末收盤價，因此其成長為價格報酬。"
        ),
        "ps_eps": "稀釋 EPS",
        "ps_revenue": "每股營收",
        "ps_operating_income": "每股營業利益",
        "ps_ebitda": "每股 EBITDA",
        "ps_fcf": "每股自由現金流",
        "ps_dividends": "每股股利",
        "ps_book_value": "每股淨值",
        "ps_price": "股價",
        "iv_wacc": "資金成本（WACC）",
        "iv_wacc_desc": (
            "投資人為提供資金所要求的報酬，依公司的資金結構加權。股權成本以 CAPM 計算，"
            "beta 以三年週報酬對 {proxy} 衡量；負債成本則取實際支付的利息，並扣除稅盾。"
        ),
        "w_rf": "無風險利率（10 年期美債，假設值）",
        "w_beta": "Beta",
        "w_erp": "股權風險溢酬（假設值）",
        "w_ke": "股權成本",
        "w_kd": "負債成本（稅前）",
        "w_tax": "稅率",
        "w_weights": "權重：股權 / 負債",
        "w_roic_above": "近四季 ROIC 為 **{roic}**，高於 **{wacc}** 的 WACC：每多投入一元，賺得比它的成本更多。",
        "w_roic_below": "近四季 ROIC 為 **{roic}**，低於 **{wacc}** 的 WACC：以目前的報酬率，需要資本的成長反而會毀損價值。",
        "iv_unavailable": "已申報的歷史資料尚不足以評估這家公司。",
        "iv_disclaimer": (
            "DCF 是模型，不是量測。本頁籤的每一個結果都隨假設而變動——折現率、成長率、"
            "無風險利率、股權風險溢酬——全部列於結果旁，方便你以自己的假設重算。非投資建議。"
        ),
    }
}

# ── Company metadata ──────────────────────────────────────────────────────────
COMPANY_META: dict[str, dict] = {
    "onds":     {"name": "Ondas Inc.",                "flag": "🚁", "sector": "Defense / Drone"},
    "ondas":    {"name": "Ondas Inc.",                "flag": "🚁", "sector": "Defense / Drone"},
    "msft":     {"name": "Microsoft Corp.",           "flag": "💻", "sector": "Technology"},
    "pltr":     {"name": "Palantir Technologies",     "flag": "🔮", "sector": "Data / AI"},
    "pl":       {"name": "Planet Labs PBC",           "flag": "🛰️",  "sector": "Space / Earth Imaging"},
    "tsla":     {"name": "Tesla Inc.",                "flag": "⚡", "sector": "EV / Robotics"},
    "grab":     {"name": "Grab Holdings",             "flag": "🚗", "sector": "Southeast Asia Tech"},
    "nvda":     {"name": "NVIDIA Corporation",        "flag": "🎮", "sector": "Semiconductors / AI"},
    "aapl":     {"name": "Apple Inc.",                "flag": "🍎", "sector": "Consumer Tech"},
    "amzn":     {"name": "Amazon.com Inc.",           "flag": "📦", "sector": "E-Commerce / Cloud"},
    "meta":     {"name": "Meta Platforms Inc.",       "flag": "📱", "sector": "Social Media / AI"},
    "googl":    {"name": "Alphabet Inc.",             "flag": "🔍", "sector": "Search / Cloud"},
    "rklb":     {"name": "Rocket Lab USA",            "flag": "🚀", "sector": "Space"},
    "avav":     {"name": "AeroVironment Inc.",        "flag": "✈️",  "sector": "Defense Drones"},
    "rcat":     {"name": "Red Cat Holdings",          "flag": "🐱", "sector": "Tactical UAS"},
    "ktos":     {"name": "Kratos Defense",            "flag": "🛡️",  "sector": "Defense"},
    "nee":      {"name": "NextEra Energy Inc.",       "flag": "🌱", "sector": "Clean Energy"},
    "sofi":     {"name": "SoFi Technologies",         "flag": "💳", "sector": "Fintech"},
    "vst":      {"name": "Vistra Corp.",              "flag": "⚡", "sector": "Utilities / Nuclear"},
    "vava":     {"name": "Vava (AeroVironment)",      "flag": "✈️",  "sector": "Defense"},
    "amd":      {"name": "Advanced Micro Devices",    "flag": "🔴", "sector": "Semiconductors"},
    "avgo":     {"name": "Broadcom Inc.",             "flag": "📡", "sector": "Semiconductors"},
    "brk.b":    {"name": "Berkshire Hathaway",        "flag": "🏦", "sector": "Conglomerate / Insurance"},
    "goog":     {"name": "Alphabet Inc.",             "flag": "🔍", "sector": "Search / Cloud"},
    "orcl":     {"name": "Oracle Corp.",              "flag": "🗄️",  "sector": "Enterprise Software / Cloud"},
    "tsm":      {"name": "Taiwan Semiconductor",      "flag": "🇹🇼", "sector": "Semiconductors / Foundry"},
    # Names carried by the price store but with no report directory of their own
    # — the Price Data section covers every CSV, so these keep it from falling
    # back to a bare ticker + "Equity" for a third of the table.
    "intc":     {"name": "Intel Corp.",               "flag": "🔷", "sector": "Semiconductors"},
    "mrvl":     {"name": "Marvell Technology",        "flag": "🌊", "sector": "Semiconductors"},
    "mu":       {"name": "Micron Technology",         "flag": "🧠", "sector": "Memory / Storage"},
    "nbis":     {"name": "Nebius Group",              "flag": "☁️",  "sector": "AI Cloud"},
    "crwv":     {"name": "CoreWeave",                 "flag": "☁️",  "sector": "AI Cloud"},
    "ant":      {"name": "Anthropic PBC",             "flag": "🤖", "sector": "AI Models"},
    "nu":       {"name": "Nu Holdings",               "flag": "💜", "sector": "LatAm Fintech"},
    "sndk":     {"name": "SanDisk Corp.",             "flag": "💾", "sector": "Memory / Storage"},
    "uber":     {"name": "Uber Technologies",         "flag": "🚕", "sector": "Mobility / Delivery"},
    "wdc":      {"name": "Western Digital",           "flag": "💽", "sector": "Storage"},
    "qqq":      {"name": "Invesco QQQ Trust",         "flag": "📈", "sector": "ETF · Nasdaq-100"},
    "vti":      {"name": "Vanguard Total Stock Mkt",  "flag": "📈", "sector": "ETF · US Total Market"},
    "soxx":     {"name": "iShares Semiconductor ETF", "flag": "🔌", "sector": "ETF · Semiconductors"},
    "soxq":     {"name": "Invesco PHLX Semi ETF",     "flag": "🔌", "sector": "ETF · Semiconductors"},
    "robo":     {"name": "ROBO Global Robotics ETF",  "flag": "🤖", "sector": "ETF · Robotics / AI"},
    # skhy / spcx / wqtm are deliberately absent: get_meta falls back to the bare
    # ticker, which is honest, and a guessed company name on a data page is worse
    # than none. Add them when the real issuer name is confirmed.
    "0050":     {"name": "Yuanta Taiwan Top 50 ETF",  "flag": "🇹🇼", "sector": "ETF · Taiwan"},
    "2330.tw":  {"name": "TSMC (Taiwan listing)",     "flag": "🇹🇼", "sector": "Semiconductors / Foundry"},
}

def get_meta(ticker: str) -> dict:
    key = ticker.lower()
    return COMPANY_META.get(key, {
        "name": ticker.upper(),
        "flag": "📊",
        "sector": "Equity"
    })


# ── K線 hero chart ─────────────────────────────────────────────────────────────
# Chart payloads are *derived* from the committed price store (data/prices/*.csv,
# see docs/PRICE_STORE_DESIGN.md) at build time and written into docs/ — they are
# never committed. Deriving here keeps one source of truth for every chart and
# lets each page ask for the window it needs.

# Bars per payload. 360 trading days of visible range (the widest range button)
# plus 200 bars of lookback so a client-side MA200 is fully defined at the left
# edge instead of starting 200 bars in.
KLINE_VISIBLE_BARS = 360
KLINE_LOOKBACK_BARS = 200

# …plus an allowance for as-of truncation. A dated report page clips the payload
# to its own date, so a report at the far end of the retention window would
# otherwise lose MA200 over the oldest part of its 360-bar view: measured against
# the real store, a 120-day-old report had MA200 defined for only 279 of 360
# visible bars. The allowance restores the full overlay for every *published*
# report at a cost of ~7 KB per (uncommitted) payload.
# Weekdays per calendar day. An *upper* bound on trading days, since holidays
# only ever remove sessions — deliberately not 252/365, which is the average and
# so runs short on a low-holiday window.
_TRADING_DAYS_PER_CALENDAR_DAY = 5 / 7
# A few bars of slack for calendar edges (a window can start and end mid-week).
KLINE_AS_OF_SLACK_BARS = 5
# Ceiling on that allowance, which also bounds the payload when retention is
# disabled (REPORT_RETENTION_DAYS=0 publishes arbitrarily old reports). Reports
# older than this still render; only MA200's left edge thins out.
KLINE_MAX_AS_OF_BARS = 504  # ≈ 2 years of trading days


def kline_as_of_allowance() -> int:
    """Extra bars carried so as-of truncation can't eat into the MA lookback."""
    if RETENTION_DAYS <= 0:
        return KLINE_MAX_AS_OF_BARS
    return min(KLINE_MAX_AS_OF_BARS,
               math.ceil(RETENTION_DAYS * _TRADING_DAYS_PER_CALENDAR_DAY)
               + KLINE_AS_OF_SLACK_BARS)


def kline_payload_bars() -> int:
    """Total bars to derive per ticker."""
    return KLINE_VISIBLE_BARS + kline_as_of_allowance() + KLINE_LOOKBACK_BARS


# ── Price-store read cache ───────────────────────────────────────────────────
# One build re-reads the same ticker CSV from many places: the hero chart, every
# dated technical report page (~1,600 of them), the current-price lookup, the
# published-keys probe and the Price Data pages — each ~2,500 rows, twice over
# for the EN and ZH trees. Parsing is pure and the file does not change during a
# build, so cache on the file's identity (path + mtime + size) rather than the
# key alone: a rewritten store still re-reads, which keeps tests that
# monkeypatch PRICES_DIR honest.
_STORE_CACHE: "dict[tuple, list[dict]]" = {}


def store_bars(key: str) -> "list[dict]":
    """`prices.load_store` for this build, memoised. Never mutate the result."""
    path = prices.store_path(key, PRICES_DIR)
    try:
        st = path.stat()
        ident = (str(path), st.st_mtime_ns, st.st_size)
    except OSError:  # missing store — load_store returns [] for it anyway
        ident = (str(path), None, None)
    if ident not in _STORE_CACHE:
        _STORE_CACHE[ident] = prices.load_store(key, PRICES_DIR)
    return _STORE_CACHE[ident]


def kline_bars(ticker: str) -> "list[dict]":
    """Bars for a ticker's chart payload, oldest→newest ([] when unavailable).

    Reads the store live off the module global so tests can monkeypatch it.
    """
    bars = store_bars(ticker)
    if not bars:
        return []
    return prices.window(bars, days=KLINE_VISIBLE_BARS + kline_as_of_allowance(),
                         lookback=KLINE_LOOKBACK_BARS)


def kline_payload(ticker: str) -> "str | None":
    """The JSON text the widget fetches, or None when the store has no data.

    Short keys and rounded numbers keep the file small (~40 KB); the shape is
    what docs/javascripts/kline-chart.js already consumes.
    """
    bars = kline_bars(ticker)
    if not bars:
        return None
    symbol = prices.to_yf_symbol(ticker)
    return json.dumps({
        "ticker": ticker.upper(),
        "symbol": symbol,
        "currency": prices.currency_for(symbol),
        # The newest bar's date, not today's: the payload describes the data it
        # contains, so a stale store reads as stale rather than as fresh.
        "updated": bars[-1]["date"],
        "bars": [{"t": b["date"],
                  "o": float(prices.fmt_price(b["open"])),
                  "h": float(prices.fmt_price(b["high"])),
                  "l": float(prices.fmt_price(b["low"])),
                  "c": float(prices.fmt_price(b["close"])),
                  "v": b["volume"]} for b in bars],
    }, separators=(",", ":"))


def write_kline_payload(ticker: str, dst_dir: Path) -> bool:
    """Write <dst_dir>/kline.json for a ticker. False when there's no data."""
    payload = kline_payload(ticker)
    if payload is None:
        return False
    ensure(dst_dir)
    dst = dst_dir / "kline.json"
    if not dst.exists() or dst.read_text(encoding="utf-8") != payload:
        dst.write_text(payload, encoding="utf-8")
    return True


def kline_block(ticker: str, *, src: str = "kline.json",
                as_of: str = "", ma: str = "", ranges: str = "") -> str:
    """Raw-HTML div for the TradingView-style candlestick chart.

    Empty string when the store has no data, so pages without OHLCV never render
    a broken widget. `md_in_html` (see mkdocs.yml) lets this pass through
    unescaped.

    src    — fetch path *relative to the page's directory URL*. Report bodies are
             served one level deeper than the ticker index, hence "../kline.json".
             MkDocs rewrites relative paths in Markdown but not in raw HTML, so
             this has to be right at build time.
    as_of  — truncate the chart to this date. Required on dated report pages: the
             store is always current, so without it a report would show today's
             prices under text written about an older snapshot.
    ma     — moving averages to overlay, e.g. "30+,60+,200" ("+" = on by default).
    ranges — range buttons to offer in trading days, e.g. "30,180,360". The
             Price Data pages carry the whole store, so they offer far longer
             windows than a report's 30/180/360.
    """
    if not kline_bars(ticker):
        return ""
    attrs = ['class="kline-widget"', f'data-ticker="{ticker.upper()}"',
             f'data-src="{src}"']
    if as_of:
        attrs.append(f'data-as-of="{as_of}"')
    if ma:
        attrs.append(f'data-ma="{ma}"')
    if ranges:
        attrs.append(f'data-ranges="{ranges}"')
    return f'<div {" ".join(attrs)}></div>'


# Overlays for technical reports: MA30/60 on, MA200 available but off by default,
# matching the moving averages the retired Plotly chart drew.
REPORT_MA = "30+,60+,200"


def report_chart_block(ticker: str, report: Path) -> str:
    """Chart markup for a dated technical report page ('' for anything else).

    Only technical reports get one — they are the pages that used to carry their
    own baked-in chart, and the analysis text discusses it directly. The chart is
    pinned to the report's date so it shows the prices the text was written
    about; `../kline.json` because report bodies are served one directory below
    the ticker index that hosts the payload.
    """
    if not report.name.startswith(TECHNICAL_PREFIX):
        return ""
    d = _file_date(report)
    return kline_block(ticker, src="../kline.json",
                       as_of=d.isoformat() if d else "", ma=REPORT_MA)


# ── Ticker hero: identity, and the numbers checked before anything is read ───
# A report index used to open with a gradient h1, a one-line blockquote, and
# then 400px of candlestick chart. Everything a reader checks before deciding
# whether to open a 40-page report — what it costs, what it has done this year,
# where in its own 52-week band it is sitting — was a section away, on the
# Market Data page. The hero lifts those onto the page the ticker's nav entry
# actually points at.
#
# Every figure comes from price_analytics.summary() over the committed store —
# the same call the Market Data pages make — so the two can never disagree, and
# none of it is computed in JS (docs/PRICE_STORE_DESIGN.md §12). It is static
# HTML, so it also renders with JS off, when the chart below it does not.

def _esc(text) -> str:
    """Escape interpolated text. Company names and sectors are repo data rather
    than model output, but they land in raw HTML that Markdown will not clean up
    on the way past."""
    return html.escape(str(text), quote=True)


def _tone(v: "float | None") -> str:
    """The up/down modifier for a signed figure ('' when there is no figure)."""
    return "" if v is None else (" is-up" if v >= 0 else " is-down")


def _signed_pct(v: "float | None", digits: int = 2) -> str:
    """A signed percentage with no colour of its own — the tile carries that as
    a class, so this is _pct_cell's counterpart outside a Markdown table."""
    return "—" if v is None else f"{v:+,.{digits}f}%"


def _tkstat(label: str, value: str, *, sub: str = "", tone: str = "") -> str:
    """One KPI tile. `value` is already-formatted markup; the rest is escaped."""
    out = ['<div class="tkstat">',
           f'<span class="tkstat__k">{_esc(label)}</span>',
           f'<span class="tkstat__v{tone}">{value}</span>']
    if sub:
        out.append(f'<span class="tkstat__s">{_esc(sub)}</span>')
    out.append("</div>")
    return "".join(out)


def _range_tile(stats: dict, lang: str) -> str:
    """The 52-week band as a rail with the last close marked on it.

    A high and a low are two numbers; where today sits between them is the
    reading, and it is the one thing a row of numbers cannot show. The marker
    offset is arithmetic over the store, so it is computed here and handed to
    CSS as a percentage rather than derived in the browser.
    """
    lo, hi, pos = (stats.get("low_52w"), stats.get("high_52w"),
                   stats.get("range_position"))
    if lo is None or hi is None or pos is None:
        return ""
    pos = min(100.0, max(0.0, pos))
    return (
        '<div class="tkstat tkstat--wide">'
        f'<span class="tkstat__k">{_esc(t(lang, "p_52w_range"))}</span>'
        '<div class="tkrange" role="presentation">'
        f'<span class="tkrange__dot" style="left:{pos:.1f}%"></span></div>'
        '<div class="tkrange__ends">'
        f'<span>{_num(lo)}</span>'
        f'<span class="tkrange__pos">{_pct_plain(pos, 0)} '
        f'{_esc(t(lang, "p_of_range"))}</span>'
        f'<span>{_num(hi)}</span></div></div>'
    )


# ── Fundamental vs technical verdict ─────────────────────────────────────────
# Each report stands alone, so neither mentions the other: NVDA 2026-12-20 was
# 強烈買入 on fundamentals and bearish 39/100 on technicals with no word about it
# (docs/REPORT_REVIEW.md §0, N6). Both verdicts are in front matter, so the site
# says so when the latest of each point opposite ways.
_BUY_SIDE = frozenset({"買入", "強烈買入"})
_SELL_SIDE = frozenset({"減碼", "賣出"})


def verdict_conflict(fund: "dict | None", tech: "dict | None") -> "dict | None":
    """``{rating, signal, score}`` when a fundamental rating and a technical
    signal point opposite ways (a buy-side rating and ``bearish``, or a
    sell-side rating and ``bullish``), else None. Hold and neutral never
    conflict."""
    rating = (fund or {}).get("rating")
    signal = (tech or {}).get("signal")
    if (rating in _BUY_SIDE and signal == "bearish") or (rating in _SELL_SIDE and signal == "bullish"):
        return {"rating": rating, "signal": signal, "score": (tech or {}).get("score", "?")}
    return None


def latest_verdict_conflict(fundamental_md: "list[Path]", technical_md: "list[Path]") -> "dict | None":
    """:func:`verdict_conflict` on the newest report of each type (newest
    first, as :func:`split_by_type` returns them)."""
    if not fundamental_md or not technical_md:
        return None

    def fields(f: Path) -> dict:
        yaml_body, _ = split_frontmatter(f.read_text(encoding="utf-8", errors="ignore"))
        return frontmatter_fields(yaml_body)

    return verdict_conflict(fields(fundamental_md[0]), fields(technical_md[0]))


def verdict_conflict_chip(conflict: "dict | None", lang: str, cls: str) -> str:
    """The warning chip, or "" when there is no conflict. ``cls`` is the
    chip family (``tkchip`` in the hero, ``rmeta__chip`` in the meta bar)."""
    if not conflict:
        return ""
    title = t(lang, "verdict_conflict_title").format(
        rating=conflict["rating"], signal=t(lang, f"signal_{conflict['signal']}"), score=conflict["score"])
    return (f'<span class="{cls} {cls}--warn" title="{_esc(title)}">'
            f'{_esc(t(lang, "verdict_conflict"))}</span>')


def ticker_hero_block(ticker: str, meta: dict, counts: "list[str]",
                      lang: str, conflict: "dict | None" = None) -> str:
    """The identity chips and KPI tiles that open a ticker's report index.

    Degrades in one step: a ticker with no OHLCV in the store still gets its
    chips, just no tiles — the same rule the chart below already follows.
    ``conflict`` (:func:`latest_verdict_conflict`) adds a warning chip.
    """
    bars = store_bars(ticker)
    stats = price_analytics.summary(bars) if bars else None

    chips = [f'<span class="tkchip tkchip--sym">{_esc(ticker.upper())}</span>',
             f'<span class="tkchip">{_esc(meta["sector"])}</span>']
    if counts:
        chips.append('<span class="tkchip tkchip--dim">'
                     f'{_esc(" · ".join(counts))}</span>')
    chips.append(f'<span class="tkchip tkchip--dim">'
                 f'{_esc(t(lang, "last_updated"))} {TODAY}</span>')
    if conflict:
        chips.append(verdict_conflict_chip(conflict, lang, "tkchip"))

    tiles: "list[str]" = []
    if stats:
        ret = stats["returns"]
        currency = prices.currency_for(prices.to_yf_symbol(ticker))
        # Currency in the label rather than beside the date: the tile is a
        # sixth of the content width, and "USD · 2026-09-17" wraps in it.
        tiles.append(_tkstat(f'{t(lang, "p_last_close")} ({currency})',
                             _num(stats["last_close"]), sub=stats["last_date"]))
        # Labelled with the same bare period codes the Market Data returns table
        # uses, which need no translating and read the same in both trees.
        for label, value in (("1D", ret.get("1d")), ("1M", ret.get("1m")),
                             ("YTD", stats.get("ytd")), ("1Y", ret.get("1y"))):
            tiles.append(_tkstat(label, _signed_pct(value), tone=_tone(value)))
        # The Market Data stat table has room for "Annualised volatility (1Y)";
        # a tile in a six-across grid does not, and a clipped label is worse
        # than a short one.
        tiles.append(_tkstat(t(lang, "p_vol_short"),
                             _pct_plain(stats.get("volatility_1y"), 1)))
        tiles.append(_range_tile(stats, lang))

    return "\n".join([
        '<div class="tkhero">',
        '  <div class="tkhero__id">',
        f'    <span class="tkhero__mark">{_esc(meta["flag"])}</span>',
        f'    <div class="tkhero__chips">{"".join(chips)}</div>',
        '  </div>',
        *([f'  <div class="tkstats">{"".join(t_ for t_ in tiles if t_)}</div>']
          if tiles else []),
        "</div>",
    ])


# ── Price-target scenario table (rendered directly under the hero chart) ──────
# Fundamental reports carry a Bear/Base/Bull scenario table, but the layouts are
# AI-generated and share almost nothing: column count/order/labels all vary, the
# target may sit behind several other $ columns (EPS, revenue, cash…), rows are
# labelled with an emoji, plain text, or both, and a probability column may be
# absent entirely. So we parse structurally — scan every pipe-table, key off a
# "目標價" column header, and read each field from its named column.
_SCENARIO_META = {
    "bear": ("🔴", "悲觀", "Bear"),
    "base": ("🟡", "基準", "Base"),
    "bull": ("🟢", "樂觀", "Bull"),
}
_SCENARIO_ORDER = ("bear", "base", "bull")
_EMOJI_TO_KEY = {"🔴": "bear", "🟡": "base", "🟢": "bull"}
_TEXT_TO_KEY = {"悲觀": "bear", "基準": "base", "樂觀": "bull",
                "bear": "bear", "base": "base", "bull": "bull"}
# Default weights used only when a table gives targets but no probability column.
_DEFAULT_PROBS = {"bear": 0.20, "base": 0.60, "bull": 0.20}

_MONEY_RE = re.compile(r"\$\s*(\d[\d,]*(?:\.\d+)?)")
_PCT_RE = re.compile(r"(\d{1,3}(?:\.\d+)?)\s*%")


def _current_price(ticker: str) -> "tuple[float, str] | None":
    """Latest close and its date from the price store, or None."""
    bars = store_bars(ticker)
    if not bars:
        return None
    last = bars[-1]
    try:
        return float(last["close"]), last["date"]
    except (KeyError, TypeError, ValueError):
        return None


def _table_cells(row: str) -> "list[str]":
    """Split a Markdown table row into cleaned cells (drops markdown emphasis)."""
    return [c.replace("*", "").replace("`", "").strip()
            for c in row.strip().strip("|").split("|")]


def _iter_pipe_tables(text: str):
    """Yield each Markdown pipe-table as a list of its raw lines."""
    block: list[str] = []
    for line in text.splitlines():
        if line.lstrip().startswith("|"):
            block.append(line)
        elif block:
            if len(block) >= 2:
                yield block
            block = []
    if len(block) >= 2:
        yield block


def _is_separator(cells: "list[str]") -> bool:
    return all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c)


def _target_col(header: "list[str]") -> "int | None":
    """Index of the target-price column (prefer '隱含…目標價' over any '目標價')."""
    cands = [i for i, h in enumerate(header) if "目標價" in h]
    if not cands:
        return None
    for i in cands:
        if "隱含" in header[i]:
            return i
    return cands[0]


def _prob_col(header: "list[str]") -> "int | None":
    """Index of the probability column ('發生機率' / '機率權重' / '權重'…),
    excluding return/contribution columns that also mention 機率/權重."""
    for i, h in enumerate(header):
        if ("機率" in h or "權重" in h) and not any(
            x in h for x in ("報酬", "回報", "貢獻", "期望", "目標")
        ):
            return i
    return None


def _classify_scenario(cell0: str) -> "str | None":
    """Map a table's first cell to bear/base/bull, or None if it isn't one."""
    s = cell0.strip()
    for emoji, key in _EMOJI_TO_KEY.items():
        if s.startswith(emoji):
            return key
    core = re.sub(r"\s+", "", s).lower()
    for kw, key in _TEXT_TO_KEY.items():
        if core in (kw, kw + "情境", kw + "case"):
            return key
    return None


def parse_scenario_targets(md_path: "Path") -> "list[dict]":
    """Extract Bear/Base/Bull rows (12M target + probability) from a fundamental
    report's scenario table.

    Scans every pipe-table and accepts the first one that has a '目標價' column
    and all three scenarios; upgrades to a later table if it additionally carries
    a probability column. When no probability column exists the default
    Bear/Base/Bull weights are applied. Returns [] (caller omits the block) if no
    table yields all three scenarios."""
    try:
        text = md_path.read_text(encoding="utf-8")
    except OSError:
        return []

    best: "list[dict]" = []
    best_has_prob = False
    for block in _iter_pipe_tables(text):
        header = _table_cells(block[0])
        tgt_idx = _target_col(header)
        if tgt_idx is None:
            continue
        prob_idx = _prob_col(header)
        rows: dict[str, dict] = {}
        for raw in block[1:]:
            cells = _table_cells(raw)
            if not cells or _is_separator(cells) or tgt_idx >= len(cells):
                continue
            key = _classify_scenario(cells[0])
            if key is None or key in rows:
                continue
            money_m = _MONEY_RE.search(cells[tgt_idx])
            if not money_m:
                continue
            try:
                target = float(money_m.group(1).replace(",", ""))
            except ValueError:
                continue
            if target <= 0:
                continue
            prob = None
            if prob_idx is not None and prob_idx < len(cells):
                pm = _PCT_RE.search(cells[prob_idx])
                if pm:
                    prob = float(pm.group(1)) / 100.0
            emoji, zh, en = _SCENARIO_META[key]
            rows[key] = {"key": key, "zh": zh, "en": en, "emoji": emoji,
                         "target": target, "prob": prob}

        if len(rows) == 3:
            has_prob = all(rows[k]["prob"] is not None for k in rows)
            if not best or (has_prob and not best_has_prob):
                best = [rows[k] for k in _SCENARIO_ORDER]
                best_has_prob = has_prob

    if best and not best_has_prob:
        for s in best:
            s["prob"] = _DEFAULT_PROBS[s["key"]]
            s["prob_default"] = True
    return best


def _fmt_money(v: float) -> str:
    return f"${v:,.2f}"


def _fmt_pct(v: float) -> str:
    return f"{v * 100:+.1f}%"


def scenario_rail(scenarios: "list[dict]", current: float,
                  weighted: float, lang: str) -> str:
    """The bear/base/bull spread drawn on one axis, with today's price on it.

    The table underneath already carries every number; what it cannot show is
    the shape — whether the current price sits below the bear case or halfway to
    the bull one, and how far apart the three cases actually are. Two reports
    with identical +23.8% weighted upside can look completely different here.

    All positions are percentages computed in Python. The scale is padded 8%
    either side so a marker at an extreme still has a visible tick rather than
    being clipped flush against the end of the track.
    """
    points = [s["target"] for s in scenarios] + [current, weighted]
    lo, hi = min(points), max(points)
    if hi <= lo:
        return ""
    pad = (hi - lo) * 0.08
    lo, hi = lo - pad, hi + pad

    def at(v: float) -> float:
        return (v - lo) / (hi - lo) * 100

    lbl = "zh" if lang == "zh" else "en"
    band_l, band_r = at(min(s["target"] for s in scenarios)), at(
        max(s["target"] for s in scenarios))
    ticks = "".join(
        f'<span class="tkrail__tick is-{s["key"]}" style="left:{at(s["target"]):.1f}%"></span>'
        for s in scenarios)
    keys = "".join(
        f'<span class="tkrail__key is-{s["key"]}">{s["emoji"]} '
        f'{_esc(s[lbl])} <b>{_fmt_money(s["target"])}</b></span>'
        for s in scenarios)
    return "\n".join([
        '<div class="tkrail">',
        '  <div class="tkrail__track">',
        f'    <span class="tkrail__band" style="left:{band_l:.1f}%;'
        f'width:{max(band_r - band_l, 0):.1f}%"></span>',
        f'    {ticks}',
        f'    <span class="tkrail__now" style="left:{at(current):.1f}%"></span>',
        f'    <span class="tkrail__wt" style="left:{at(weighted):.1f}%"></span>',
        '  </div>',
        '  <div class="tkrail__legend">',
        f'    {keys}',
        f'    <span class="tkrail__key is-now">{_esc(t(lang, "pt_current"))} '
        f'<b>{_fmt_money(current)}</b></span>',
        f'    <span class="tkrail__key is-wt">'
        f'{_esc(t(lang, "pt_weighted_target"))} '
        f'<b>{_fmt_money(weighted)}</b> '
        f'<i class="{"is-up" if weighted >= current else "is-down"}">'
        f'{_fmt_pct(weighted / current - 1)}</i></span>',
        '  </div>',
        '</div>',
    ])


def target_price_block(ticker: str, fund_md: "Path | None", lang: str) -> str:
    """Markdown for the price-target & implied-return table shown right under the
    hero chart. Scenario targets come from the latest fundamental report; the
    current price comes from the price store and implied returns are recomputed
    against it. Returns '' when either source is unavailable so the page degrades
    gracefully to just the chart."""
    if fund_md is None:
        return ""
    scenarios = parse_scenario_targets(fund_md)
    if not scenarios:
        return ""
    price_info = _current_price(ticker)
    if price_info is None:
        return ""
    current, price_date = price_info
    if current <= 0:
        return ""

    weighted_target = sum(s["prob"] * s["target"] for s in scenarios)
    total_prob = sum(s["prob"] for s in scenarios)
    weighted_ret = weighted_target / current - 1

    lbl = "zh" if lang == "zh" else "en"
    lines = [
        f"### {t(lang, 'price_target')}",
        "",
        scenario_rail(scenarios, current, weighted_target, lang),
        "",
        (f"| {t(lang, 'pt_scenario')} | {t(lang, 'pt_prob')} | {t(lang, 'pt_target')} "
         f"| {t(lang, 'pt_current')} | {t(lang, 'pt_return')} | {t(lang, 'pt_weighted')} |"),
        "|---|---|---|---|---|---|",
    ]
    for s in scenarios:
        implied = s["target"] / current - 1
        contrib = s["prob"] * s["target"]
        lines.append(
            f"| {s['emoji']} {s[lbl]} | {s['prob'] * 100:.0f}% "
            f"| {_fmt_money(s['target'])} | {_fmt_money(current)} "
            f"| {_fmt_pct(implied)} | {_fmt_money(contrib)} |"
        )
    lines.append(
        f"| **{t(lang, 'pt_weighted_target')}** | {total_prob * 100:.0f}% "
        f"| **{_fmt_money(weighted_target)}** | {_fmt_money(current)} "
        f"| **{_fmt_pct(weighted_ret)}** | — |"
    )
    report_date = (d.isoformat() if (d := _file_date(fund_md)) else fund_md.stem)
    note = t(lang, "pt_note").format(report=report_date, price_date=price_date)
    if any(s.get("prob_default") for s in scenarios):
        note += " " + t(lang, "pt_note_default")
    lines += ["", f"> {note}", ""]
    return "\n".join(lines)


# ── Financials snapshot on the report page ───────────────────────────────────
# The Market Data page carries twenty-odd charts; putting them all here would
# bury the reports this page exists to index. What earns its place is the
# trailing-twelve-month line and the three charts that answer "is this company
# growing, is it profitable, and what is the market paying" — the rest stays one
# click away.
#
# Both the table and the charts read the payload build_market_data() already
# writes at ../../data/<ticker>/fundamentals.json, so nothing is duplicated and
# the two sections can never disagree. That relative path resolves correctly in
# both language trees, because the payload is written into each of them.
FUND_SNAPSHOT_SRC = "../../data/{ticker}/fundamentals.json"


def fundamentals_snapshot_block(ticker: str, lang: str) -> str:
    """Compact TTM table + three headline charts, or "" when there is no store.

    Returns markdown rather than appending to a list so the caller can treat it
    the same way it treats target_price_block().
    """
    rows = fundamental_rows(ticker)
    if not rows:
        return ""
    stats = fundamental_analytics.summary(rows, store_bars(ticker))
    if not stats:
        return ""

    margins = stats.get("margins_ttm") or {}
    returns = stats.get("returns_ttm") or {}
    mult = stats.get("multiples_ttm") or {}
    src = FUND_SNAPSHOT_SRC.format(ticker=ticker)

    def chart(**kw):
        return pchart_block(src=src, **kw)

    # Seven figures in a seven-column table is a table only in the technical
    # sense: one row, no comparison down any column, and at phone width it
    # became a horizontal scroll. The same seven read as tiles, which is what
    # the hero above already established as this page's shape for "numbers at a
    # glance", and they wrap instead of scrolling.
    yoy = stats.get("revenue_yoy")
    out = [
        f"### {t(lang, 'f_snapshot')}",
        "",
        '<div class="tkstats tkstats--fin">' + "".join([
            _tkstat(f"{t(lang, 'f_revenue')} ({t(lang, 'f_ttm')})",
                    _money(stats.get("revenue_ttm"))),
            _tkstat(t(lang, "f_yoy"), _signed_pct(yoy), tone=_tone(yoy)),
            _tkstat(t(lang, "f_row_gross_margin"),
                    _pct_plain(margins.get("gross"))),
            _tkstat(t(lang, "f_row_net_margin"),
                    _pct_plain(margins.get("net"))),
            _tkstat("ROE", _pct_plain(returns.get("roe"))),
            _tkstat(t(lang, "f_pe"), _mult(mult.get("pe"))),
            _tkstat(t(lang, "f_fcf"), _money(stats.get("fcf_ttm"))),
        ]) + "</div>",
        "",
        t(lang, "f_snapshot_note").format(period=stats["last_period"],
                                          form=stats["last_form"]),
        "",
        chart(series="revenue,revenue_yoy", kind="bars+line",
              title=t(lang, "f_revenue"), color="green,blue",
              labels=f"{t(lang, 'f_revenue')},{t(lang, 'f_yoy')}",
              fmt="money", unit="", fmt2="percent",
              note=t(lang, "f_revenue_note"), ylabel=t(lang, "ax_usd"),
              ylabel2=t(lang, "ax_growth"), xlabel=t(lang, "ax_quarter")),
        "",
        chart(series="margin_gross,margin_operating,margin_net", kind="multiline",
              title=t(lang, "f_margins"), color="blue,amber,green",
              labels=f"{t(lang, 'f_gross_margin')},"
                     f"{t(lang, 'f_operating_margin')},{t(lang, 'f_net_margin')}",
              note=t(lang, "f_margins_note"), ylabel=t(lang, "ax_pct"),
              xlabel=t(lang, "ax_quarter")),
        "",
        chart(series="pe", kind="area", title=t(lang, "f_pe"),
              color="blue", unit="×", note=t(lang, "f_pe_note"),
              ylabel=t(lang, "ax_multiple"), xlabel=t(lang, "ax_quarter")),
        "",
        f"[:material-finance: {t(lang, 'f_see_all')}]"
        f"(../../{MD_DIR}/{ticker}/index.md){{.report-link}}",
        "",
    ]
    return "\n".join(out)


# ── Mermaid pre-rendering ─────────────────────────────────────────────────────
_MMDC = shutil.which("mmdc")  # None if not installed
_MERMAID_CACHE_FILE = ROOT / ".mermaid_cache.json"
_mermaid_cache: dict[str, str] = {}


def _load_mermaid_cache():
    global _mermaid_cache
    if _MERMAID_CACHE_FILE.exists():
        try:
            _mermaid_cache = json.loads(_MERMAID_CACHE_FILE.read_text())
        except Exception:
            _mermaid_cache = {}


def _save_mermaid_cache():
    _MERMAID_CACHE_FILE.write_text(json.dumps(_mermaid_cache, indent=2))


def _render_mermaid_block(diagram: str) -> str | None:
    """Render a Mermaid diagram string to an SVG string via mmdc.
    Returns the SVG string, or None on failure."""
    key = hashlib.md5(diagram.encode()).hexdigest()
    if key in _mermaid_cache:
        return _mermaid_cache[key]

    with tempfile.TemporaryDirectory() as tmpdir:
        src = Path(tmpdir) / "diagram.mmd"
        dst = Path(tmpdir) / "diagram.svg"
        src.write_text(diagram, encoding="utf-8")
        result = subprocess.run(
            [_MMDC, "-i", str(src), "-o", str(dst),
             "--backgroundColor", "transparent",
             "--theme", "dark"],
            capture_output=True, timeout=30,
        )
        if result.returncode != 0 or not dst.exists():
            return None
        svg = dst.read_text(encoding="utf-8")
        # Strip XML declaration and DOCTYPE if present
        svg = re.sub(r"<\?xml[^>]*\?>\s*", "", svg)
        svg = re.sub(r"<!DOCTYPE[^>]*>\s*", "", svg)
        _mermaid_cache[key] = svg
        return svg


# Mermaid syntax repair + fence matcher are shared with the report
# generator so both apply exactly one implementation. See
# analysis.utils.mermaid for the full rationale.
from analysis.utils.mermaid import (  # noqa: E402
    _MERMAID_FENCE_RE,
    sanitize_mermaid,
    sanitize_mermaid_blocks,
)


def prerender_mermaid(content: str) -> str:
    """Replace ```mermaid blocks with inline SVG if mmdc is available.
    Falls back to leaving the block unchanged if rendering fails."""
    if not _MMDC:
        return content

    def _replace(m: re.Match) -> str:
        diagram = m.group(1).strip()
        svg = _render_mermaid_block(diagram)
        if svg:
            return f'<div class="mermaid-svg">\n{svg}\n</div>'
        return m.group(0)  # fallback: keep original

    return _MERMAID_FENCE_RE.sub(_replace, content)


# ── Helpers ───────────────────────────────────────────────────────────────────
def t(lang: str, key: str) -> str:
    """Get translated text for the given language and key."""
    return LANG_TEXT.get(lang, LANG_TEXT["en"]).get(key, key)


def get_docs_root(lang: str) -> Path:
    """Get the docs root directory for the given language."""
    return DOCS_ZH if lang == "zh" else DOCS


def ensure(path: Path):
    path.mkdir(parents=True, exist_ok=True)


def clean_generated(path: Path):
    """Remove generated sub-dirs, leave hand-crafted files."""
    for sub in ["reports", "data", "prices", "fundamentals", "market_news",
                "notebooks", "sec", "investor_day"]:
        target = path / sub
        if target.exists():
            shutil.rmtree(target)


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9_-]", "-", text.lower()).strip("-")


# ── Report header: front matter → rendered table ─────────────────────────────
# Reports are written with their own YAML front matter (title/date/ticker/…).
# MkDocs strips exactly ONE leading block, so prepending a second one left the
# report's own block visible as a run-on paragraph at the top of the page.
# Instead we merge the two into a single block and re-emit the report's fields
# as a Markdown table — the header GitHub renders for front matter natively.
_FRONTMATTER_RE = re.compile(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*\r?\n", re.DOTALL)


def split_frontmatter(content: str) -> "tuple[str, str]":
    """Split a leading YAML front-matter block off `content` → (yaml, body)."""
    m = _FRONTMATTER_RE.match(content)
    if not m:
        return "", content
    return m.group(1), content[m.end():]


def frontmatter_table(yaml_body: str) -> str:
    """Render the top-level `key: value` front-matter fields as a table."""
    rows = []
    for line in yaml_body.splitlines():
        # Skip blanks, comments and nested keys — only scalar fields are shown.
        if not line.strip() or line[:1] in (" ", "\t", "#"):
            continue
        key, sep, value = line.partition(":")
        value = value.strip().strip('"').strip("'").replace("|", r"\|")
        if not sep or not value:
            continue
        rows.append(f"| **{key.strip()}** | {value} |")
    if not rows:
        return ""
    return "\n".join(["| | |", "|---|---|", *rows]) + "\n\n"


def frontmatter_fields(yaml_body: str) -> dict:
    """The top-level scalar `key: value` pairs of a front-matter block, with the
    same skip rules as frontmatter_table (nested keys and comments are not
    fields)."""
    out: dict = {}
    for line in yaml_body.splitlines():
        if not line.strip() or line[:1] in (" ", "\t", "#"):
            continue
        key, sep, value = line.partition(":")
        value = value.strip().strip('"').strip("'")
        if sep and value:
            out[key.strip()] = value
    return out


# ── Report meta bar ──────────────────────────────────────────────────────────
# Every dated report page used to open with its raw front matter rendered as a
# two-column table (title / date / ticker / analysis_type / provider / …): eight
# rows of key names nobody reads before the report's own h1. The meta bar says
# the same things as chips, links back to the ticker, and steps to the older /
# newer report of the same type — the navigation the leaf pages never had.

def report_type_key(f: Path) -> str:
    """The analysis-type slug a dated report filename carries, e.g.
    'fundamental_analysis' for fundamental_analysis_2026-10-03_gemini.md."""
    m = _DATE_RE.search(f.stem)
    key = (f.stem[:m.start()] if m else f.stem).strip("_-")
    return key or "report"


def report_type_label(f: Path, lang: str) -> str:
    """Human label for a report's type, localised where the site already has
    the string and title-cased from the slug otherwise."""
    key = report_type_key(f)
    if key in ("fundamental_analysis", "technical_analysis"):
        # The section headings carry a leading emoji; the chip does not.
        return t(lang, key).split(" ", 1)[-1]
    if key == "market_news":
        return t(lang, "market_news")
    return key.replace("_", " ").replace("-", " ").title()


def scheduled(ticker: str, kind: str) -> bool:
    """Whether ``ticker`` is on the daily ``kind`` ('technical' / 'fundamental')
    schedule. An unreadable schedule counts as scheduled: no notice is better
    than a false "no longer updated"."""
    try:
        tickers = json.loads(SCHEDULE_FILE.read_text())["tickers"][kind]
    except (OSError, ValueError, KeyError):
        return True
    return ticker.upper() in {t.upper() for t in tickers}


def stale_notice(ticker: str, f: Path, lang: str) -> str:
    """A line under the chip bar when ``f`` — the newest report of a daily
    type — is more than ``STALE_REPORT_DAYS`` old; empty otherwise."""
    kind = _SCHEDULE_KIND.get(report_type_key(f))
    d = _file_date(f)
    if not kind or d is None or (TODAY_DATE - d).days <= STALE_REPORT_DAYS:
        return ""
    key = "meta_stale_old" if scheduled(ticker, kind) else "meta_stale_dropped"
    text = t(lang, key).format(ticker=ticker.upper(), type=report_type_label(f, lang),
                               date=d.isoformat(), days=(TODAY_DATE - d).days)
    return f'  <p class="rmeta__stale" role="note">{_esc(text)}</p>'


# ── Report verdict strip ─────────────────────────────────────────────────────
# A fundamental report states its rating in §1 and again in §11; a technical one
# buries its signal under the chart. Both are already in front matter, written
# by the pipeline, so the page opens with them. Every figure here is quoted from
# front matter as text: nothing is recomputed, and a field that is absent or
# "N/A" simply has no tile.
_RATING_KEYS = {"強烈買入": "strong_buy", "買入": "buy", "持有": "hold",
                "減碼": "reduce", "賣出": "sell"}
_SIGNALS = ("bullish", "bearish", "neutral")
_LEVEL = re.compile(r"\b([RS]\d)\s+([0-9][0-9,]*(?:\.[0-9]+)?)")


def _field(fields: dict, key: str) -> str:
    """A front-matter value, or "" when it is missing or a stated blank."""
    value = str(fields.get(key, "")).strip()
    return "" if value.upper() in ("", "N/A", "NA", "NONE", "NULL") else value


def report_verdict_block(fields: dict, lang: str) -> str:
    """The verdict tiles for a dated report, or "" when front matter carries
    neither a rating nor a signal (market news, older reports, funds)."""
    rating, signal = _field(fields, "rating"), _field(fields, "signal")
    tiles: "list[str]" = []

    def tile(label: str, value: str, *, sub: str = "", tone: str = "", lead: bool = False) -> None:
        tiles.append(
            f'<div class="rverdict__tile{" is-lead" if lead else ""}">'
            f'<span class="rverdict__k">{_esc(label)}</span>'
            f'<span class="rverdict__v{tone}">{_esc(value)}</span>'
            + (f'<span class="rverdict__s">{_esc(sub)}</span>' if sub else "")
            + '</div>')

    if rating in _RATING_KEYS:
        tone = " is-up" if rating in _BUY_SIDE else " is-down" if rating in _SELL_SIDE else ""
        tile(t(lang, "verdict_rating"), t(lang, f"rating_{_RATING_KEYS[rating]}"), tone=tone, lead=True)
    elif signal in _SIGNALS:
        tone = {"bullish": " is-up", "bearish": " is-down"}.get(signal, "")
        tile(t(lang, "verdict_signal"), t(lang, f"signal_{signal}"), tone=tone, lead=True)
    else:
        return ""

    if _field(fields, "price"):
        tile(t(lang, "verdict_price"), _field(fields, "price"), sub=_field(fields, "price_date"))
    if rating in _RATING_KEYS:
        if _field(fields, "fair_value"):
            tile(t(lang, "verdict_fair"), _field(fields, "fair_value"))
        mos = _field(fields, "mos_recomputed_pct")
        if mos:
            tone = " is-down" if mos.startswith(("-", "−")) else " is-up"
            tile(t(lang, "verdict_mos"), f"{mos}%", tone=tone)
        if _field(fields, "score"):
            tile(t(lang, "verdict_score"), _field(fields, "score"), sub=t(lang, "verdict_of").format(n=10))
    else:
        if _field(fields, "score"):
            tile(t(lang, "verdict_score"), _field(fields, "score"), sub=t(lang, "verdict_of").format(n=100))
        levels = dict(_LEVEL.findall(_field(fields, "levels")))
        if levels.get("S1"):
            tile(t(lang, "verdict_support"), levels["S1"])
        if levels.get("R1"):
            tile(t(lang, "verdict_resistance"), levels["R1"])

    return (f'<div class="rverdict" role="group" aria-label="{_esc(t(lang, "verdict_label"))}">'
            + "".join(tiles) + '</div>')


def report_meta_block(ticker: str, meta: dict, f: Path, fields: dict, lang: str,
                      *, prev: "Path | None" = None, nxt: "Path | None" = None,
                      conflict: "dict | None" = None) -> str:
    """The chip bar + older/newer stepper that opens a dated report page.

    Raw HTML, so every href is written against the page's *directory URL*
    (`reports/<ticker>/<stem>/`): `../` is the ticker index and `../<stem>/` a
    sibling report. MkDocs rewrites Markdown links but never raw-HTML ones.
    `prev` is the older report of the same type, `nxt` the newer. `conflict`
    adds the fundamental-vs-technical warning chip; the caller passes it only
    for the newest report of each of those two types.
    """
    tk = ticker.upper()
    d = _file_date(f)
    provider = fields.get("provider") or report_label(f).split("·")[-1].strip()
    model = fields.get("model", "")
    engine = f"{provider} · {model}" if model and provider and model.lower() != provider.lower() else (model or provider)

    def step(target: "Path | None", rel: str, label: str, newer: bool) -> str:
        if target is None:
            return f'<span class="rmeta__step is-off" aria-hidden="true">{"" if newer else "← "}{_esc(label)}{" →" if newer else ""}</span>'
        when = _esc(report_label(target).split("·")[0].strip())
        inner = (f'<b>{when}</b> {_esc(label)} →' if newer
                 else f'← {_esc(label)} <b>{when}</b>')
        return f'<a class="rmeta__step" href="../{_esc(target.stem)}/" rel="{rel}">{inner}</a>'

    back_key = "meta_back_news" if report_type_key(f) == "market_news" else "meta_back"
    chips = [f'<span class="rmeta__chip rmeta__chip--type">{_esc(report_type_label(f, lang))}</span>']
    if d:
        chips.append(f'<span class="rmeta__chip"><i>{_esc(t(lang, "meta_date"))}</i>{d.isoformat()}</span>')
    if engine:
        chips.append(f'<span class="rmeta__chip"><i>{_esc(t(lang, "meta_model"))}</i>{_esc(engine)}</span>')
    if fields.get("language"):
        chips.append(f'<span class="rmeta__chip"><i>{_esc(t(lang, "meta_lang"))}</i>{_esc(fields["language"])}</span>')
    if fields.get("generated_by"):
        chips.append(f'<span class="rmeta__chip rmeta__chip--dim" title="{_esc(t(lang, "meta_generated"))}">{_esc(fields["generated_by"])}</span>')
    if conflict:
        chips.append(verdict_conflict_chip(conflict, lang, "rmeta__chip"))

    return "\n".join([
        f'<nav class="rmeta" aria-label="{_esc(t(lang, "meta_nav_label"))}">',
        '  <div class="rmeta__row">',
        f'    <a class="rmeta__back" href="../"><span class="rmeta__mark">{_esc(meta["flag"])}</span>'
        f'<span class="rmeta__sym">{_esc(tk)}</span>'
        f'<span class="rmeta__backlabel">{_esc(t(lang, back_key).format(ticker=tk))}</span></a>',
        '    <div class="rmeta__nav">',
        f'      {step(prev, "prev", t(lang, "meta_prev"), newer=False)}',
        f'      {step(nxt, "next", t(lang, "meta_next"), newer=True)}',
        '    </div>',
        '  </div>',
        f'  <div class="rmeta__chips">{"".join(chips)}</div>',
        *([verdict] if (verdict := report_verdict_block(fields, lang)) else []),
        *([stale_notice(ticker, f, lang)] if nxt is None else []),
        '</nav>',
    ])


# ── Hub index pages (AI Gen Reports, Market News) ────────────────────────────
# Both section indexes were one Markdown table — 38 rows of ticker / company /
# sector / counts — under a warning admonition. These helpers turn them into a
# stats strip, a filter box and a card grid. Everything is static HTML with the
# figures computed here; the filter is progressive enhancement in hub.js.

def hub_stats_block(items: "list[tuple[str, str, str]]") -> str:
    """A row of (label, value, sub-line) tiles."""
    tiles = []
    for label, value, sub in items:
        tiles.append(
            '<div class="hub-stat">'
            f'<span class="hub-stat__v">{_esc(value)}</span>'
            f'<span class="hub-stat__k">{_esc(label)}</span>'
            + (f'<span class="hub-stat__s">{_esc(sub)}</span>' if sub else "")
            + '</div>'
        )
    return f'<div class="hub-stats">{"".join(tiles)}</div>'


def hub_notice_block(lang: str) -> str:
    """The disclaimer as one quiet line instead of a full warning admonition."""
    return (f'<p class="hub-notice"><b>{_esc(t(lang, "disclaimer"))}</b> '
            f'{_esc(t(lang, "disclaimer_text"))}</p>')


def hub_filter_block(lang: str, count: int) -> str:
    """The toolbar above a card grid: a filter box and a live count. hub.js
    wires the input; without JS it is an inert search field."""
    return "".join([
        '<div class="hub-toolbar" data-hub-toolbar>',
        '<label class="hub-filter">',
        '<svg class="hub-filter__icon" viewBox="0 0 24 24" aria-hidden="true">'
        '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>',
        f'<input type="search" class="hub-filter__input" data-hub-filter '
        f'placeholder="{_esc(t(lang, "hub_filter"))}" '
        f'aria-label="{_esc(t(lang, "hub_filter_label"))}" autocomplete="off" spellcheck="false">',
        '</label>',
        f'<span class="hub-toolbar__meta"><b data-hub-count>{count}</b> / {count} · '
        f'{_esc(t(lang, "hub_sorted"))}</span>',
        '</div>',
    ])


SPARK_BARS = 60
SPARK_W, SPARK_H = 120, 32


def sparkline_svg(ticker: str, lang: str) -> str:
    """The last ``SPARK_BARS`` closes from the price store as a static SVG
    line, or "" for an unpriced ticker. Every coordinate is computed here; the
    browser only paints it. The line is toned by whether the window's last
    close is above or below its first."""
    closes = [b["close"] for b in store_bars(ticker)[-SPARK_BARS:] if b.get("close") is not None]
    if len(closes) < 2:
        return ""
    lo, hi = min(closes), max(closes)
    span = (hi - lo) or 1.0
    pad = 2.0
    step = (SPARK_W - 2 * pad) / (len(closes) - 1)
    pts = [(pad + i * step, pad + (SPARK_H - 2 * pad) * (1 - (c - lo) / span))
           for i, c in enumerate(closes)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    area = f"{pts[0][0]:.1f},{SPARK_H} {line} {pts[-1][0]:.1f},{SPARK_H}"
    tone = _tone(closes[-1] - closes[0])
    title = t(lang, "hub_spark").format(n=len(closes))
    return (f'<svg class="hub-spark{tone}" viewBox="0 0 {SPARK_W} {SPARK_H}" '
            f'preserveAspectRatio="none" role="img" aria-label="{_esc(title)}">'
            f'<title>{_esc(title)}</title>'
            f'<polygon class="hub-spark__area" points="{area}"/>'
            f'<polyline class="hub-spark__line" points="{line}"/>'
            '</svg>')


def hub_card(*, href: str, flag: str, ticker: str, name: str, sector: str,
             badges: "list[tuple[str, str | None]]", latest: "str | None",
             change: "float | None", lang: str, spark: str = "") -> str:
    """One ticker card. `badges` are (label, href-or-None); a badge with a href
    opens the newest report of that type and sits above the card's own link."""
    tk = ticker.upper()
    # The ticker always; the name only when it is not just the ticker again.
    search = " ".join([tk] + [s for s in (name, sector) if s and s != tk]).lower()
    parts = [
        f'<div class="hub-card" data-hub-item data-search="{_esc(search)}">',
        f'<a class="hub-card__link" href="{_esc(href)}" aria-label="{_esc(t(lang, "hub_open"))} {_esc(tk)}"></a>',
        '<div class="hub-card__head">',
        f'<span class="hub-card__mark">{_esc(flag)}</span>',
        f'<div class="hub-card__id"><span class="hub-card__sym">{_esc(tk)}</span>',
    ]
    if name and name != tk:
        parts.append(f'<span class="hub-card__name">{_esc(name)}</span>')
    parts.append('</div>')
    if change is not None:
        parts.append(f'<span class="hub-card__chg{_tone(change)}">{_signed_pct(change)}</span>')
    parts.append('</div>')
    parts.append(f'<div class="hub-card__sector">{_esc(sector)}</div>')
    if spark:
        parts.append(spark)
    parts.append('<div class="hub-card__foot"><span class="hub-card__badges">')
    for label, bhref in badges:
        if bhref:
            parts.append(f'<a class="hub-badge" href="{_esc(bhref)}">{_esc(label)}</a>')
        else:
            parts.append(f'<span class="hub-badge">{_esc(label)}</span>')
    parts.append('</span>')
    if latest:
        parts.append(f'<span class="hub-card__latest"><i>{_esc(t(lang, "hub_latest"))}</i> {_esc(latest)}</span>')
    parts.append('</div></div>')
    return "".join(parts)


def hub_grid_block(cards: "list[str]", lang: str) -> str:
    return "\n".join([
        '<div class="hub-grid" data-hub-grid>',
        *cards,
        '</div>',
        f'<p class="hub-empty" data-hub-empty hidden>{_esc(t(lang, "hub_no_match"))}</p>',
    ])


def _ticker_change(ticker: str) -> "float | None":
    """The 1-day return from the price store, or None for an unpriced ticker."""
    bars = store_bars(ticker)
    if not bars:
        return None
    stats = price_analytics.summary(bars)
    return stats["returns"].get("1d") if stats else None


def news_available(ticker: str) -> bool:
    """Whether build_market_news() will publish a page for this ticker — the
    same source, retention and sample rules it applies, so a cross-link from a
    report page can never dangle."""
    d = SRC_MARKET_NEWS / ticker.lower()
    if not d.is_dir():
        return False
    allowed = {p.name.lower() for p in _sample_dirs(
        sorted(p for p in SRC_MARKET_NEWS.iterdir() if p.is_dir()))}
    if ticker.lower() not in allowed:
        return False
    return any(f.is_file() and f.name.startswith("market_news_") and f.suffix == ".md"
               and within_retention(f) for f in d.iterdir())


# ── Home page payload ────────────────────────────────────────────────────────
# The landing page (overrides/home.html) is a template with no access to the
# stores, so its market tape, headline counts, hero card and "latest reports"
# used to be typed in by hand — and had drifted months behind the pipeline.
# This payload is derived at build time from the same data every other page
# reads and written next to the site root as hub.json; home.html hydrates from
# it. Figures here are formatted in Python, like everywhere else on the site.

HUB_LATEST_COUNT = 6


# The landing page's market-pulse chart switches between these return windows
# (label, tape key). Its counts and extremes are computed here, never in JS.
HUB_BREADTH_WINDOWS = (("1d", "chg"), ("1m", "chg_1m"), ("ytd", "ytd"), ("1y", "chg_1y"))


def _breadth(tape: "list[dict]", key: str) -> dict:
    """Advancers / decliners / unchanged and the extremes for one return window.

    Tickers with no value for the window are left out of every count."""
    vals = [(t["sym"], t[key]) for t in tape if t.get(key) is not None]
    if not vals:
        return {"up": 0, "down": 0, "flat": 0, "best": None, "worst": None,
                "span": None, "scale": "linear"}
    best = max(vals, key=lambda v: v[1])
    worst = min(vals, key=lambda v: v[1])
    span = max(abs(best[1]), abs(worst[1]))
    mags = sorted(abs(v) for _, v in vals)
    q80 = mags[int(0.8 * (len(mags) - 1))]
    return {
        "up": sum(1 for _, v in vals if v > 0),
        "down": sum(1 for _, v in vals if v < 0),
        "flat": sum(1 for _, v in vals if v == 0),
        "best": {"sym": best[0], "v": best[1]},
        "worst": {"sym": worst[0], "v": worst[1]},
        # Symmetric axis half-width: the largest move, so 0% sits in the middle.
        "span": span,
        # One runaway move (a +400% YTD) would squeeze every other ticker onto
        # the midline of a linear axis. When the largest move is more than 3×
        # the 80th-percentile move, the chart switches to a symmetric-log axis.
        "scale": "symlog" if q80 and span > 3 * q80 else "linear",
    }


def _type_counts(files: "list[Path]") -> "list[dict]":
    """Published-report count for every analysis type the pipeline defines.

    Driven by ANALYSIS_TYPES, so the landing page's wheel always lists the
    real twelve types; a type with no report in the retention window is shown
    as "in pipeline" rather than left out."""
    from analysis.config import ANALYSIS_TYPES
    seen: "dict[str, int]" = {}
    for f in files:
        k = report_type_key(f)
        seen[k] = seen.get(k, 0) + 1
    return [{"slug": slug, "key": spec["filename_prefix"],
             "count": seen.get(spec["filename_prefix"], 0)}
            for slug, spec in ANALYSIS_TYPES.items()]


def hub_payload() -> dict:
    tape: "list[dict]" = []
    published: "list[Path]" = []
    reports: "list[dict]" = []
    type_keys: set = set()
    total = 0
    for ticker_dir in _sample_dirs(merged_ticker_dirs()):
        tk = ticker_dir.name.lower()
        files = _sample([f for f in ticker_files(tk)
                         if f.suffix == ".md" and within_retention(f)])
        if not files:
            continue
        # HTML reports (report-generator) count towards their type too.
        published += [f for f in ticker_files(tk)
                      if f.suffix in (".md", ".html") and within_retention(f)]
        meta = get_meta(tk)
        bars = store_bars(tk)
        stats = price_analytics.summary(bars) if bars else None
        chg = stats["returns"].get("1d") if stats else None
        if stats:
            ret = stats["returns"]
            tape.append({"sym": tk.upper(), "px": _num(stats["last_close"]),
                         "chg": chg, "chg_1m": ret.get("1m"), "ytd": stats.get("ytd"),
                         "chg_1y": ret.get("1y"), "sector": meta["sector"],
                         "href": f"reports/{tk}/"})
        for f in files:
            total += 1
            type_keys.add(report_type_key(f))
            d = _file_date(f)
            reports.append({
                "ticker": tk.upper(), "name": meta["name"], "flag": meta["flag"],
                "sector": meta["sector"], "type": report_type_key(f),
                "date": d.isoformat() if d else "", "chg": chg,
                "href": f"reports/{tk}/{f.stem}/", "_path": f, "_stats": stats,
            })

    reports.sort(key=lambda r: (r["date"], r["ticker"], r["_path"].name), reverse=True)
    latest_day = reports[0]["date"] if reports else ""
    per_day = sum(1 for r in reports if r["date"] == latest_day)

    latest: "list[dict]" = []
    for r in reports[:HUB_LATEST_COUNT]:
        yaml_body, _ = split_frontmatter(r["_path"].read_text(encoding="utf-8", errors="ignore"))
        fields = frontmatter_fields(yaml_body)
        latest.append({k: v for k, v in r.items() if not k.startswith("_")}
                      | {"type_label": report_type_label(r["_path"], "en"),
                         "title": fields.get("title", ""),
                         "model": fields.get("model", ""),
                         "provider": fields.get("provider", "")})

    hero = None
    for r, enriched in zip(reports[:HUB_LATEST_COUNT], latest):
        s = r["_stats"]
        if not s:
            continue
        ret = s["returns"]
        hero = enriched | {
            "currency": prices.currency_for(prices.to_yf_symbol(r["ticker"].lower())),
            "price": _num(s["last_close"]), "price_date": s["last_date"],
            "chg_1d": ret.get("1d"), "chg_1m": ret.get("1m"),
            "ytd": s.get("ytd"), "chg_1y": ret.get("1y"),
            "vol_1y": s.get("volatility_1y"),
            "low_52w": s.get("low_52w"), "high_52w": s.get("high_52w"),
            "range_position": s.get("range_position"),
        }
        break

    news_tickers = sum(1 for d in _sample_dirs(sorted(
        p for p in SRC_MARKET_NEWS.iterdir() if p.is_dir()))
        if news_available(d.name)) if SRC_MARKET_NEWS.exists() else 0

    return {
        "built": TODAY,
        "retention_days": RETENTION_DAYS,
        "stats": {"tickers": len({r["ticker"] for r in reports}),
                  "reports": total, "per_day": per_day, "latest_day": latest_day,
                  "types": len(type_keys), "news_tickers": news_tickers},
        "tape": tape,
        "breadth": {w: _breadth(tape, key) for w, key in HUB_BREADTH_WINDOWS},
        "types": _type_counts(published),
        "latest": latest,
        "hero": hero,
    }


def write_hub_payload() -> None:
    payload = hub_payload()
    write(DOCS / "hub.json", json.dumps(payload, ensure_ascii=False, separators=(",", ":")))


# ── Static chart embed ───────────────────────────────────────────────────────
# `use_directory_urls` (MkDocs default) serves each report at <page>/index.html,
# so a bare relative `<img src="chart.png">` resolves one directory too deep.
# MkDocs rewrites relative paths for Markdown images but not for raw HTML, so
# convert the embed to Markdown and let md_in_html parse it inside <details>.
_STATIC_IMG_RE = re.compile(
    r'<img\s+src="(?P<src>[^"/:]+\.(?:png|jpe?g|gif|svg|webp))"'
    r'(?:\s+alt="(?P<alt>[^"]*)")?[^>]*>'
)


def fix_static_chart_embed(content: str) -> str:
    """Rewrite raw-HTML images with page-relative sources as Markdown images."""
    if "<img" not in content:
        return content
    # md_in_html needs the opt-in attribute to parse the Markdown we inject.
    content = content.replace("<details>\n<summary>", '<details markdown="1">\n<summary>')
    return _STATIC_IMG_RE.sub(
        lambda m: f'\n![{m.group("alt") or "Chart"}]({m.group("src")})\n', content
    )


# ── Display math ─────────────────────────────────────────────────────────────
# Reports write their worked equations as `$$ … $$` (often on a line of their
# own) and as inline `$ … $` (RKLB's nine-step DCF derivation, one per list
# item). Arithmatex's `$$` block syntax only matches a math-only paragraph, and
# its `$` inline syntax would swallow every "$58.60 … $70" in the prose, so each
# span is rewritten to `\( … \)` (arithmatex `round`, rendered by
# javascripts/math.js) before Markdown sees it: `\$`, `_` and `*` inside stay
# math, not Markdown escapes and emphasis. Inline spans are recognised by
# derivation.INLINE_MATH, the same rule the stage-1 check uses. A `$$` span on
# a line of its own gets `\displaystyle`, which math.js also reads as "give it
# its own row": minify-html collapses the newline that would otherwise say so.
# A span split over lines (`\begin{aligned}`) is joined; its `\\` row breaks
# carry the layout. Bare `%`, `$` and (outside `\begin`) `&` are escaped.
from analysis.validate.derivation import CODE, INLINE_MATH  # noqa: E402

_DISPLAY_MATH_RE = re.compile(
    CODE + r"|(?P<lead>^[ \t]*(?:[-*+>]\s+|\d+\.\s+)*)?\$\$(?P<display>.+?)\$\$(?P<tail>[ \t]*$)?|"
    + INLINE_MATH,
    re.S | re.M,
)
# An unescaped special: preceded by an even number of backslashes, so the
# "\\" row break in "a \\% b" does not count as escaping the %.
_UNESCAPED = r"(?<!\\)((?:\\\\)*)"


def _tex(body: str) -> str:
    """One TeX string from a span: lines joined, bare `%` / `$` / `&` escaped."""
    body = " ".join(line.strip() for line in body.strip().splitlines())
    # A bare % starts a TeX comment that swallows the closing brace of
    # "\text{(佔營收 36%)}", and a bare $ is an error in math mode; the model
    # always means a percent sign and a dollar sign.
    body = re.sub(_UNESCAPED + r"([%$])", r"\1\\\2", body)
    # "$1,228.2": TeX spaces a bare comma as punctuation ("1, 228.2"); {,} not.
    body = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "{,}", body)
    # "\text{D&A}": a bare & is a column break. Inside \text it is always
    # meant literally; elsewhere it is kept only in an environment (aligned).
    body = re.sub(r"\\text\{[^{}]*\}",
                  lambda m: re.sub(_UNESCAPED + "&", r"\1\\&", m.group(0)), body)
    return body if "\\begin{" in body else re.sub(_UNESCAPED + "&", r"\1\\&", body)


def display_math(content: str) -> str:
    r"""Rewrite each `$$ … $$` and inline `$ … $` outside code as `\( … \)`,
    adding `\displaystyle` to a `$$` span that has its line to itself."""
    if "$" not in content:
        return content

    def one(m: "re.Match") -> str:
        if m.group("code"):
            return m.group("code")
        if m.group("inline") is not None:
            return f"\\({_tex(m.group('inline'))}\\)"
        lead, tail = m.group("lead"), m.group("tail")
        style = "\\displaystyle " if lead is not None and tail is not None else ""
        return f"{lead or ''}\\({style}{_tex(m.group('display'))}\\){tail or ''}"

    return _DISPLAY_MATH_RE.sub(one, content)


# ── Lists after a paragraph line ─────────────────────────────────────────────
# Reports start lists straight under a label line ("**逐步演算**：" then
# "1. **營收** = …"), with no blank line between. Python-Markdown then reads the
# whole list as the label's paragraph, so the nine DCF steps ran together on
# one line (3,700 lists in 1,300 reports). A blank line is inserted before a
# top-level list item that follows a paragraph line. Front matter, fenced code,
# tables, quotes, headings and lines already inside a list are left alone.
_LIST_ITEM_RE = re.compile(r"(?:\d+\.|[-*+])[ \t]+\S")
_NOT_PARAGRAPH_RE = re.compile(r"\s|(?:\d+\.|[-*+])[ \t]|[|>#<]|$")


def separate_lists(content: str) -> str:
    """Insert the blank line Markdown needs before a list that follows a
    paragraph line."""
    lines = content.split("\n")
    out: "list[str]" = []
    fence = None
    front = bool(lines) and lines[0] == "---"
    for i, line in enumerate(lines):
        if front:
            out.append(line)
            front = not (i > 0 and line == "---")
            continue
        m = re.match(r"\s*(`{3,}|~{3,})", line)
        if m:
            # Only a run of the same character, at least as long, closes it:
            # a ``` line inside a ```` fence is content.
            run = m.group(1)
            if fence is None:
                fence = run
            elif run[0] == fence[0] and len(run) >= len(fence) and not line.strip()[len(run):].strip():
                fence = None
        elif (fence is None and out and _LIST_ITEM_RE.match(line)
              and not _NOT_PARAGRAPH_RE.match(out[-1])):
            out.append("")
        out.append(line)
    return "\n".join(out)


# ── Legacy chart embeds ──────────────────────────────────────────────────────
# Until 2026-08 every technical report baked its own chart into the committed
# markdown: a collapsible static PNG plus a full Plotly HTML document (~46 KB of
# inline JSON each, 61.7 MB across 1,313 reports, and a ~3 MB plotly.js fetch per
# page view). Both are replaced by the shared widget, which reads the price store.
#
# Stripping at copy time rather than rewriting the sources means every existing
# report gets the new chart immediately and the change is reversible by reverting
# one function — the one-off source cleanup is then only about disk space.
_LEGACY_PNG_DETAILS_RE = re.compile(
    r"<details[^>]*>\s*<summary>.*?</summary>.*?technical_chart_.*?</details>\s*",
    re.S,
)
# plotly's to_html() emits a whole document, so the embed is exactly one
# <html>…</html> block.
_LEGACY_PLOTLY_RE = re.compile(r"<html>\s*<head>.*?</html>\s*", re.S)


def strip_legacy_chart_embed(content: str) -> str:
    """Remove a baked-in static-PNG block and/or inline Plotly document."""
    if "technical_chart_" in content:
        content = _LEGACY_PNG_DETAILS_RE.sub("", content)
    if "candlestick-chart" in content or "plot.ly" in content:
        content = _LEGACY_PLOTLY_RE.sub("", content)
    return content


def copy_file(src: Path, dst: Path, extra_meta: str = "", chart_block: str = "",
              meta_block: str = ""):
    """Copy src → dst. For Markdown, merge `extra_meta` into the file's own
    front matter (re-emitted as a header table, or as `meta_block` — the report
    meta bar — when one is given), strip legacy baked-in charts, optionally
    inject `chart_block` above the report body, repair chart embeds and
    pre-render Mermaid; uses a content-equality incremental check so changed
    `extra_meta` is always applied. Binary files use a cheap mtime check."""
    ensure(dst.parent)
    if src.suffix == ".md":
        content = src.read_text(encoding="utf-8")
        # Repair LLM Mermaid syntax on every build (CI has no mmdc, so blocks
        # render client-side and must parse cleanly).
        content = sanitize_mermaid_blocks(content)
        if _MMDC:
            # Pre-render Mermaid blocks to SVG inline
            content = prerender_mermaid(content)
        content = strip_legacy_chart_embed(content)
        content = fix_static_chart_embed(content)
        content = display_math(content)
        content = separate_lists(content)
        if extra_meta:
            yaml_body, body = split_frontmatter(content)
            merged = f"{extra_meta}\n{yaml_body}" if yaml_body else extra_meta
            header = f"{meta_block}\n\n" if meta_block else frontmatter_table(yaml_body)
            content = (
                f"---\n{merged}\n---\n\n"
                + header
                + (f"{chart_block}\n\n" if chart_block else "")
                + body.lstrip("\n")
            )
        elif chart_block:
            yaml_body, body = split_frontmatter(content)
            head = f"---\n{yaml_body}\n---\n\n" if yaml_body else ""
            content = f"{head}{chart_block}\n\n{body.lstrip(chr(10))}"
        if _INCREMENTAL and dst.exists() and dst.read_text(encoding="utf-8") == content:
            return
        dst.write_text(content, encoding="utf-8")
        print(f"  copy  {src.relative_to(ROOT)}  →  {dst.relative_to(ROOT)}")
    else:
        # Incremental: skip if dst exists and source hasn't changed since last copy
        if _INCREMENTAL and dst.exists() and dst.stat().st_mtime >= src.stat().st_mtime:
            return
        shutil.copy2(src, dst)
        print(f"  copy  {src.relative_to(ROOT)}  →  {dst.relative_to(ROOT)}")


def write(path: Path, content: str):
    ensure(path.parent)
    # Incremental: skip if the generated content is identical to what's on disk
    if _INCREMENTAL and path.exists() and path.read_text(encoding="utf-8") == content:
        return
    path.write_text(content, encoding="utf-8")
    print(f"  write {path.relative_to(ROOT)}")


def write_bytes(path: Path, data: bytes):
    """The same, for binary content: skip the write when the bytes are unchanged."""
    ensure(path.parent)
    if _INCREMENTAL and path.exists() and path.read_bytes() == data:
        return
    path.write_bytes(data)
    print(f"  write {path.relative_to(ROOT)}")


# ── 1. ai_gen_report/stock → docs/reports/ ───────────────────────────────────
def build_reports(lang: str = "en"):
    docs_root = get_docs_root(lang)
    DST_REPORTS = docs_root / "reports"
    ensure(DST_REPORTS)
    report_index_rows: list[str] = []
    index_totals: dict = {"reports": 0, "types": set(), "latest": None}
    nav_entries: list[str] = []

    if not any(root.exists() for root in report_roots()):
        write(DST_REPORTS / "index.md", f"# {t(lang, 'reports')}\n\nNo reports found.\n")
        return

    tickers = _sample_dirs(merged_ticker_dirs())
    # Computed once: build_market_data() publishes exactly these, and each
    # ticker page links across to its own only if it is among them — a sample
    # build publishes a few tickers and --strict would reject a dangling link.
    priced_keys = set(published_price_keys())
    fundamental_link_keys = set(published_fundamental_keys())

    for ticker_dir in tickers:
        ticker = ticker_dir.name.lower()
        meta = get_meta(ticker)
        dst_dir = DST_REPORTS / ticker
        ensure(dst_dir)

        # Collect files for this ticker, merged across fundamental/technical/stock roots
        files = ticker_files(ticker)
        md_files   = [f for f in files if f.suffix == ".md"]
        html_files = [f for f in files if f.suffix == ".html"]
        other_files = [f for f in files if f.suffix not in (".md", ".html", "") and f.is_file()]

        # Perf fix #4 — only publish reports within the retention window
        md_files    = [f for f in md_files if within_retention(f)]
        html_files  = [f for f in html_files if within_retention(f)]
        other_files = [f for f in other_files if within_retention(f)]

        # Sample-build: cap files per ticker so a smoke build stays tiny.
        md_files    = _sample(md_files)
        html_files  = _sample(html_files)
        other_files = _sample(other_files)

        if not (md_files or html_files):
            continue  # skip empty dirs

        # Derive the OHLCV payload from the price store next to the page, so the
        # hero chart fetches it with a page-relative URL — works for EN and ZH
        # and under `mkdocs serve`. Report bodies in this same directory reach it
        # as "../kline.json" from their own directory URL.
        write_kline_payload(ticker, dst_dir)

        # Split md files by report type, newest-first so the latest is on top.
        technical_md, fundamental_md, other_md = split_by_type(md_files)
        html_files = by_date_desc(html_files)
        conflict = latest_verdict_conflict(fundamental_md, technical_md)
        latest_pair = {fundamental_md[0], technical_md[0]} if conflict else set()

        # EN: copy report files; ZH: skip copies — link to EN pages instead
        if lang == "en":
            # Older/newer neighbours are taken within one report type: stepping
            # from a fundamental report should land on the previous fundamental
            # report, not on whatever technical note came out the same morning.
            by_type: "dict[str, list[Path]]" = {}
            for f in md_files:
                by_type.setdefault(report_type_key(f), []).append(f)
            neighbours: "dict[Path, tuple[Path | None, Path | None]]" = {}
            for ordered in by_type.values():
                ordered = by_date_desc(ordered)
                for i, f in enumerate(ordered):
                    newer = ordered[i - 1] if i > 0 else None
                    older = ordered[i + 1] if i + 1 < len(ordered) else None
                    neighbours[f] = (older, newer)
            for f in md_files:
                yaml_body, _ = split_frontmatter(f.read_text(encoding="utf-8", errors="ignore"))
                older, newer = neighbours[f]
                # Perf fix #1 — exclude report bodies from the search index
                copy_file(f, dst_dir / f.name, extra_meta=SEARCH_EXCLUDE_META,
                          chart_block=report_chart_block(ticker, f),
                          meta_block=report_meta_block(
                              ticker, meta, f, frontmatter_fields(yaml_body), lang,
                              prev=older, nxt=newer,
                              conflict=conflict if f in latest_pair else None))
            for f in html_files + other_files:
                copy_file(f, dst_dir / f.name)

        # For ZH, links point to the EN pages (absolute site paths).
        # For EN, links are relative (MkDocs resolves .md → directory URL).
        def report_link(f: Path) -> str:
            if lang == "zh":
                # Absolute link → EN report page
                return f"{SITE_BASE}/reports/{ticker}/{f.stem}/"
            return f.name  # relative, resolved by MkDocs

        def html_link(f: Path) -> str:
            if lang == "zh":
                return f"{SITE_BASE}/reports/{ticker}/{f.name}"
            return f.name

        def emit_section(heading: str, ordered: list[Path], link_fn):
            """Append a report section: the RECENT_COUNT newest shown directly,
            the remainder folded into a collapsible 'Show N older' block."""
            if not ordered:
                return
            lines.append(f"### {heading}")
            lines.append("")
            for f in ordered[:RECENT_COUNT]:
                lines.append(f"- [{report_label(f)}]({link_fn(f)}){{.report-link}}")
            lines.append("")
            older = ordered[RECENT_COUNT:]
            if older:
                lines.append(f'??? note "{t(lang, "show_older").format(n=len(older))}"')
                lines.append("")
                for f in older:
                    lines.append(f"    - [{report_label(f)}]({link_fn(f)}){{.report-link}}")
                lines.append("")

        # Generate per-ticker index.md. How many of each report type exist —
        # shown as a hero chip here and as a cell on the top-level index below.
        counts = [c for c in [
            f"📊 {len(fundamental_md)}" if fundamental_md else "",
            f"📈 {len(technical_md)}" if technical_md else "",
            f"🗂️ {len(other_md)}" if other_md else "",
            f"🌐 {len(html_files)}" if html_files else "",
        ] if c]
        lines = [
            # No flag in the h1: extra.css paints h1 text through a clipped
            # gradient, which a twemoji SVG ignores in favour of its own fill —
            # so "✈️" rendered as a black plane on the dark scheme's near-black
            # background. The hero carries it instead, on a card, at icon size.
            f"# {meta['name']} ({ticker.upper()})",
            "",
            ticker_hero_block(ticker, meta, counts, lang, conflict),
            "",
        ]
        # TradingView-style candlestick chart (30D/180D/360D) as the page hero.
        chart = kline_block(ticker)
        if chart:
            lines += [chart, ""]
            # The hero chart only shows the last ~18 months; point readers at the
            # Market Data page for the full store, the derived charts and the
            # CSVs. Guarded on the page actually existing — a sample build
            # publishes only a few tickers and --strict would reject a dangling
            # link.
            if ticker in priced_keys:
                lines += [f"[:material-chart-line: {t(lang, 'md_more')}]"
                          f"(../../{MD_DIR}/{ticker}/index.md){{.report-link}}", ""]
        # The same ticker's daily news briefs live in their own section; one
        # row here saves the trip back through the tab bar. Guarded on that
        # page actually being built (source, retention and sample rules).
        if news_available(ticker):
            lines += [f"[:material-newspaper-variant-outline: {t(lang, 'market_news')} · {ticker.upper()}]"
                      f"(../../market_news/{ticker}/index.md){{.report-link}}", ""]
        # Price-target & implied-return table directly under the chart, sourced
        # from the latest fundamental report's scenario targets.
        target_tbl = target_price_block(
            ticker, fundamental_md[0] if fundamental_md else None, lang
        )
        if target_tbl:
            lines += [target_tbl]

        # Reported fundamentals: a trailing-twelve-month line and the three
        # charts worth reading at a glance, with the other thirteen one click
        # away. Guarded on the section having published a page for this ticker,
        # since the block links to it and --strict rejects a dangling link.
        if ticker in fundamental_link_keys:
            snapshot = fundamentals_snapshot_block(ticker, lang)
            if snapshot:
                lines += [snapshot]
        lines += [
            "---",
            "",
        ]

        # Quick-access cards → the single newest report of each type.
        cards = []
        if fundamental_md:
            cards.append((t(lang, "fundamental_analysis"), fundamental_md[0], report_link, False))
        if technical_md:
            cards.append((t(lang, "technical_analysis"), technical_md[0], report_link, False))
        if other_md:
            cards.append((t(lang, "other_reports"), other_md[0], report_link, False))
        if html_files:
            cards.append((t(lang, "html_reports"), html_files[0], html_link, True))
        if cards:
            lines.append(f"## {t(lang, 'latest_reports')}")
            lines.append("")
            lines.append('<div class="grid cards" markdown>')
            lines.append("")
            for title, f, link_fn, is_html in cards:
                # `.card-cta` renders the link as a filled button (extra.css) so
                # the primary action on each card reads as clickable at a glance.
                attrs = "{.card-cta target=_blank}" if is_html else "{.card-cta}"
                lines.append(f"-   __{title}__")
                lines.append("")
                lines.append(f"    ---")
                lines.append("")
                lines.append(f"    **{t(lang, 'latest')}:** {report_label(f)}")
                lines.append("")
                lines.append(
                    f"    [:octicons-arrow-right-24: {t(lang, 'open_latest')}]"
                    f"({link_fn(f)}){attrs}"
                )
                lines.append("")
            lines.append("</div>")
            lines.append("")

        lines.append(f"## {t(lang, 'available_reports')}")
        lines.append("")

        emit_section(t(lang, "fundamental_analysis"), fundamental_md, report_link)
        emit_section(t(lang, "technical_analysis"), technical_md, report_link)
        emit_section(t(lang, "other_reports"), other_md, report_link)

        if html_files:
            lines.append(f"### {t(lang, 'html_reports')}")
            lines.append("")
            for f in html_files:
                lines.append(
                    f"- [{report_label(f)}]({html_link(f)}){{.report-link target=_blank}}"
                )
            lines.append("")

        write(dst_dir / "index.md", "\n".join(lines))

        # Card for the top-level index. Each per-type badge opens the newest
        # report of that type directly; the card itself opens the ticker page.
        # Raw HTML, so hrefs are written against the index's directory URL.
        def latest_href(f: Path) -> str:
            if lang == "zh":
                return f"{SITE_BASE}/reports/{ticker}/{f.stem}/"
            return f"{ticker}/{f.stem}/"

        badges: "list[tuple[str, str | None]]" = []
        if fundamental_md:
            badges.append((f"📊 {len(fundamental_md)}", latest_href(fundamental_md[0])))
        if technical_md:
            badges.append((f"📈 {len(technical_md)}", latest_href(technical_md[0])))
        if other_md:
            badges.append((f"🗂️ {len(other_md)}", latest_href(other_md[0])))
        if html_files:
            badges.append((f"🌐 {len(html_files)}", None))
        newest = by_date_desc(md_files)[0] if md_files else None
        newest_date = _file_date(newest) if newest else None
        report_index_rows.append(hub_card(
            href=f"{ticker}/", flag=meta["flag"], ticker=ticker, name=meta["name"],
            sector=meta["sector"], badges=badges,
            latest=newest_date.isoformat() if newest_date else None,
            change=_ticker_change(ticker), lang=lang,
            spark=sparkline_svg(ticker, lang),
        ))
        index_totals["reports"] += len(md_files) + len(html_files)
        index_totals["types"].update(report_type_key(f) for f in md_files)
        if newest_date and (index_totals["latest"] is None or newest_date > index_totals["latest"]):
            index_totals["latest"] = newest_date

    # Top-level reports/index.md: a stats strip, the disclaimer as one line,
    # then a filterable card grid. The old page also repeated every ticker's
    # full report list below the table — thousands of links the per-ticker
    # pages already carry, and a table of contents 38 entries long.
    n_tickers = len(report_index_rows)
    latest = index_totals["latest"]
    top_lines = [
        f"# {t(lang, 'analysis_reports')}",
        "",
        f"{t(lang, 'ai_generated')}. {t(lang, 'last_built')}: **{TODAY}**",
        "{: .hub-lead }",
        "",
        hub_stats_block([
            (t(lang, "hub_tickers"), str(n_tickers), ""),
            (t(lang, "hub_reports"), f"{index_totals['reports']:,}",
             t(lang, "hub_window").format(days=RETENTION_DAYS) if RETENTION_DAYS else ""),
            (t(lang, "hub_types"), str(len(index_totals["types"])), ""),
            (t(lang, "hub_latest"), latest.isoformat() if latest else "—", ""),
        ]),
        "",
        hub_notice_block(lang),
        "",
        f"## {t(lang, 'report_index')}",
        "",
        f"📊 {t(lang, 'fundamental_analysis').replace('📊 ', '')} &nbsp;·&nbsp; "
        f"📈 {t(lang, 'technical_analysis').replace('📈 ', '')} &nbsp;·&nbsp; "
        f"🗂️ {t(lang, 'other_reports').replace('🗂️ ', '')} &nbsp;·&nbsp; "
        f"🌐 {t(lang, 'html_reports').replace('🌐 ', '')}",
        "{: .hub-legend }",
        "",
        hub_filter_block(lang, n_tickers),
        "",
        hub_grid_block(report_index_rows, lang),
        "",
    ]

    write(DST_REPORTS / "index.md", "\n".join(top_lines))


# ── 1b. ai_gen_report/market_news → docs/market_news/ ───────────────────────
def build_market_news(lang: str = "en"):
    """Build market news section from market_news/<ticker>/market_news_<date>_<provider>.md"""
    docs_root = get_docs_root(lang)
    DST_MARKET_NEWS = docs_root / "market_news"
    ensure(DST_MARKET_NEWS)

    if not SRC_MARKET_NEWS.exists():
        write(DST_MARKET_NEWS / "index.md", f"# {t(lang, 'market_news')}\n\nNo market news found.\n")
        return

    ticker_dirs = _sample_dirs(sorted([d for d in SRC_MARKET_NEWS.iterdir() if d.is_dir()]))
    index_rows: list[str] = []
    index_totals: dict = {"briefs": 0, "latest": None}

    for ticker_dir in ticker_dirs:
        ticker = ticker_dir.name.lower()
        meta = get_meta(ticker)
        dst_ticker_dir = DST_MARKET_NEWS / ticker
        ensure(dst_ticker_dir)

        # Get all market_news_*.md files directly in ticker dir
        # Perf fix #4 — only publish news within the retention window
        md_files = _sample(sorted(
            [f for f in ticker_dir.iterdir() if f.is_file() and f.name.startswith("market_news_") and f.suffix == ".md" and within_retention(f)],
            reverse=True,
        ))
        # Also support legacy README.md in date subdirs
        date_dirs = _sample(sorted([d for d in ticker_dir.iterdir() if d.is_dir() and within_retention(d)], reverse=True))
        news_files = []

        ordered = by_date_desc(md_files)
        for i, md_file in enumerate(ordered):
            # Extract date from filename: market_news_YYYY-MM-DD_openai.md
            parts = md_file.stem.split("_")  # ['market', 'news', 'YYYY-MM-DD', 'openai']
            date_str = parts[2] if len(parts) >= 3 else md_file.stem
            if lang == "en":
                dst_file = dst_ticker_dir / md_file.name
                yaml_body, _ = split_frontmatter(md_file.read_text(encoding="utf-8", errors="ignore"))
                copy_file(md_file, dst_file, extra_meta=SEARCH_EXCLUDE_META,
                          meta_block=report_meta_block(
                              ticker, meta, md_file, frontmatter_fields(yaml_body), lang,
                              prev=ordered[i + 1] if i + 1 < len(ordered) else None,
                              nxt=ordered[i - 1] if i > 0 else None))
                news_files.append((date_str, dst_file.name, None))
            else:
                # ZH: link to EN page, no copy
                en_url = f"{SITE_BASE}/market_news/{ticker}/{md_file.stem}/"
                news_files.append((date_str, md_file.name, en_url))

        for date_dir in date_dirs:
            readme = date_dir / "README.md"
            if readme.exists():
                if lang == "en":
                    dst_file = dst_ticker_dir / f"{date_dir.name}.md"
                    copy_file(readme, dst_file, extra_meta=SEARCH_EXCLUDE_META)
                    news_files.append((date_dir.name, dst_file.name, None))
                else:
                    en_url = f"{SITE_BASE}/market_news/{ticker}/{date_dir.name}/"
                    news_files.append((date_dir.name, f"{date_dir.name}.md", en_url))

        if not news_files:
            continue
        # The dated-file briefs are newest-first already, but a ticker that also
        # carries legacy <date>/README.md folders has those appended after them,
        # so merge the two into one newest-first order before anything reads
        # news_files[0] as "the latest".
        news_files.sort(key=lambda row: row[0], reverse=True)

        # Per-ticker page: the same hero the report index opens with (chips
        # plus KPI tiles, flag on a card rather than in the gradient h1), then
        # the briefs as rows — newest first, older ones folded.
        n_news = len(news_files)
        lines = [
            f"# {meta['name']} ({ticker.upper()}) — {t(lang, 'market_news')}",
            "",
            ticker_hero_block(ticker, meta, [f"📰 {n_news}"], lang),
            "",
        ]
        if (docs_root / "reports" / ticker / "index.md").exists():
            lines += [f"[:material-file-chart-outline: {t(lang, 'analysis_reports')} · {ticker.upper()}]"
                      f"(../../reports/{ticker}/index.md){{.report-link}}", ""]
        lines += [
            f"## 📰 {t(lang, 'hub_news_timeline')}",
            "",
            t(lang, "hub_news_timeline_desc"),
            "",
        ]

        def news_row(date_str: str, filename: str, en_url: "str | None") -> str:
            stem = Path(filename).stem
            provider = stem[len(f"market_news_{date_str}"):].strip("_-").replace("_", " ").title()
            label = f"{date_str} · {provider}" if provider else date_str
            return f"- [{label}]({en_url if en_url else filename}){{.report-link}}"

        for row in news_files[:RECENT_COUNT]:
            lines.append(news_row(*row))
        lines.append("")
        older = news_files[RECENT_COUNT:]
        if older:
            lines.append(f'??? note "{t(lang, "show_older").format(n=len(older))}"')
            lines.append("")
            for row in older:
                lines.append("    " + news_row(*row))
            lines.append("")

        write(dst_ticker_dir / "index.md", "\n".join(lines))

        # Card for the top-level index; the badge opens the newest brief.
        latest_date, latest_name, latest_en = news_files[0]
        latest_href = latest_en if latest_en else f"{ticker}/{Path(latest_name).stem}/"
        index_rows.append(hub_card(
            href=f"{ticker}/", flag=meta["flag"], ticker=ticker, name=meta["name"],
            sector=meta["sector"], badges=[(f"📰 {n_news}", latest_href)],
            latest=latest_date, change=_ticker_change(ticker), lang=lang,
        ))
        index_totals["briefs"] += n_news
        if index_totals["latest"] is None or latest_date > index_totals["latest"]:
            index_totals["latest"] = latest_date

    # Top-level market_news/index.md — same shape as the reports index.
    n_tickers = len(index_rows)
    top_lines = [
        f"# {t(lang, 'market_news')}",
        "",
        f"{t(lang, 'market_news_desc')}. {t(lang, 'last_built')}: **{TODAY}**",
        "{: .hub-lead }",
        "",
        hub_stats_block([
            (t(lang, "hub_tickers"), str(n_tickers), ""),
            (t(lang, "hub_briefs"), f"{index_totals['briefs']:,}",
             t(lang, "hub_window").format(days=RETENTION_DAYS) if RETENTION_DAYS else ""),
            (t(lang, "hub_latest"), index_totals["latest"] or "—", ""),
        ]),
        "",
        hub_notice_block(lang),
        "",
        f"## {t(lang, 'company_index')}",
        "",
        hub_filter_block(lang, n_tickers),
        "",
        hub_grid_block(index_rows, lang),
        "",
    ]

    write(DST_MARKET_NEWS / "index.md", "\n".join(top_lines))


# ── 2. notebook_llm → docs/notebooks/ ────────────────────────────────────────
# Perf fix #5 — notebook PDFs (14–19 MB each, ~200 MB total) are NOT copied into
# the published site. They are linked from GitHub raw instead, mirroring how the
# 10-K PDFs are handled. Keeps the GitHub Pages payload small.
NOTEBOOK_RAW_BASE = "https://raw.githubusercontent.com/yennanliu/finance_data/main/notebook_llm"


def build_notebooks(lang: str = "en"):
    docs_root = get_docs_root(lang)
    DST_NOTEBOOKS = docs_root / "notebooks"
    ensure(DST_NOTEBOOKS)

    if not SRC_NOTEBOOK.exists():
        write(DST_NOTEBOOKS / "index.md", f"# {t(lang, 'ai_notebooks')}\n\nNo notebooks found.\n")
        return

    ticker_dirs = _sample_dirs(sorted([d for d in SRC_NOTEBOOK.iterdir() if d.is_dir()]))
    index_rows: list[str] = []

    for ticker_dir in ticker_dirs:
        ticker = ticker_dir.name.lower()
        meta = get_meta(ticker)
        dst_dir = DST_NOTEBOOKS / ticker
        ensure(dst_dir)

        pdfs  = _sample(sorted(ticker_dir.glob("*.pdf")))
        txts  = _sample(sorted(ticker_dir.glob("*.txt")))
        mds   = _sample(sorted(ticker_dir.glob("*.md")))

        # EN: copy text/markdown only — PDFs are linked from GitHub (perf fix #5).
        # ZH: link to EN pages, no copy.
        if lang == "en":
            for f in txts + mds:
                # Exclude notebook bodies from the search index (perf fix #1)
                extra_meta = SEARCH_EXCLUDE_META if f.suffix == ".md" else ""
                copy_file(f, dst_dir / f.name, extra_meta=extra_meta)

        def nb_link(f: Path) -> str:
            # PDFs are not published with the site — link to the GitHub raw copy.
            if f.suffix == ".pdf":
                return f"{NOTEBOOK_RAW_BASE}/{ticker_dir.name}/{f.name}"
            if lang == "zh":
                # md files use directory URL; other non-md files keep the filename
                if f.suffix == ".md":
                    return f"{SITE_BASE}/notebooks/{ticker}/{f.stem}/"
                return f"{SITE_BASE}/notebooks/{ticker}/{f.name}"
            return f.name

        # Per-ticker index
        lines = [
            f"# {meta['flag']} {meta['name']} — {t(lang, 'ai_notebooks')}",
            "",
            f"> **{t(lang, 'sector')}:** {meta['sector']}",
            "",
            "---",
            "",
        ]

        if pdfs:
            lines += [f"## {t(lang, 'research_docs')}", ""]
            for f in pdfs:
                size_kb = int(f.stat().st_size / 1024)
                lines.append(
                    f"- [:material-file-pdf-box: {f.stem}]({nb_link(f)}){{target=_blank}}  "
                    f"<small>({size_kb} KB)</small>"
                )
            lines.append("")

        if txts or mds:
            lines += [f"## {t(lang, 'notes_outlines')}", ""]
            for f in list(txts) + list(mds):
                lines.append(f"- [{f.stem}]({nb_link(f)})")
            lines.append("")

        write(dst_dir / "index.md", "\n".join(lines))

        file_count = len(pdfs) + len(txts) + len(mds)
        index_rows.append(
            f"| {meta['flag']} [{ticker.upper()}]({ticker}/index.md) "
            f"| {meta['name']} | {meta['sector']} "
            f"| {len(pdfs)} PDFs, {len(txts)+len(mds)} notes |"
        )

    # Top-level notebooks/index.md
    top_lines = [
        f"# {t(lang, 'ai_notebooks')}",
        "",
        f"> {t(lang, 'deep_dive')}. {t(lang, 'last_built')}: **{TODAY}**",
        "",
        f"| | {t(lang, 'ticker')} | {t(lang, 'company')} | {t(lang, 'sector')} | {t(lang, 'files')} |",
        "|---|--------|---------|--------|-------|",
    ] + index_rows + [
        "",
        "---",
        "",
        f"## {t(lang, 'about_notebooklm')}",
        "",
        t(lang, 'notebooklm_desc'),
    ]

    write(DST_NOTEBOOKS / "index.md", "\n".join(top_lines))


# ── 3. 10-k / 10-q → docs/sec/{10k,10q}/ (per-company pages, GitHub PDF links) ─
GITHUB_RAW_BASE = "https://raw.githubusercontent.com/yennanliu/finance_data/main"
GITHUB_BLOB_BASE = "https://github.com/yennanliu/finance_data/blob/main"

# Per-form knobs for build_filing_index(). 10-K filings are keyed by year
# (AAPL_2025_10-K.pdf); 10-Q filings by period-end date (AAPL_2025-06-28_10-Q.pdf),
# because three quarterlies share a year and would otherwise collapse onto one row.
FILING_SPECS = {
    "10k": {
        "src": SRC_10K,
        "repo_dir": "10-k",
        "label": "10-K",
        "title_key": "annual_reports",
        "desc_key": "sec_annual_desc",
        "location_key": "file_location_desc",
        "section_key": "annual_filings_for",
        "back_key": "back_to_index",
        "download_key": "download_desc",
        "period_key": "year",
        "download_cmd": [
            "# Reports here are auto-refreshed monthly from SEC EDGAR via GitHub Actions.",
            "# To fetch manually — recent 10-Ks for a ticker (auto-detects 20-F for",
            "# foreign filers like TSM); existing files are skipped:",
            "python scripts/download_10k_edgar.py AAPL --years 3",
        ],
    },
    "10q": {
        "src": SRC_10Q,
        "repo_dir": "10-q",
        "label": "10-Q",
        "title_key": "quarterly_reports",
        "desc_key": "sec_quarterly_desc",
        "location_key": "file_location_desc_10q",
        "section_key": "quarterly_filings_for",
        "back_key": "back_to_10q_index",
        "download_key": "download_desc_10q",
        "period_key": "period",
        "download_cmd": [
            "# Reports here are auto-refreshed monthly from SEC EDGAR via GitHub Actions.",
            "# To fetch manually — latest quarterly for a ticker; existing files are skipped:",
            "python scripts/download_10q_edgar.py AAPL --limit 1",
            "",
            "# Foreign private issuers (e.g. TSM) file 6-K rather than 10-Q.",
            "python scripts/download_10q_edgar.py TSM --form 6-K",
        ],
    },
}

# Full period-end date (10-Q) if present, else a bare year (10-K).
_PERIOD_RE = re.compile(r"((?:20|19)\d{2})(-\d{2}-\d{2})?")


def _filing_period(filename: str) -> "tuple[str, str]":
    """→ (display period, year) parsed off a filing filename; ('—', '') if absent."""
    m = _PERIOD_RE.search(filename)
    if not m:
        return "—", ""
    return m.group(0), m.group(1)


def build_filing_index(lang: str = "en", form: str = "10k"):
    spec = FILING_SPECS[form]
    src = spec["src"]
    docs_root = get_docs_root(lang)
    DST_SEC = docs_root / "sec"
    DST_FORM_DIR = DST_SEC / form
    ensure(DST_FORM_DIR)

    if not src.exists():
        write(DST_SEC / f"{form}.md", f"# {t(lang, spec['title_key'])}\n\nNo filings found.\n")
        return

    company_dirs = _sample_dirs(sorted([d for d in src.iterdir() if d.is_dir()]))
    table_rows: list[str] = []
    total_pdfs = 0

    for company_dir in company_dirs:
        pdfs = _sample(sorted(company_dir.glob("*.pdf"), key=lambda p: p.name, reverse=True))
        if not pdfs:
            continue
        total_pdfs += len(pdfs)

        # Try to extract ticker from dir name
        dir_name = company_dir.name
        # Patterns: "Apple_Inc_-", "aapl", "pltr", etc.
        ticker_guess = dir_name.split("_")[0] if "_" in dir_name else dir_name
        ticker_clean = ticker_guess.lower().strip("-").strip()
        meta = get_meta(ticker_clean)

        # Extract years from filenames
        years = {year for _, year in map(_filing_period, (p.name for p in pdfs)) if year}
        year_str = ", ".join(sorted(years, reverse=True)) if years else "—"

        # Format company display name
        display_name = meta["name"] if meta["name"] != ticker_clean.upper() else dir_name.replace("_", " ").rstrip(" -")

        # Create per-company sub-page
        slug = slugify(dir_name)
        dst_company = DST_FORM_DIR / slug
        ensure(dst_company)

        company_lines = [
            f"# {meta['flag']} {display_name} — {spec['label']}",
            "",
            f"> **{t(lang, 'ticker')}:** `{ticker_clean.upper()}` &nbsp;|&nbsp; "
            f"**{t(lang, 'sector')}:** {meta['sector']} &nbsp;|&nbsp; "
            f"**{t(lang, 'total')}:** {len(pdfs)} {t(lang, 'files')}",
            "",
            f"[:material-arrow-left: {t(lang, spec['back_key'])}](../../{form}.md)",
            "",
            "---",
            "",
            f"## {t(lang, spec['section_key'])} {display_name}",
            "",
            f"| {t(lang, spec['period_key'])} | {t(lang, 'filename')} | {t(lang, 'view')} |",
            "|------|----------|------|",
        ]

        for pdf in pdfs:
            period, _ = _filing_period(pdf.name)
            # URL-encode spaces in filename just in case
            safe_name = pdf.name.replace(" ", "%20")
            blob_url = f"{GITHUB_BLOB_BASE}/{spec['repo_dir']}/{dir_name}/{safe_name}"
            raw_url = f"{GITHUB_RAW_BASE}/{spec['repo_dir']}/{dir_name}/{safe_name}"
            company_lines.append(
                f"| {period} | `{pdf.name}` "
                f"| [:material-file-pdf-box: GitHub]({blob_url}){{target=_blank}} "
                f"&nbsp; [:material-download: Download]({raw_url}){{target=_blank}} |"
            )

        write(dst_company / "index.md", "\n".join(company_lines))

        # Row for main table — link to company sub-page
        table_rows.append(
            f"| {meta['flag']} [{display_name}]({form}/{slug}/index.md) "
            f"| `{ticker_clean.upper()}` "
            f"| {meta['sector']} | {len(pdfs)} | {year_str} |"
        )

    lines = [
        f"# {t(lang, spec['title_key'])}",
        "",
        f"> {t(lang, spec['desc_key'])}. {t(lang, 'total')}: **{total_pdfs} PDFs** ({len(table_rows)} {t(lang, 'companies')}).",
        f"> {t(lang, 'last_indexed')}: **{TODAY}**",
        "",
        f"!!! tip \"{t(lang, 'view_filings')}\"",
        f"    {t(lang, spec['location_key'])}: `git clone https://github.com/yennanliu/finance_data.git`  ",
        f"    Click any company below to view and download individual PDF filings directly from GitHub.",
        "",
        f"## {t(lang, 'company_index')}",
        "",
        f"| {t(lang, 'company')} | {t(lang, 'ticker')} | {t(lang, 'sector')} | # {t(lang, 'files')} | {t(lang, 'years')} |",
        "|---------|--------|--------|---------|-------|",
    ] + table_rows + [
        "",
        "---",
        "",
        f"## {t(lang, 'download_more')}",
        "",
        f"{t(lang, spec['download_key'])}:",
        "",
        "```bash",
    ] + spec["download_cmd"] + [
        "```",
        "",
        "See the [Scripts page](../scripts.md) for full documentation.",
    ]

    write(DST_SEC / f"{form}.md", "\n".join(lines))


# ── 4. 13-f / 6-k indices ────────────────────────────────────────────────────
# (10-Q is indexed by build_filing_index above, alongside 10-K.)
def build_other_sec(lang: str = "en"):
    docs_root = get_docs_root(lang)
    DST_SEC = docs_root / "sec"
    ensure(DST_SEC)

    # 13-F
    lines_13f = [
        "# 13-F Institutional Holdings",
        "",
        f"> 13-F filings track institutional investment managers' holdings. Last indexed: **{TODAY}**",
        "",
        "!!! info",
        "    13-F filings to be added. These reveal what major fund managers own each quarter.",
    ]
    write(DST_SEC / "13f.md", "\n".join(lines_13f))

    # 6-K (Grab)
    grab_6k = SRC_6K / "grab"
    pdfs_6k = _sample(list(grab_6k.glob("*.pdf"))) if grab_6k.exists() else []
    lines_6k = [
        "# 6-K Current Reports",
        "",
        f"> Foreign private issuer current reports. Last indexed: **{TODAY}**",
        "",
        "## Grab Holdings (GRAB)",
        "",
        f"**{len(pdfs_6k)} 6-K filings** stored in `6-k/grab/`",
        "",
        "| # | Filename |",
        "|---|----------|",
    ] + [f"| {i+1} | `{p.name}` |" for i, p in enumerate(pdfs_6k[:20])]

    if len(pdfs_6k) > 20:
        lines_6k.append(f"\n_... and {len(pdfs_6k)-20} more files_")

    write(DST_SEC / "6k.md", "\n".join(lines_6k))

    # SEC section index
    sec_index = [
        "# SEC Filings",
        "",
        "| Form | Description | Status |",
        "|------|-------------|--------|",
        "| [10-K](10k.md) | Annual report | ✅ Indexed |",
        "| [10-Q](10q.md) | Quarterly report | ✅ Indexed |",
        "| [13-F](13f.md) | Institutional holdings | 📋 Planned |",
        "| [6-K](6k.md) | Foreign current reports | ✅ Grab filings |",
    ]
    write(DST_SEC / "index.md", "\n".join(sec_index))


# ── 5. investor_day → docs/investor_day/ ──────────────────────────────────────
def build_investor_day(lang: str = "en"):
    docs_root = get_docs_root(lang)
    DST_INV_DAY = docs_root / "investor_day"
    ensure(DST_INV_DAY)

    if not SRC_INV_DAY.exists():
        write(DST_INV_DAY / "index.md", f"# {t(lang, 'investor_day')}\n\nNo materials found.\n")
        return

    rows: list[str] = []
    for company_dir in _sample_dirs(sorted([d for d in SRC_INV_DAY.iterdir() if d.is_dir()])):
        ticker = company_dir.name.lower()
        meta = get_meta(ticker)
        dst_dir = DST_INV_DAY / ticker
        ensure(dst_dir)

        pdfs = _sample(sorted(company_dir.glob("*.pdf")))
        for pdf in pdfs:
            copy_file(pdf, dst_dir / pdf.name)
            size_mb = round(pdf.stat().st_size / 1024 / 1024, 1)
            rows.append(
                f"| {meta['flag']} {meta['name']} | `{ticker.upper()}` "
                f"| [:material-file-pdf-box: {pdf.stem}]({ticker}/{pdf.name}){{target=_blank}} "
                f"| {size_mb} MB |"
            )

        if pdfs:
            inner = [
                f"# {meta['flag']} {meta['name']} — Investor Day",
                "",
                "## Presentations",
                "",
            ] + [
                f"- [:material-file-pdf-box: {pdf.stem}]({pdf.name}){{target=_blank}} ({round(pdf.stat().st_size/1024/1024,1)} MB)"
                for pdf in pdfs
            ]
            write(dst_dir / "index.md", "\n".join(inner))

    lines = [
        "# Investor Day Materials",
        "",
        f"> Company presentations from investor days and analyst events. Last updated: **{TODAY}**",
        "",
        "| Company | Ticker | Presentation | Size |",
        "|---------|--------|--------------|------|",
    ] + rows

    write(DST_INV_DAY / "index.md", "\n".join(lines))


# ── 6. data/prices → docs/prices/ ─────────────────────────────────────────────
# The committed price store already powers every chart on the site, but only as
# an implementation detail — nothing exposed the data itself. This section
# publishes it as a first-class dataset: a browsable page per ticker with the
# charts you cannot draw from candles alone (drawdown, rolling volatility,
# return distribution, monthly seasonality), plus the raw CSV to download.
#
# Every number shown here is derived at build time by
# scripts/analysis/data/price_analytics.py, so the page and the download can
# never disagree, and the arithmetic is covered by tests/test_price_analytics.py.

# The Price Data candlestick carries the *whole* store, so it offers ranges the
# report charts cannot: one month through ten years.
PRICE_PAGE_RANGES = "30,180,360,756,2520"
PRICE_PAGE_MA = "20+,60+,200"

# Heatmap shading thresholds (absolute monthly return, %) → CSS class suffix 1-4.
_HEAT_STEPS = (2.0, 5.0, 10.0)

_MONTH_ABBR = {
    "en": ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
           "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
    "zh": tuple(f"{m}月" for m in range(1, 13)),
}


def price_keys() -> "list[str]":
    """Every ticker key in the committed store, sorted. Read live off the module
    global so tests can point PRICES_DIR at a fixture directory."""
    if not PRICES_DIR.exists():
        return []
    return sorted(p.name[:-4] for p in PRICES_DIR.glob("*.csv"))


def published_price_keys() -> "list[str]":
    """Published tickers whose Market Data page has a price half.

    Report pages consult this before linking across, so the sections can never
    disagree about which tickers have a page. The sampling lives in
    market_data_keys() so both halves of a sample build cover the same names.
    """
    return [k for k in market_data_keys() if store_bars(k)]


def full_price_payload(key: str, bars: "list[dict]") -> str:
    """The whole stored history in the shape kline-chart.js consumes.

    Same schema as kline.json — the report pages just get a windowed slice of it
    — so one widget serves both without knowing which page it is on.
    """
    symbol = prices.to_yf_symbol(key)
    return json.dumps({
        "ticker": key.upper(),
        "symbol": symbol,
        "currency": prices.currency_for(symbol),
        "updated": bars[-1]["date"],
        "bars": [{"t": b["date"],
                  "o": float(prices.fmt_price(b["open"])),
                  "h": float(prices.fmt_price(b["high"])),
                  "l": float(prices.fmt_price(b["low"])),
                  "c": float(prices.fmt_price(b["close"])),
                  "v": b["volume"]} for b in bars],
    }, separators=(",", ":"))


def analytics_payload_dict(key: str, bars: "list[dict]") -> dict:
    """Pre-computed series for price-charts.js, plus the summary as metadata.

    The browser does no maths: it fetches this and draws. Keeping the
    computation in Python is what lets pytest assert on the numbers the site
    actually shows — and lets the page builder read the same series back, so a
    chart's average line is the average of the points it is drawn over.
    """
    return {
        "ticker": key.upper(),
        "updated": bars[-1]["date"],
        "summary": price_analytics.summary(bars),
        "drawdown": price_analytics.drawdown_series(bars),
        "volatility": price_analytics.volatility_series(bars),
        "histogram": price_analytics.return_histogram(bars),
    }


def analytics_payload(key: str, bars: "list[dict]") -> str:
    return json.dumps(analytics_payload_dict(key, bars), separators=(",", ":"))


def _pct_cell(v: "float | None", digits: int = 2) -> str:
    """A signed percentage as a coloured span ('—' when undefined).

    Raw HTML rather than attr_list: this lands inside a Markdown table cell,
    where `{.pos}` would be rendered literally.
    """
    if v is None:
        return "—"
    cls = "pos" if v >= 0 else "neg"
    return f'<span class="{cls}">{v:+.{digits}f}%</span>'


def _num(v: "float | None", digits: int = 2) -> str:
    return "—" if v is None else f"{v:,.{digits}f}"


def _pct_plain(v: "float | None", digits: int = 2) -> str:
    """An unsigned percentage. The suffix lives inside the helper so a missing
    value renders as '—' rather than '—%'."""
    return "—" if v is None else f"{v:,.{digits}f}%"


def _compact_volume(v: "int | None") -> str:
    """Volume as 1.23B / 45.6M / 789K."""
    if not v:
        return "—"
    for unit, size in (("B", 1e9), ("M", 1e6), ("K", 1e3)):
        if abs(v) >= size:
            return f"{v / size:.2f}{unit}"
    return str(v)


def _heat_class(v: "float | None") -> str:
    """CSS class for a monthly-return heatmap cell."""
    if v is None:
        return ""
    prefix = "g" if v >= 0 else "r"
    level = 1 + sum(1 for step in _HEAT_STEPS if abs(v) >= step)
    return f"{prefix}{level}"


def monthly_heatmap(bars: "list[dict]", lang: str) -> "list[str]":
    """Monthly-return grid as a Markdown table wrapped in a `.pheat` div.

    Newest year on top, matching the newest-first ordering used everywhere else
    on the site. Cells carry both a colour and the number — the colour is an
    accent, never the only channel.
    """
    rows = price_analytics.monthly_returns(bars)
    if not rows:
        return []
    out = ['<div class="pheat" markdown="1">', "",
           "| " + t(lang, "p_year") + " | "
           + " | ".join(_MONTH_ABBR.get(lang, _MONTH_ABBR["en"])) + " | "
           + t(lang, "p_year_total") + " |",
           "|" + "---|" * 14]
    for row in reversed(rows):
        cells = []
        for m in range(1, 13):
            v = row["months"].get(m)
            if v is None:
                cells.append("")
                continue
            cls = _heat_class(v)
            cells.append(f'<span class="{cls}">{v:+.1f}</span>')
        total = row["year_pct"]
        cells.append(f"**{total:+.1f}**" if total is not None else "")
        out.append(f"| **{row['year']}** | " + " | ".join(cells) + " |")
    out += ["", "</div>", ""]
    return out


def pchart_block(*, src: str, series: str, kind: str, title: str,
                 color: str = "blue", unit: str = "%",
                 labels: str = "", fmt: str = "", fmt2: str = "",
                 unit2: str = "", note: str = "", ylabel: str = "",
                 ylabel2: str = "", xlabel: str = "",
                 ref: "float | None" = None, ref_label: str = "") -> str:
    """Raw-HTML div for one derived-analytics chart (see price-charts.js).

    ``series``, ``color`` and ``labels`` may each be a comma-separated list to
    draw several series on one chart. The optional attributes are emitted only
    when set, so a single-series widget renders the same markup it always has.

    ``note`` is the one line saying what the chart means, and ``ylabel`` /
    ``ylabel2`` / ``xlabel`` name the axes: Lightweight Charts prints axis
    *values* but has no concept of an axis title, and a P/E river with neither
    is only readable by someone who already knows what a P/E band is.

    ``ref`` draws a dashed horizontal reference line — a historical average,
    say. The value is computed here rather than in the browser, for the same
    reason every other number is.
    """
    attrs = [f'data-src="{src}"', f'data-series="{series}"',
             f'data-kind="{kind}"', f'data-title="{title}"',
             f'data-color="{color}"', f'data-unit="{unit}"']
    for name, value in (("data-labels", labels), ("data-format", fmt),
                        ("data-format2", fmt2), ("data-unit2", unit2),
                        ("data-note", note), ("data-ylabel", ylabel),
                        ("data-ylabel2", ylabel2), ("data-xlabel", xlabel),
                        ("data-ref", "" if ref is None else f"{ref:g}"),
                        ("data-ref-label", ref_label)):
        if value != "":
            attrs.append(f'{name}="{value}"')
    return f'<div class="pchart" {" ".join(attrs)}></div>'


def _store_zip_bytes(price_keys_: "list[str]",
                     fundamental_keys_: "list[str]") -> bytes:
    """Every published CSV, both stores, in one deterministic archive.

    Members are namespaced prices/ and fundamentals/ because a ticker has a CSV
    in each and they are different tables.

    Fixed timestamps (and sorted members) so re-running the build produces
    byte-identical output — otherwise the incremental check would rewrite a
    multi-megabyte file on every run.
    """
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for folder, root, keys in (("prices", PRICES_DIR, price_keys_),
                                   ("fundamentals", FUNDAMENTALS_DIR,
                                    fundamental_keys_)):
            for key in keys:
                src = root / f"{key}.csv"
                if not src.exists():
                    continue
                info = zipfile.ZipInfo(f"{folder}/{key}.csv",
                                       date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                zf.writestr(info, src.read_bytes())
    return buf.getvalue()


# ── 7b. Financials ───────────────────────────────────────────────────────────
# Mirrors the Price Data section exactly: a store under data/, an overview page,
# a page per ticker, and a JSON payload the charts fetch. Every number comes
# from scripts/analysis/data/fundamental_analytics.py, so the page and the
# download can never disagree and the arithmetic is covered by
# tests/test_fundamental_analytics.py.
def fundamental_keys() -> "list[str]":
    if not FUNDAMENTALS_DIR.exists():
        return []
    return sorted(p.stem for p in FUNDAMENTALS_DIR.glob("*.csv"))


def published_fundamental_keys() -> "list[str]":
    """Published tickers whose Market Data page has a financials half.

    Report pages consult this before linking across; the sampling lives in
    market_data_keys() so a sample build covers the same names throughout.
    """
    return [k for k in market_data_keys() if fundamental_rows(k)]


_FUND_ROWS_CACHE: "dict[str, list[dict]]" = {}


def fundamental_rows(key: str) -> "list[dict]":
    """Parsed store rows for one ticker, read at most once per build.

    Per-share figures are split-adjusted against the price store's split events
    (fundamental_analytics.split_adjust) so every page divides a split-adjusted
    price by a split-adjusted EPS. The CSV download is the store as filed.
    """
    if key not in _FUND_ROWS_CACHE:
        _FUND_ROWS_CACHE[key] = fundamental_analytics.split_adjust(
            fundamentals.load_store(key, FUNDAMENTALS_DIR), store_bars(key))
    return _FUND_ROWS_CACHE[key]


def _series(rows: "list[dict]", metric: str) -> "list[dict]":
    """A metric as {t, v} points, skipping periods the filer does not tag."""
    return [{"t": r["period_end"], "v": r[metric]}
            for r in rows if r.get(metric) is not None]


def _derived_series(rows: "list[dict]", fn, key: str) -> "list[dict]":
    """A computed ratio as {t, v} points, over whichever periods yield one."""
    out = []
    for r in rows:
        v = fn(r).get(key)
        if v is not None:
            out.append({"t": r["period_end"], "v": round(v, 2)})
    return out


def fundamentals_payload_dict(key: str, rows: "list[dict]",
                              bars: "list[dict]",
                              market_bars: "list[dict] | None" = None) -> dict:
    """Every series the financial charts draw, in one payload.

    Returned as a dict so the page builder can read the same series back — the
    dashed average on a P/E chart is the average of exactly the points drawn.

    Ratios are computed on trailing-twelve-month figures rather than on single
    quarters: a margin is meaningful either way, but a P/E built on one
    quarter's earnings would be four times too high, and a seasonal business's
    quarterly margin swings would drown the trend.

    ``market_bars`` is the broad-market store (MARKET_PROXY) a beta is measured
    against. Without it there is no WACC, and the ROIC-vs-WACC chart and the
    WACC table are left off the page rather than drawn half-empty.
    """
    ttm = fundamental_analytics.ttm_series(rows)
    valuation = fundamental_analytics.valuation_series(rows, bars)

    payload = {
        "ticker": key.upper(),
        "updated": TODAY,
        "summary": fundamental_analytics.summary(rows, bars),
    }

    # Reported figures, per quarter, straight out of the store.
    for metric in ("revenue", "gross_profit", "operating_income", "net_income",
                   "eps_basic", "eps_diluted", "ocf", "capex",
                   "rnd_expense", "sga_expense"):
        payload[metric] = _series(rows, metric)

    # Growth, against the same quarter a year earlier.
    for metric in ("revenue", "operating_income", "net_income",
                   "eps_basic", "eps_diluted"):
        payload[f"{metric}_yoy"] = fundamental_analytics.yoy_growth(rows, metric)

    # Operating expenses stack, so the outer series carries the cumulative
    # total: Lightweight Charts has no stacking and the JS draws largest first.
    stacked_total, rnd_only = [], []
    for r in rows:
        rnd, sga = r.get("rnd_expense"), r.get("sga_expense")
        if rnd is None and sga is None:
            continue
        stacked_total.append({"t": r["period_end"], "v": (rnd or 0) + (sga or 0)})
        if rnd is not None:
            rnd_only.append({"t": r["period_end"], "v": rnd})
    payload["opex_total"] = stacked_total
    payload["opex_rnd"] = rnd_only

    payload["fcf"] = [{"t": r["period_end"], "v": v} for r in rows
                      if (v := fundamental_analytics.free_cash_flow(r)) is not None]
    payload["cash"] = [
        {"t": r["period_end"],
         "v": (r.get("cash_and_equiv") or 0) + (r.get("short_term_investments") or 0)}
        for r in rows if r.get("cash_and_equiv") is not None
    ]
    payload["debt"] = [{"t": r["period_end"], "v": v} for r in rows
                       if (v := fundamental_analytics.total_debt(r)) is not None]

    # Ratios, on TTM figures.
    for name, key_ in (("margin_gross", "gross"), ("margin_operating", "operating"),
                       ("margin_net", "net")):
        payload[name] = _derived_series(ttm, fundamental_analytics.margins, key_)
    for name in ("roe", "roa", "roic", "ros"):
        payload[name] = _derived_series(
            ttm, fundamental_analytics.returns_on_capital, name)

    payload.update(valuation)

    bands = fundamental_analytics.pe_bands(rows, bars)
    if bands:
        payload["pe_price"] = bands["price"]
        for i, level in enumerate(bands["levels"]):
            payload[f"pe_band_{i}"] = bands["bands"][str(level)]
        payload["pe_levels"] = bands["levels"]

    # Annual, strength and intrinsic-value views (section 6c).
    annual = fundamental_analytics.annual_series(rows)
    payload["annual"] = annual_payload(annual)
    if bars:
        latest = fundamental_analytics.ttm(rows)
        today = (fundamental_analytics.multiples(latest, float(bars[-1]["close"]))
                 if latest else None)
        payload["valuation_ranges"] = fundamental_analytics.valuation_ranges(
            valuation, today, bars[-1]["date"])
        payload["roic_wacc"] = (intrinsic_value.roic_wacc_series(
            annual, bars, market_bars) if market_bars else [])
        payload["intrinsic"] = intrinsic_value.model(rows, bars, market_bars)

    return payload


def fundamentals_payload(key: str, rows: "list[dict]", bars: "list[dict]") -> str:
    return json.dumps(fundamentals_payload_dict(key, rows, bars),
                      separators=(",", ":"), default=float)


def _money(v: "float | None") -> str:
    """A financial figure as $1.23B. The unit lives in the helper so a missing
    value renders as '—' rather than '$—'."""
    if v is None:
        return "—"
    sign = "-" if v < 0 else ""
    a = abs(v)
    for unit, size in (("T", 1e12), ("B", 1e9), ("M", 1e6), ("K", 1e3)):
        if a >= size:
            return f"{sign}${a / size:.2f}{unit}"
    return f"{sign}${a:,.2f}"


def _mult(v: "float | None") -> str:
    return "—" if v is None else f"{v:,.1f}×"


# ── 6c. Annual, strength and intrinsic-value views ───────────────────────────
# The GuruFocus-style additions to a Market Data page (docs/PRICE_STORE_DESIGN.md
# §13): annual grouped-bar charts, where each multiple sits in its own history,
# a financial-strength scorecard, and a DCF with its reverse and its
# sensitivity grid.
#
# All of it is static HTML/SVG with every coordinate computed here, for the same
# reason the report hero is: it renders with JS off and cannot disagree with the
# numbers in fundamentals.json. Lightweight Charts has no grouped bars anyway —
# overlapping histograms hide the smaller series behind the larger.

# The broad-market price store a beta is measured against.
MARKET_PROXY = "vti"


def annual_payload(annual: "list[dict]") -> dict:
    """Fiscal-year columns for the annual charts, aligned by index.

    None where a year lacks the figure, so a chart leaves a gap rather than
    drawing a zero-height bar that reads as "nothing".
    """
    fa = fundamental_analytics
    cols: "dict[str, list]" = {"fy": [e["fy"] for e in annual],
                               "period_end": [e["period_end"] for e in annual]}
    for m in ("revenue", "net_income", "ocf", "sbc", "dividends_paid", "buybacks"):
        cols[m] = [e.get(m) for e in annual]
    cols["ebitda"] = [fa.ebitda(e) for e in annual]
    cols["fcf"] = [fa.free_cash_flow(e) for e in annual]
    cols["cash"] = [fa._add(e.get("cash_and_equiv"), e.get("short_term_investments"))
                    for e in annual]
    cols["debt"] = [fa.total_debt(e) for e in annual]
    return cols


def _nice_ticks(lo: float, hi: float, target: int = 5) -> "list[float]":
    """Round axis ticks spanning lo…hi, on a 1 / 2 / 2.5 / 5 × 10ⁿ step."""
    raw = (hi - lo) / (target - 1)
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    start = math.floor(lo / step) * step
    count = round((math.ceil(hi / step) * step - start) / step)
    return [round(start + i * step, 9) for i in range(count + 1)]


def _tick_label(v: float, fmt: str) -> str:
    """Axis text: $30B / -$5B / 20%. Shorter than _money(), which is for values."""
    if fmt == "percent":
        return f"{v:g}%"
    sign, a = ("-" if v < 0 else ""), abs(v)
    for unit, size in (("T", 1e12), ("B", 1e9), ("M", 1e6), ("K", 1e3)):
        if a >= size:
            return f"{sign}${round(a / size, 2):g}{unit}"
    return f"{sign}${a:g}"


def _value_label(v: float, fmt: str) -> str:
    return f"{v:.1f}%" if fmt == "percent" else _money(v)


def annual_bars_svg(cats: "list[str]", series: "list[tuple]",
                    line: "tuple | None" = None, fmt: str = "money") -> str:
    """Grouped bars, one group per fiscal year, as an inline SVG.

    ``series`` is ``[(label, colour, values)]`` with values aligned to ``cats``;
    ``line`` is one more such tuple drawn as a polyline over the bars on the
    same axis (ROIC − WACC). The y axis always includes zero, so a loss hangs
    below the baseline instead of being clipped. Returns '' when there is
    nothing to draw. Every bar carries a <title> with its exact value.
    """
    values = [v for _, _, vs in series for v in vs if v is not None]
    if line:
        values += [v for v in line[2] if v is not None]
    if not cats or not values:
        return ""
    lo, hi = min(0.0, min(values)), max(0.0, max(values))
    if hi == lo:
        return ""
    ticks = _nice_ticks(lo, hi)
    bottom, top = ticks[0], ticks[-1]
    W, H, L, R, T, B = 600, 260, 70, 12, 12, 30

    def y(v: float) -> float:
        return T + (top - v) / (top - bottom) * (H - T - B)

    gw = (W - L - R) / len(cats)
    bw = gw * 0.8 / len(series)
    y0 = y(0.0)
    out = [f'<svg class="fbars__svg" viewBox="0 0 {W} {H}" '
           f'preserveAspectRatio="xMidYMid meet" aria-hidden="true">']
    for tk in ticks:
        out.append(f'<line class="fbars__grid{" is-zero" if tk == 0 else ""}" '
                   f'x1="{L}" x2="{W - R}" y1="{y(tk):.1f}" y2="{y(tk):.1f}"/>')
        out.append(f'<text class="fbars__tick" x="{L - 6}" y="{y(tk) + 4:.1f}" '
                   f'text-anchor="end">{_esc(_tick_label(tk, fmt))}</text>')
    for i, cat in enumerate(cats):
        for j, (label, colour, vs) in enumerate(series):
            v = vs[i]
            if v is None:
                continue
            x = L + i * gw + gw * 0.1 + j * bw
            yv = y(v)
            out.append(
                f'<rect class="fs-{colour}" x="{x:.1f}" y="{min(yv, y0):.1f}" '
                f'width="{bw * 0.86:.1f}" height="{max(abs(yv - y0), 0.6):.1f}">'
                f'<title>{_esc(cat)} · {_esc(label)}: {_esc(_value_label(v, fmt))}'
                f'</title></rect>')
        out.append(f'<text class="fbars__cat" x="{L + i * gw + gw / 2:.1f}" '
                   f'y="{H - 8}" text-anchor="middle">{_esc(cat)}</text>')
    if line:
        label, colour, vs = line
        pts = [(L + i * gw + gw / 2, y(v), v, cats[i])
               for i, v in enumerate(vs) if v is not None]
        if len(pts) > 1:
            out.append(f'<polyline class="fl-{colour}" points="'
                       + " ".join(f"{x:.1f},{yy:.1f}" for x, yy, _, _ in pts)
                       + '"/>')
        for x, yy, v, cat in pts:
            out.append(f'<circle class="fl-{colour}" cx="{x:.1f}" cy="{yy:.1f}" r="3.2">'
                       f'<title>{_esc(cat)} · {_esc(label)}: '
                       f'{_esc(_value_label(v, fmt))}</title></circle>')
    out.append("</svg>")
    return "".join(out)


def annual_chart(*, title: str, note: str, cats: "list[str]",
                 series: "list[tuple]", line: "tuple | None" = None,
                 fmt: str = "money", ylabel: str = "", xlabel: str = "") -> str:
    """One annual grouped-bar card, framed like a price-charts.js card.

    A single line of raw HTML: Markdown ends a raw block at the first blank
    line, and the card sits inside an indented content tab. Series that are
    empty for every year (a company that never paid a dividend) are dropped
    from both the bars and the legend.
    """
    series = [s for s in series if any(v is not None for v in s[2])]
    if line and not any(v is not None for v in line[2]):
        line = None
    svg = annual_bars_svg(cats, series, line, fmt) if series else ""
    if not svg:
        return ""
    keys = "".join(f'<span class="pchart__key"><i class="fs-{c}"></i>{_esc(lbl)}</span>'
                   for lbl, c, _ in series)
    if line:
        keys += (f'<span class="pchart__key"><i class="fs-{line[1]} is-line"></i>'
                 f'{_esc(line[0])}</span>')
    span = f"{cats[0]} – {cats[-1]}"
    return (
        f'<div class="pchart fbars" role="figure" aria-label="{_esc(title)}">'
        f'<div class="pchart__head"><span class="pchart__title">{_esc(title)}</span>'
        f'<span class="pchart__legend">{keys}</span></div>'
        f'<p class="pchart__note">{_esc(note)}</p>'
        f'<div class="pchart__plot">'
        f'<span class="pchart__ylab pchart__ylab--left">{_esc(ylabel)}</span>'
        f'<div class="fbars__scroll">{svg}</div></div>'
        f'<div class="pchart__foot"><span class="pchart__xlab">{_esc(xlabel)}</span>'
        f'<span class="pchart__span">{_esc(span)}</span></div></div>'
    )


def annual_block(payload: dict, lang: str) -> "list[str]":
    """GuruFocus's Financials grid: five annual charts, two to a row."""
    a = payload.get("annual") or {}
    if not a.get("fy"):
        return []
    # Two-digit years: at half the content width a four-digit label per group
    # collides with its neighbours.
    cats = [f"FY{fy % 100:02d}" for fy in a["fy"]]
    usd, fy_axis = t(lang, "ax_usd"), t(lang, "ax_fiscal_year")

    def L(key: str) -> str:  # keeps each series tuple on one line
        return t(lang, key)

    cards = [
        annual_chart(title=L("fa_rev"), note=L("fa_rev_note"), cats=cats,
                     series=[(L("l_revenue"), "blue", a["revenue"]),
                             (L("l_ebitda"), "amber", a["ebitda"]),
                             (L("l_net_income"), "green", a["net_income"])],
                     ylabel=usd, xlabel=fy_axis),
        annual_chart(title=L("fa_cash_debt"), note=L("fa_cash_debt_note"),
                     cats=cats,
                     series=[(L("l_cash"), "green", a["cash"]),
                             (L("l_debt"), "red", a["debt"])],
                     ylabel=usd, xlabel=fy_axis),
        annual_chart(title=L("fa_cash_flow"), note=L("fa_cash_flow_note"),
                     cats=cats,
                     series=[(L("l_ocf"), "amber", a["ocf"]),
                             (L("l_fcf"), "blue", a["fcf"]),
                             (L("l_net_income"), "green", a["net_income"]),
                             (L("l_dividends"), "violet", a["dividends_paid"]),
                             (L("l_sbc"), "pink", a["sbc"])],
                     ylabel=usd, xlabel=fy_axis),
        annual_chart(title=L("fa_payout"), note=L("fa_payout_note"), cats=cats,
                     series=[(L("l_fcf"), "blue", a["fcf"]),
                             (L("l_dividends"), "violet", a["dividends_paid"]),
                             (L("l_buybacks"), "teal", a["buybacks"])],
                     ylabel=usd, xlabel=fy_axis),
    ]
    rw = payload.get("roic_wacc") or []
    if rw:
        cards.append(annual_chart(
            title=L("fa_roic"), note=L("fa_roic_note"),
            cats=[f"FY{p['fy'] % 100:02d}" for p in rw],
            series=[(L("l_roic"), "green", [p["roic"] for p in rw]),
                    (L("l_wacc"), "red", [p["wacc"] for p in rw])],
            line=(L("l_spread"), "ink", [p["spread"] for p in rw]),
            fmt="percent", ylabel=t(lang, "ax_pct_plain"), xlabel=fy_axis))
    cards = [c for c in cards if c]
    if not cards:
        return []
    return [f"### {L('f_annual')}", "", L("f_annual_desc"), "",
            '<div class="fgrid">' + "".join(cards) + "</div>", ""]


# ── where each multiple sits in its own history ─────────────────────────────
VALUATION_LABELS = (("pe", "P/E"), ("ps", "P/S"), ("pb", "P/B"),
                    ("ev_sales", "EV/Sales"), ("ev_ebitda", "EV/EBITDA"))


def valuation_range_block(ranges: dict, lang: str) -> "list[str]":
    """One rail per multiple: its historical min…max, the median as a tick and
    today's multiple as a dot — GuruFocus's valuation-rank bars.

    A current multiple outside its own history (dearer than ever) is pinned to
    the end of the rail and flagged, rather than stretching the rail so every
    other mark collapses into one end of it.
    """
    rows = []
    for key, label in VALUATION_LABELS:
        r = (ranges or {}).get(key)
        if not r:
            continue
        lo, hi = r["min"], r["max"]
        span = (hi - lo) or 1.0

        def at(v: float) -> float:
            return max(0.0, min(100.0, (v - lo) / span * 100.0))

        rank = r["rank"]
        tone = "is-cheap" if rank <= 30 else "is-dear" if rank >= 70 else ""
        out = " is-out" if not lo <= r["current"] <= hi else ""
        rows.append(
            f'<div class="vrange__row">'
            f'<span class="vrange__name">{label}</span>'
            f'<span class="vrange__track">'
            f'<span class="vrange__fill" style="width:{at(r["current"]):.1f}%"></span>'
            f'<span class="vrange__med" style="left:{at(r["median"]):.1f}%" '
            f'title="{_esc(t(lang, "vr_median"))} {_mult(r["median"])}"></span>'
            f'<span class="vrange__now{out}" style="left:{at(r["current"]):.1f}%"></span>'
            f'</span>'
            f'<span class="vrange__val"><b>{_mult(r["current"])}</b> '
            f'<i class="{tone}">{_esc(t(lang, "vr_rank").format(n=rank))}</i></span>'
            f'<span class="vrange__ends">{_mult(lo)} – {_mult(hi)} · '
            f'{_esc(t(lang, "vr_median"))} {_mult(r["median"])}</span>'
            f'</div>')
    if not rows:
        return []
    return [f"### {t(lang, 'vr_title')}", "", t(lang, "vr_desc"), "",
            '<div class="vrange">' + "".join(rows) + "</div>", ""]


# ── financial strength ───────────────────────────────────────────────────────
STRENGTH_KEYS = ("cash_to_debt", "equity_to_asset", "debt_to_equity",
                 "debt_to_ebitda", "interest_coverage", "current_ratio",
                 "altman_z", "piotroski")
DEBT_RATIOS = ("cash_to_debt", "debt_to_equity", "debt_to_ebitda")


def strength_block(fstats: dict, lang: str) -> "list[str]":
    """The Financial Strength scorecard: eight ratios, each with its value,
    a strong / fair / weak tone (fundamental_analytics.STRENGTH_ZONES) and one
    line on what it measures, then the Piotroski tests behind the F-score."""
    fa = fundamental_analytics
    s = dict(fstats.get("strength_ttm") or {})
    s["altman_z"] = fstats.get("altman_z")
    pio = fstats.get("piotroski")
    if not any(v is not None for v in s.values()) and not pio:
        return []
    no_debt = not s.get("debt")

    items = []
    for key in STRENGTH_KEYS:
        value, tone_value = s.get(key), s.get(key)
        if key == "piotroski":
            if not pio or not pio["tested"]:
                value = tone_value = None
                shown = "—"
            else:
                tone_value = pio["score"] / pio["tested"]
                shown = f'{pio["score"]} / {pio["tested"]}'
        elif key in DEBT_RATIOS and no_debt:
            shown, tone_value = t(lang, "fs_no_debt"), None
        elif value is None:
            shown = "—"
        elif key == "interest_coverage":
            shown = _mult(value)
        else:
            shown = _num(value)
        tone = fa.strength_tone(key, tone_value)
        if key in DEBT_RATIOS and no_debt:
            tone = "good"
        items.append(
            f'<div class="fscore__item{f" is-{tone}" if tone else ""}">'
            f'<span class="fscore__name">{_esc(t(lang, f"fs_{key}"))}</span>'
            f'<b class="fscore__val">{_esc(shown)}</b>'
            f'<span class="fscore__tone">{_esc(t(lang, f"tone_{tone}")) if tone else ""}</span>'
            f'<span class="fscore__note">{_esc(t(lang, f"fs_{key}_note"))}</span>'
            f'</div>')
    body = [f"### {t(lang, 'f_strength')}", "", t(lang, "f_strength_desc"), "",
            '<div class="fscore">' + "".join(items) + "</div>", ""]

    if pio:
        mark = {True: "✅", False: "❌", None: "—"}
        body += [f'??? note "{t(lang, "pio_title")}"', "",
                 f"    | {t(lang, 'pio_test')} | {t(lang, 'pio_result')} |",
                 "    |---|---|"]
        body += [f"    | {t(lang, f'pio_{k}')} | {mark[pio['tests'].get(k)]} |"
                 for k in fa.PIOTROSKI_TESTS]
        body.append("")
    return body


# ── intrinsic value ──────────────────────────────────────────────────────────
GAUGE_ZONES = ((0.0, 0.7, "sig_under"), (0.7, 1.0, "under"),
               (1.0, 1.3, "over"), (1.3, 2.0, "sig_over"))


def dcf_gauge(price: float, fair: float, lang: str) -> str:
    """Half-dial of price ÷ fair value, 0 → 2, with the needle on today.

    The four bands are intrinsic_value.VERDICT_BANDS. A ratio past 2× pins the
    needle to the right-hand stop; the figure itself is printed under the dial.
    """
    cx, cy, ro, ri = 120.0, 112.0, 100.0, 70.0

    def xy(v: float, r: float) -> "tuple[float, float]":
        a = math.pi * (1 - v / 2.0)
        return cx + r * math.cos(a), cy - r * math.sin(a)

    def pt(v: float, r: float) -> str:
        return "{:.1f},{:.1f}".format(*xy(v, r))

    arcs = "".join(
        f'<path class="gz-{key}" d="M{pt(a, ro)} A{ro:g},{ro:g} 0 0 1 {pt(b, ro)} '
        f'L{pt(b, ri)} A{ri:g},{ri:g} 0 0 0 {pt(a, ri)} Z"/>'
        for a, b, key in GAUGE_ZONES)
    ratio = price / fair
    nx, ny = xy(max(0.0, min(2.0, ratio)), ro - 6)
    return (
        f'<svg class="dcf__gauge" viewBox="0 0 240 132" role="img" '
        f'aria-label="{_esc(t(lang, "iv_ratio").format(r=ratio))}">{arcs}'
        f'<line class="dcf__needle" x1="{cx:g}" y1="{cy:g}" '
        f'x2="{nx:.1f}" y2="{ny:.1f}"/>'
        f'<circle class="dcf__hub" cx="{cx:g}" cy="{cy:g}" r="5"/>'
        f'<text class="dcf__glabel" x="14" y="128">{_esc(t(lang, "iv_gauge_under"))}</text>'
        f'<text class="dcf__glabel" x="226" y="128" text-anchor="end">'
        f'{_esc(t(lang, "iv_gauge_over"))}</text></svg>')


def dcf_card(m: dict, lang: str) -> str:
    """Fair value, price, margin of safety and the dial, as one raw-HTML line."""
    b = m["bases"][m["primary"]]
    fair, price, mos = b["fair_value"], m["price"], b["margin_of_safety"]
    tone = "is-up" if mos >= 0 else "is-down"
    return (
        '<div class="dcf">'
        '<div class="dcf__nums">'
        f'<div class="dcf__fig is-fair"><span>{_esc(t(lang, "iv_fair_value"))}</span>'
        f'<b>{_fmt_money(fair)}</b>'
        f'<small>{_esc(t(lang, "iv_basis_" + m["primary"]))}</small></div>'
        f'<div class="dcf__fig"><span>{_esc(t(lang, "iv_price"))}</span>'
        f'<b>{_fmt_money(price)}</b><small>{_esc(m["price_date"])}</small></div>'
        f'<div class="dcf__fig {tone}"><span>{_esc(t(lang, "iv_mos"))}</span>'
        f'<b>{mos:+.1f}%</b>'
        f'<small>{_esc(t(lang, "iv_ratio").format(r=price / fair))}</small></div>'
        f'<span class="dcf__verdict is-{b["verdict"]}">'
        f'{_esc(t(lang, "iv_verdict_" + b["verdict"]))}</span>'
        '</div>'
        f'{dcf_gauge(price, fair, lang)}'
        '</div>'
    )


def _rate(v: "float | None", digits: int = 1) -> str:
    """A fraction as a percentage: 0.194 → 19.4%."""
    return "—" if v is None else f"{v * 100:.{digits}f}%"


def _growth_source(g: dict, lang: str) -> str:
    if g.get("metric") is None:
        return t(lang, "iv_growth_none")
    src = t(lang, "iv_growth_src").format(
        years=g["years"], metric=t(lang, f"ps_{g['metric']}"))
    if g["raw"] is not None and abs(g["raw"] - g["rate"]) > 1e-9:
        src += " — " + t(lang, "iv_growth_clamped").format(raw=_rate(g["raw"]))
    return src


def _intrinsic_tab(payload: dict, fstats: "dict | None", lang: str) -> "list[str]":
    """DCF, reverse DCF, sensitivity, per-share growth and WACC — GuruFocus's
    DCF page, with every assumption printed next to what it produced."""
    m = payload.get("intrinsic")
    if not m:
        return [t(lang, "iv_unavailable"), ""]
    a, g = m["assumptions"], m["growth"]
    body = [f"### {t(lang, 'iv_dcf')}", "", t(lang, "iv_dcf_desc"), ""]

    primary = m["primary"]
    if primary:
        b = m["bases"][primary]
        body += [
            dcf_card(m, lang), "",
            f"| {t(lang, 'iv_input')} | {t(lang, 'iv_value')} |",
            "|---|---|",
            f"| {t(lang, 'iv_basis')} | {t(lang, 'iv_basis_' + primary)}: "
            f"**{_fmt_money(b['base'])}** |",
            f"| {t(lang, 'iv_discount')} | {_rate(a['discount_rate'])} |",
            f"| {t(lang, 'iv_growth_stage')} | "
            f"{t(lang, 'iv_stage').format(years=a['growth_years'], rate=_rate(g['rate']))}"
            f" ({_growth_source(g, lang)}) |",
            f"| {t(lang, 'iv_terminal_stage')} | "
            f"{t(lang, 'iv_stage').format(years=a['terminal_years'], rate=_rate(a['terminal_growth']))} |",
            f"| {t(lang, 'iv_growth_value')} | {_fmt_money(b['growth_value'])} |",
            f"| {t(lang, 'iv_terminal_value')} | {_fmt_money(b['terminal_value'])} |",
            f"| **{t(lang, 'iv_fair_value')}** | **{_fmt_money(b['fair_value'])}** |",
            "",
        ]
    else:
        body += [f'!!! info "{t(lang, "iv_no_base_title")}"', "",
                 f"    {t(lang, 'iv_negative_base')}", ""]

    # Both bases side by side, with what today's price implies for each.
    per = m["per_share"]["rows"]
    body += [f"### {t(lang, 'iv_reverse')}", "", t(lang, "iv_reverse_desc"), "",
             f"| {t(lang, 'iv_basis')} | {t(lang, 'iv_base')} | "
             f"{t(lang, 'iv_fair_value')} | {t(lang, 'iv_mos')} | "
             f"{t(lang, 'iv_implied')} | {t(lang, 'iv_hist')} 5Y | "
             f"{t(lang, 'iv_hist')} 3Y |",
             "|---|---|---|---|---|---|---|"]
    for basis in ("eps", "fcf"):
        b = m["bases"][basis]
        hist = per["eps" if basis == "eps" else "fcf"]["cagr"]
        implied = b["implied_growth"]
        implied_txt = ("—" if b["base"] is None or b["base"] <= 0
                       else f"**{_rate(implied)}**" if implied is not None
                       else t(lang, "iv_beyond"))
        body.append(
            f"| {t(lang, 'iv_basis_' + basis)} | "
            f"{'—' if b['base'] is None else _fmt_money(b['base'])} | "
            f"{'—' if b['fair_value'] is None else _fmt_money(b['fair_value'])} | "
            f"{_pct_cell(b['margin_of_safety'], 1)} | {implied_txt} | "
            f"{_pct_cell(None if hist[5] is None else hist[5] * 100, 1)} | "
            f"{_pct_cell(None if hist[3] is None else hist[3] * 100, 1)} |")
    body.append("")

    sens = m.get("sensitivity")
    if sens:
        price = m["price"]
        body += [f"### {t(lang, 'iv_sens')}", "",
                 t(lang, "iv_sens_desc").format(price=_fmt_money(price)), "",
                 f"| {t(lang, 'iv_sens_corner')} | "
                 + " | ".join(_rate(gr) for gr in sens["growth_rates"]) + " |",
                 "|---|" + "---|" * len(sens["growth_rates"])]
        for d, row in zip(sens["discount_rates"], sens["values"]):
            cells = []
            for gr, v in zip(sens["growth_rates"], row):
                cls = "pos" if v >= price else "neg"
                txt = f'<span class="{cls}">{_fmt_money(v)}</span>'
                # growth_rates are rounded to 4 dp; the base-case rate is not.
                if (abs(d - a["discount_rate"]) < 1e-9
                        and abs(gr - round(g["rate"], 4)) < 1e-9):
                    txt = f"**{txt}**"
                cells.append(txt)
            body.append(f"| **{_rate(d)}** | " + " | ".join(cells) + " |")
        body.append("")

    # Per-share data, GuruFocus's right-hand panel.
    ps = m["per_share"]
    fys = ps["fiscal_years"]
    body += [f"### {t(lang, 'iv_per_share')}", "", t(lang, "iv_per_share_desc"), "",
             f"| {t(lang, 'p_metric')} | 5Y | 3Y | 1Y | "
             + " | ".join(f"FY{fy}" for fy in fys) + f" | {t(lang, 'f_ttm')} |",
             "|---|---|---|---|" + "---|" * len(fys) + "---|"]
    for metric in intrinsic_value.PER_SHARE + ("price",):
        r = ps["rows"][metric]
        if all(v is None for _, v in r["years"]) and r["ttm"] is None:
            continue
        growth = [_pct_cell(None if r["cagr"][n] is None else r["cagr"][n] * 100, 1)
                  for n in intrinsic_value.GROWTH_WINDOWS]
        values = [_num(v) for _, v in r["years"]]
        body.append(f"| {t(lang, f'ps_{metric}')} | " + " | ".join(growth) + " | "
                    + " | ".join(values) + f" | {_num(r['ttm'])} |")
    body.append("")

    w = m.get("wacc")
    if w:
        roic = ((fstats or {}).get("returns_ttm") or {}).get("roic")
        body += [f"### {t(lang, 'iv_wacc')}", "", t(lang, "iv_wacc_desc").format(
                     proxy=MARKET_PROXY.upper()), "",
                 f"| {t(lang, 'iv_input')} | {t(lang, 'iv_value')} |", "|---|---|",
                 f"| {t(lang, 'w_rf')} | {_rate(w['risk_free'], 2)} |",
                 f"| {t(lang, 'w_beta')} | {w['beta']:.2f} |",
                 f"| {t(lang, 'w_erp')} | {_rate(w['erp'], 2)} |",
                 f"| {t(lang, 'w_ke')} | {_rate(w['cost_equity'], 2)} |",
                 f"| {t(lang, 'w_kd')} | {_rate(w['cost_debt'], 2)} |",
                 f"| {t(lang, 'w_tax')} | {_rate(w['tax_rate'], 1)} |",
                 f"| {t(lang, 'w_weights')} | {_rate(w['weight_equity'], 1)} / "
                 f"{_rate(w['weight_debt'], 1)} |",
                 f"| **WACC** | **{_rate(w['wacc'], 2)}** |", ""]
        if roic is not None:
            key = "w_roic_above" if roic >= w["wacc"] * 100 else "w_roic_below"
            body += [t(lang, key).format(roic=_pct_plain(roic, 1),
                                         wacc=_rate(w["wacc"])), ""]

    body += _disclaimer_block(lang, "iv_disclaimer")
    return body


# ── 6b. docs/data → the merged Market Data section ───────────────────────────
# Price Data and Financials used to be two sections describing the same company
# from two angles: two nav tabs, two overview tables, two pages per ticker, and
# a cross-link between them that readers had to bounce along. They are one
# section now — one page per ticker, tabbed, reading from both committed stores.
#
# The old URLs still resolve: build_legacy_redirects() leaves a stub at each of
# /prices/<ticker>/ and /fundamentals/<ticker>/ pointing at the merged page.
#
# Every number is still derived at build time by price_analytics.py and
# fundamental_analytics.py, so the page and the downloads can never disagree,
# and the arithmetic stays covered by tests/test_price_analytics.py and
# tests/test_fundamental_analytics.py.

MD_DIR = "data"          # docs/<MD_DIR>/ — the merged section's directory
LEGACY_DIRS = ("prices", "fundamentals")


def market_data_keys() -> "list[str]":
    """Every ticker the merged section publishes: one with a usable price store,
    a usable fundamentals store, or both.

    Sampling happens here and nowhere else, so a sample build covers the same
    names in both halves of a page. Drawing the price and fundamentals samples
    separately — which is what the two sections used to do — could pick two
    different sets of tickers and leave a page half-built.

    Stores that parse to nothing are dropped: a ticker added to data/prices/
    before the first update_prices.py run leaves a header-only CSV behind, and
    listing it would publish a page with no chart on it.
    """
    keys = sorted({k for k in price_keys() if store_bars(k)}
                  | {k for k in fundamental_keys() if fundamental_rows(k)})
    return [p.name for p in _sample_dirs([Path(k) for k in keys])]


def _tab(title: str, body: "list[str]") -> "list[str]":
    """One Material content tab (pymdownx.tabbed, alternate_style).

    Body lines are indented four spaces to become the tab's content; blank lines
    are left genuinely blank, because an indented blank line inside a tab reads
    as a code block to Python-Markdown.
    """
    out = [f'=== "{title}"', ""]
    out += [("    " + line) if line.strip() else "" for line in body]
    out.append("")
    return out


def glossary_block(lang: str) -> "list[str]":
    """The 'what does P/E even mean' table, as a collapsed details block.

    Every chart card carries its own one-line explainer; this is the same
    material gathered in one place for a reader who wants the whole vocabulary
    rather than the one term in front of them.
    """
    rows = (LANG_TEXT.get(lang, LANG_TEXT["en"]).get("g_rows")
            or LANG_TEXT["en"]["g_rows"])
    out = [f'??? info "{t(lang, "g_title")}"',
           "",
           f"    {t(lang, 'g_intro')}",
           "",
           f"    | {t(lang, 'g_term')} | {t(lang, 'g_means')} |",
           "    |---|---|"]
    out += [f"    | **{term}** | {desc} |" for term, desc in rows]
    out.append("")
    return out


def _avg(points: "list[dict] | None") -> "float | None":
    """The dashed reference line a valuation chart draws against itself."""
    return price_analytics.series_average(points or [])


def _disclaimer_block(lang: str, key: str) -> "list[str]":
    return [f'!!! warning "{t(lang, "disclaimer")}"', "", f"    {t(lang, key)}", ""]


# ── the five tabs ────────────────────────────────────────────────────────────
def _overview_tab(key: str, stats: "dict | None", fstats: "dict | None",
                  lang: str) -> "list[str]":
    """Candles, headline returns and the trailing-twelve-month figures — what a
    reader wants before deciding which of the other tabs to open."""
    body: "list[str]" = []
    chart = kline_block(key, src="prices.json", ma=PRICE_PAGE_MA,
                        ranges=PRICE_PAGE_RANGES)
    if chart:
        body += [chart, ""]

    if stats:
        ret = stats["returns"]
        body += [
            f"### {t(lang, 'p_returns')}",
            "",
            "| 1D | 1W | 1M | 3M | 6M | YTD | 1Y | 3Y | 5Y |",
            "|---|---|---|---|---|---|---|---|---|",
            "| " + " | ".join([
                _pct_cell(ret["1d"]), _pct_cell(ret["1w"]), _pct_cell(ret["1m"]),
                _pct_cell(ret["3m"]), _pct_cell(ret["6m"]), _pct_cell(stats["ytd"]),
                _pct_cell(ret["1y"]), _pct_cell(ret["3y"]), _pct_cell(ret["5y"]),
            ]) + " |",
            "",
            f"### {t(lang, 'p_key_stats')}",
            "",
            f"| {t(lang, 'p_metric')} | {t(lang, 'p_value')} |",
            "|---|---|",
            f"| {t(lang, 'p_last_close')} | **{_num(stats['last_close'])}** "
            f"({stats['last_date']}) |",
            f"| {t(lang, 'p_52w_high')} | {_num(stats['high_52w'])} |",
            f"| {t(lang, 'p_52w_low')} | {_num(stats['low_52w'])} |",
            f"| {t(lang, 'p_from_high')} | {_pct_cell(stats['from_52w_high'])} |",
            f"| {t(lang, 'p_range_pos')} | {_pct_plain(stats['range_position'], 0)} |",
            f"| {t(lang, 'p_ath')} | {_num(stats['all_time_high'])} |",
            f"| {t(lang, 'p_max_dd')} | {_pct_cell(stats['max_drawdown'])} "
            f"({stats['max_drawdown_date']}) |",
            f"| {t(lang, 'p_vol_1y')} | {_pct_plain(stats['volatility_1y'])} |",
            f"| {t(lang, 'p_cagr')} | {_pct_cell(stats['cagr'])} |",
            f"| {t(lang, 'p_avg_vol')} | {_compact_volume(stats['avg_volume_30d'])} |",
            "",
        ]

    if fstats:
        margins = fstats.get("margins_ttm") or {}
        returns = fstats.get("returns_ttm") or {}
        mult = fstats.get("multiples_ttm") or {}
        body += [
            f"### {t(lang, 'f_key_figures')}",
            "",
            f"| {t(lang, 'p_metric')} | {t(lang, 'f_latest_quarter')} "
            f"| {t(lang, 'f_ttm')} |",
            "|---|---|---|",
            f"| {t(lang, 'f_revenue')} | {_money(fstats.get('revenue_q'))} "
            f"| **{_money(fstats.get('revenue_ttm'))}** |",
            f"| {t(lang, 'f_net_income')} | {_money(fstats.get('net_income_q'))} "
            f"| {_money(fstats.get('net_income_ttm'))} |",
            f"| {t(lang, 'f_eps_diluted')} | — | {_num(fstats.get('eps_ttm'))} |",
            f"| {t(lang, 'f_fcf')} | — | {_money(fstats.get('fcf_ttm'))} |",
            f"| {t(lang, 'f_row_gross_margin')} | — "
            f"| {_pct_plain(margins.get('gross'))} |",
            f"| {t(lang, 'f_row_operating_margin')} | — "
            f"| {_pct_plain(margins.get('operating'))} |",
            f"| {t(lang, 'f_row_net_margin')} | — "
            f"| {_pct_plain(margins.get('net'))} |",
            f"| ROE | — | {_pct_plain(returns.get('roe'))} |",
            f"| {t(lang, 'f_pe')} | — | {_mult(mult.get('pe'))} |",
            "",
            t(lang, "f_quarterly_note"),
            "",
        ]
    elif stats:
        body += [t(lang, "md_price_only"), ""]
    if not stats:
        body += [t(lang, "md_price_missing"), ""]

    return body


def _price_tab(bars: "list[dict]", analytics: dict, lang: str) -> "list[str]":
    """The three charts you cannot draw from candles alone, plus seasonality."""
    src = "analytics.json"
    body = [
        f"### {t(lang, 'p_drawdown')}",
        "",
        pchart_block(src=src, series="drawdown", kind="area",
                     title=t(lang, "p_drawdown"), color="red",
                     note=t(lang, "p_drawdown_note"),
                     ylabel=t(lang, "ax_drawdown"), xlabel=t(lang, "ax_session")),
        "",
        f"### {t(lang, 'p_volatility')}",
        "",
        pchart_block(src=src, series="volatility", kind="line",
                     title=t(lang, "p_volatility"), color="amber",
                     note=t(lang, "p_volatility_note").format(
                         window=price_analytics.VOL_WINDOW),
                     ylabel=t(lang, "ax_annualised"),
                     xlabel=t(lang, "ax_session"),
                     ref=_avg(analytics.get("volatility")),
                     ref_label=t(lang, "g_avg")),
        "",
        f"### {t(lang, 'p_distribution')}",
        "",
        pchart_block(src=src, series="histogram", kind="histogram",
                     title=t(lang, "p_distribution"), color="blue",
                     note=t(lang, "p_distribution_note"),
                     ylabel=t(lang, "ax_sessions"),
                     xlabel=t(lang, "ax_return_bucket")),
        "",
        f"### {t(lang, 'p_monthly')}",
        "",
        t(lang, "p_monthly_desc"),
        "",
    ]
    body += monthly_heatmap(bars, lang)
    return body


def _financials_tab(payload: dict, fstats: dict, lang: str) -> "list[str]":
    """Annual overview, statements, profitability and financial strength. Every
    card names its axes and says in one line what it is showing, so the page
    reads without prior vocabulary."""
    src = "fundamentals.json"
    quarter, usd, pct = (t(lang, "ax_quarter"), t(lang, "ax_usd"),
                         t(lang, "ax_pct"))
    growth = t(lang, "ax_growth")

    def money_and_growth(series, title, note, colors):
        return pchart_block(
            src=src, series=series, kind="bars+line", title=title, color=colors,
            labels=f"{title},{t(lang, 'f_yoy')}", fmt="money", unit="",
            fmt2="percent", note=note, ylabel=usd, ylabel2=growth,
            xlabel=quarter)

    return annual_block(payload, lang) + [
        f"### {t(lang, 'f_statements')}",
        "",
        money_and_growth("revenue,revenue_yoy", t(lang, "f_revenue"),
                         t(lang, "f_revenue_note"), "green,blue"),
        "",
        money_and_growth("operating_income,operating_income_yoy",
                         t(lang, "f_operating_income"),
                         t(lang, "f_operating_income_note"), "amber,blue"),
        "",
        money_and_growth("net_income,net_income_yoy", t(lang, "f_net_income"),
                         t(lang, "f_net_income_note"), "blue,amber"),
        "",
        pchart_block(src=src, series="eps_diluted,eps_diluted_yoy",
                     kind="bars+line", title=t(lang, "f_eps_diluted"),
                     color="amber,blue",
                     labels=f"{t(lang, 'f_eps_diluted')},{t(lang, 'f_yoy')}",
                     fmt="plain", unit="", fmt2="percent",
                     note=t(lang, "f_eps_note"),
                     ylabel=t(lang, "ax_usd_share"), ylabel2=growth,
                     xlabel=quarter),
        "",
        # Smallest series first: the JS draws a stack largest-first so the
        # component paints over the cumulative total rather than under it.
        pchart_block(src=src, series="opex_rnd,opex_total", kind="stacked",
                     title=t(lang, "f_opex"), color="amber,blue",
                     labels=f"{t(lang, 'f_rnd')},{t(lang, 'f_opex')}",
                     fmt="money", unit="", note=t(lang, "f_opex_note"),
                     ylabel=usd, xlabel=quarter),
        "",
        pchart_block(src=src, series="ocf,fcf", kind="multiline",
                     title=t(lang, "f_cash_flow"), color="green,blue",
                     labels=f"{t(lang, 'f_ocf')},{t(lang, 'f_fcf')}",
                     fmt="money", unit="", note=t(lang, "f_cash_flow_note"),
                     ylabel=usd, xlabel=quarter),
        "",
        pchart_block(src=src, series="cash,debt", kind="multiline",
                     title=t(lang, "f_cash_debt"), color="blue,red",
                     labels=f"{t(lang, 'f_cash')},{t(lang, 'f_debt')}",
                     fmt="money", unit="", note=t(lang, "f_cash_debt_note"),
                     ylabel=usd, xlabel=quarter),
        "",
        f"### {t(lang, 'f_profitability')}",
        "",
        pchart_block(src=src, series="margin_gross,margin_operating,margin_net",
                     kind="multiline", title=t(lang, "f_margins"),
                     color="blue,amber,green",
                     labels=f"{t(lang, 'f_gross_margin')},"
                            f"{t(lang, 'f_operating_margin')},"
                            f"{t(lang, 'f_net_margin')}",
                     note=t(lang, "f_margins_note"), ylabel=pct,
                     xlabel=quarter),
        "",
        pchart_block(src=src, series="roe,roa,roic", kind="multiline",
                     title=t(lang, "f_returns"), color="blue,amber,green",
                     labels="ROE,ROA,ROIC", note=t(lang, "f_returns_note"),
                     ylabel=t(lang, "ax_pct_plain"), xlabel=quarter),
        "",
        pchart_block(src=src, series="ros", kind="area", title=t(lang, "f_ros"),
                     color="green", note=t(lang, "f_ros_note"),
                     ylabel=pct, xlabel=quarter),
        "",
    ] + strength_block(fstats, lang)


def _valuation_tab(payload: dict, lang: str) -> "list[str]":
    """The multiples, each drawn against its own historical average.

    A P/E of 32x reads differently against a 26x ten-year average than against a
    40x one, so every multiple carries that average as a dashed line. The number
    is computed in Python (price_analytics.series_average) like everything else.
    """
    src = "fundamentals.json"
    quarter = t(lang, "ax_quarter")
    mult_axis = t(lang, "ax_multiple")
    avg = t(lang, "g_avg")

    def multiple(series, title, note, color):
        return pchart_block(src=src, series=series, kind="area", title=title,
                            color=color, unit="×", note=note,
                            ylabel=mult_axis, xlabel=quarter,
                            ref=_avg(payload.get(series)), ref_label=avg)

    body = valuation_range_block(payload.get("valuation_ranges") or {}, lang) + [
        f"### {t(lang, 'f_valuation')}",
        "",
        multiple("pe", t(lang, "f_pe"), t(lang, "f_pe_note"), "blue"),
        "",
        multiple("ps", t(lang, "f_ps"), t(lang, "f_ps_note"), "green"),
        "",
        multiple("pb", t(lang, "f_pb"), t(lang, "f_pb_note"), "amber"),
        "",
        multiple("ev_sales", t(lang, "f_ev_sales"),
                 t(lang, "f_ev_sales_note"), "blue"),
        "",
        multiple("ev_ebitda", t(lang, "f_ev_ebitda"),
                 t(lang, "f_ev_ebitda_note"), "amber"),
        "",
    ]

    # The P/E river only exists for a ticker with enough positive-earnings
    # history to rank, so it is emitted conditionally rather than as an empty box.
    levels = payload.get("pe_levels") or []
    if levels:
        names = ["pe_price"] + [f"pe_band_{i}" for i in range(len(levels))]
        band_labels = [t(lang, "f_price")] + [f"{lv:g}×" for lv in levels]
        colours = ["blue"] + ["green", "teal", "amber", "violet",
                              "red"][:len(levels)]
        body += [
            f"### {t(lang, 'f_pe_bands')}",
            "",
            pchart_block(src=src, series=",".join(names), kind="multiline",
                         title=t(lang, "f_pe_bands"), color=",".join(colours),
                         labels=",".join(band_labels), fmt="money", unit="",
                         note=t(lang, "f_pe_bands_note"),
                         ylabel=t(lang, "ax_usd"), xlabel=t(lang, "ax_month")),
            "",
        ]
    return body


def _data_tab(key: str, stats: "dict | None", fstats: "dict | None",
              price_csv_href: str, fund_csv_href: str, lang: str) -> "list[str]":
    """Downloads for both stores, the glossary, and the disclaimers.

    The two CSVs carry an explicit `download` attribute; the JSON payloads do
    not. Both are served fine — the CSV URL returns 200 text/csv — but what a
    browser *does* with that response is content-type roulette: JSON renders in
    the built-in viewer, while `text/csv` navigates away from the page and
    silently drops a file in the downloads folder, which reads as a dead link.
    `download` makes the click unambiguously a save, under the store's own
    filename rather than whatever the URL's last segment happens to be.
    """
    body = [f"### {t(lang, 'p_download')}", ""]
    if stats:
        body += [
            f"- :material-file-delimited: [**{key}.csv**]({price_csv_href})"
            f'{{download="{key}.csv"}} — '
            f"{t(lang, 'p_csv_desc').format(n=stats['bars'])}",
            "- :material-code-json: [`prices.json`](prices.json) — "
            f"{t(lang, 'p_prices_json_desc')}",
            "- :material-code-json: [`analytics.json`](analytics.json) — "
            f"{t(lang, 'p_analytics_json_desc')}",
        ]
    if fstats:
        body += [
            f"- :material-file-delimited: [**{key}_financials.csv**]"
            f"({fund_csv_href})"
            f'{{download="{key}_financials.csv"}} — '
            f"{t(lang, 'f_csv_desc').format(n=fstats['periods'])}",
            f"- :material-code-json: [`fundamentals.json`](fundamentals.json) — "
            f"{t(lang, 'f_json_desc')}",
        ]
    body.append("")
    body += glossary_block(lang)
    body += _disclaimer_block(lang, "p_disclaimer")
    if fstats:
        body += _disclaimer_block(lang, "f_disclaimer")
    return body


def market_data_ticker_page(key: str, meta: dict, stats: "dict | None",
                            fstats: "dict | None", bars: "list[dict]",
                            analytics: dict, payload: dict,
                            price_csv_href: str, fund_csv_href: str,
                            lang: str) -> "list[str]":
    """One ticker's Market Data page: price and fundamentals, five tabs.

    Twenty-odd charts on one page would be a wall if they were stacked; tabs let
    a reader take the half they came for. price-charts.js builds each chart as
    it scrolls into view, so the collapsed tabs cost nothing until opened.
    """
    # get_meta falls back to the bare ticker for names it doesn't carry; without
    # this the heading would read "SKHY (SKHY)".
    title = (key.upper() if meta["name"] == key.upper()
             else f"{meta['name']} ({key.upper()})")

    facts = [f"**{t(lang, 'sector')}:** {meta['sector']}"]
    if stats:
        facts.append(f"**{t(lang, 'p_bars')}:** {stats['bars']:,} "
                     f"({stats['first_date']} → {stats['last_date']})")
    if fstats:
        facts.append(f"**{t(lang, 'f_periods')}:** {fstats['periods']} "
                     f"({fstats['first_period']} → {fstats['last_period']})")
        facts.append(f"**{t(lang, 'f_source_filing')}:** {fstats['last_form']} "
                     f"({t(lang, 'f_filed')} {fstats['last_filed']})")

    tabs: "list[tuple[str, list[str]]]" = [
        (t(lang, "md_tab_overview"), _overview_tab(key, stats, fstats, lang)),
    ]
    if stats:
        tabs.append((t(lang, "md_tab_price"),
                     _price_tab(bars, analytics, lang)))
    if fstats:
        tabs.append((t(lang, "md_tab_financials"),
                     _financials_tab(payload, fstats, lang)))
        # Every multiple needs a share price, so the valuation and intrinsic
        # value tabs are only meaningful when both stores are present.
        if stats:
            tabs.append((t(lang, "md_tab_valuation"),
                         _valuation_tab(payload, lang)))
            tabs.append((t(lang, "md_tab_intrinsic"),
                         _intrinsic_tab(payload, fstats, lang)))
    tabs.append((t(lang, "md_tab_data"),
                 _data_tab(key, stats, fstats, price_csv_href,
                           fund_csv_href, lang)))

    lines = [
        f"# {meta['flag']} {title} — {t(lang, 'md')}",
        "",
        "> " + "  |  ".join(facts),
        "",
        # A label for the tab bar, and the hook prices.css hangs the segmented
        # styling off: it is scoped to `.tabcue + .tabbed-set`, so the site's
        # other content tabs keep the theme's own look. It has to be the tab
        # set's immediately-preceding sibling, hence no blank-line-separated
        # prose between the two.
        f'<div class="tabcue">{t(lang, "md_tabs_hint").format(n=len(tabs))}</div>',
    ]
    for tab_title, body in tabs:
        lines += _tab(tab_title, body)

    lines += [f"[{t(lang, 'md_back_to_index')}](../index.md)", ""]
    return lines


def market_data_index_page(rows: "list[str]", count: int, download_base: str,
                           lang: str) -> "list[str]":
    """The Market Data landing page: what the datasets are, how to get them, and
    one row per ticker carrying both a price and a fundamentals read."""
    zip_href = f"{download_base}market_data.zip" if download_base else "market_data.zip"
    json_href = f"{download_base}index.json" if download_base else "index.json"
    return [
        f"# 💹 {t(lang, 'md')}",
        "",
        f"> {t(lang, 'md_desc').format(n=count)}  "
        f"|  **{t(lang, 'last_updated')}:** {TODAY}",
        "",
        t(lang, "md_intro"),
        "",
        f"!!! info \"{t(lang, 'f_coverage')}\"",
        "",
        f"    {t(lang, 'f_coverage_desc')}",
        "",
        f"## {t(lang, 'p_download')}",
        "",
        f"- :material-folder-zip: [**{t(lang, 'md_zip')}**]({zip_href})"
        f'{{download="market_data.zip"}} — '
        f"{t(lang, 'md_zip_desc').format(n=count)}",
        f"- :material-code-json: [**`index.json`**]({json_href}) — "
        f"{t(lang, 'md_manifest_desc')}",
        f"- {t(lang, 'p_per_ticker_desc')}",
        "",
        f"### {t(lang, 'p_columns')}",
        "",
        "```",
        ",".join(prices.FIELDS),
        "```",
        "",
        t(lang, "p_columns_desc"),
        "",
        "```python",
        "import pandas as pd",
        "",
        f'url = "https://yennanliu.github.io{SITE_BASE}/{MD_DIR}/nvda/nvda.csv"',
        'df = pd.read_csv(url, parse_dates=["date"]).set_index("date")',
        'df["close"].pct_change().std() * (252 ** 0.5)  # annualised volatility',
        "```",
        "",
        f"## {t(lang, 'p_coverage')}",
        "",
        '<div class="ptable" markdown="1">',
        "",
        f"| {t(lang, 'ticker')} | {t(lang, 'company')} | {t(lang, 'p_last')} "
        f"| 1M | YTD | 1Y | {t(lang, 'p_52w_range')} "
        f"| {t(lang, 'f_revenue')} ({t(lang, 'f_ttm')}) | {t(lang, 'f_yoy')} "
        f"| {t(lang, 'f_row_net_margin')} | ROE | {t(lang, 'f_pe')} "
        f"| {t(lang, 'files')} |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
        *rows,
        "",
        "</div>",
        "",
        *glossary_block(lang),
        f"!!! warning \"{t(lang, 'disclaimer')}\"",
        "",
        f"    {t(lang, 'p_disclaimer')}",
        "",
        f"    {t(lang, 'f_disclaimer')}",
        "",
    ]


def build_market_data(lang: str = "en"):
    docs_root = get_docs_root(lang)
    DST = docs_root / MD_DIR
    ensure(DST)

    keys = market_data_keys()
    if not keys:
        write(DST / "index.md",
              f"# {t(lang, 'md')}\n\n{t(lang, 'md_no_data')}\n")
        return

    # Downloads are language-neutral: written once into the EN tree, linked
    # absolutely from ZH — the same rule the ZH report index already follows.
    download_base = "" if lang == "en" else f"{SITE_BASE}/{MD_DIR}/"

    # Every beta on the section is measured against the same market store.
    market_bars = store_bars(MARKET_PROXY)

    index_rows: "list[str]" = []
    manifest: "list[dict]" = []
    zipped_price: "list[str]" = []
    zipped_fund: "list[str]" = []

    for key in keys:
        bars = store_bars(key)
        rows = fundamental_rows(key)
        stats = price_analytics.summary(bars) if bars else None
        fstats = fundamental_analytics.summary(rows, bars) if rows else None
        if not stats and not fstats:
            continue

        meta = get_meta(key)
        dst_dir = DST / key
        ensure(dst_dir)

        # Chart payloads are written into *both* language trees so the pages
        # work under `mkdocs serve` in either tree; only the bulky raw CSVs are
        # shared, and live in the EN tree.
        analytics: dict = {}
        payload: dict = {}
        price_csv = f"{key}.csv"
        fund_csv = f"{key}_financials.csv"

        if stats:
            analytics = analytics_payload_dict(key, bars)
            write(dst_dir / "prices.json", full_price_payload(key, bars))
            write(dst_dir / "analytics.json",
                  json.dumps(analytics, separators=(",", ":")))
            if lang == "en":
                copy_file(PRICES_DIR / price_csv, dst_dir / price_csv)
            zipped_price.append(key)

        if fstats:
            payload = fundamentals_payload_dict(key, rows, bars, market_bars)
            write(dst_dir / "fundamentals.json",
                  json.dumps(payload, separators=(",", ":"), default=float))
            if lang == "en":
                # Renamed on the way in: two CSVs sit side by side in this
                # directory now, and "<ticker>.csv" is the price one.
                copy_file(FUNDAMENTALS_DIR / f"{key}.csv", dst_dir / fund_csv)
            zipped_fund.append(key)

        # Two links to the same file: the ticker page sits next to it, the index
        # one level up. ZH gets the absolute EN path in both cases.
        def href(name: str) -> str:
            return f"{download_base}{key}/{name}" if download_base else name

        def href_index(name: str) -> str:
            return (f"{download_base}{key}/{name}" if download_base
                    else f"{key}/{name}")

        write(dst_dir / "index.md", "\n".join(market_data_ticker_page(
            key, meta, stats, fstats, bars, analytics, payload,
            href(price_csv), href(fund_csv), lang)))

        ret = (stats or {}).get("returns") or {}
        margins = (fstats or {}).get("margins_ttm") or {}
        returns = (fstats or {}).get("returns_ttm") or {}
        multiples = (fstats or {}).get("multiples_ttm") or {}
        files = []
        if stats:
            # Same `download` reasoning as _data_tab(): these are files, and a
            # table cell is the last place a reader wants a navigation that
            # silently turns into one.
            files.append(f"[{t(lang, 'md_file_prices')}]"
                         f"({href_index(price_csv)})"
                         f'{{download="{price_csv}"}}')
        if fstats:
            files.append(f"[{t(lang, 'md_file_financials')}]"
                         f"({href_index(fund_csv)})"
                         f'{{download="{fund_csv}"}}')
        index_rows.append(
            # Link the .md, not the directory: MkDocs resolves it to the
            # directory URL and --strict can verify the target exists.
            f"| {meta['flag']} [{key.upper()}]({key}/index.md) | {meta['name']} "
            f"| {_num((stats or {}).get('last_close'))} "
            f"| {_pct_cell(ret.get('1m'))} "
            f"| {_pct_cell((stats or {}).get('ytd'))} "
            f"| {_pct_cell(ret.get('1y'))} "
            f"| {_num((stats or {}).get('low_52w'))} – "
            f"{_num((stats or {}).get('high_52w'))} "
            f"| {_money((fstats or {}).get('revenue_ttm'))} "
            f"| {_pct_cell((fstats or {}).get('revenue_yoy'))} "
            f"| {_pct_plain(margins.get('net'))} "
            f"| {_pct_plain(returns.get('roe'))} "
            f"| {_mult(multiples.get('pe'))} "
            f"| {' · '.join(files) or '—'} |"
        )

        entry = {"ticker": key.upper(), "key": key,
                 "page": f"{SITE_BASE}/{MD_DIR}/{key}/"}
        if stats:
            entry.update({
                "csv": f"{SITE_BASE}/{MD_DIR}/{key}/{price_csv}",
                "prices_json": f"{SITE_BASE}/{MD_DIR}/{key}/prices.json",
                "analytics_json": f"{SITE_BASE}/{MD_DIR}/{key}/analytics.json",
                **stats})
        if fstats:
            entry.update({
                "fundamentals_csv": f"{SITE_BASE}/{MD_DIR}/{key}/{fund_csv}",
                "fundamentals_json":
                    f"{SITE_BASE}/{MD_DIR}/{key}/fundamentals.json",
                **fstats})
        manifest.append(entry)

    if lang == "en":
        # One-click bulk download, and a machine-readable manifest so the data is
        # usable from a script without scraping the page.
        write_bytes(DST / "market_data.zip",
                    _store_zip_bytes(zipped_price, zipped_fund))
        write(DST / "index.json",
              json.dumps({"updated": TODAY, "count": len(manifest),
                          "price_columns": list(prices.FIELDS),
                          "fundamentals_columns": list(fundamentals.FIELDS),
                          "tickers": manifest},
                         separators=(",", ":"), default=float))

    write(DST / "index.md",
          "\n".join(market_data_index_page(index_rows, len(manifest),
                                           download_base, lang)))


# ── 6c. redirects for the two sections this one replaced ─────────────────────
def build_legacy_redirects(lang: str = "en"):
    """Leave a stub at every /prices/<t>/ and /fundamentals/<t>/ URL.

    Those pages were linked from elsewhere on the web before the merge, so they
    keep resolving: a meta refresh for a browser, and a plain link for anything
    that does not follow one. `hide: true` keeps the stubs out of the nav — they
    are an obligation to old links, not a section.
    """
    docs_root = get_docs_root(lang)
    keys = market_data_keys()
    for legacy in LEGACY_DIRS:
        base = docs_root / legacy
        ensure(base)
        write(base / ".pages", "hide: true\nnav:\n  - index.md\n  - ...\n")
        write(base / "index.md",
              "\n".join(_redirect_page(t(lang, "md"), "../data/", lang)))
        for key in keys:
            ensure(base / key)
            write(base / key / ".pages", f'title: "{key.upper()}"\nhide: true\n')
            write(base / key / "index.md", "\n".join(
                _redirect_page(key.upper(), f"../../{MD_DIR}/{key}/", lang)))


def _redirect_page(label: str, target: str, lang: str) -> "list[str]":
    """A stub page: meta refresh, plus the link spelled out for anything that
    does not act on one (a crawler, a reader with JS off, a `curl`)."""
    return [
        "---",
        f"title: {label}",
        "search:",
        "  exclude: true",
        "---",
        "",
        f'<meta http-equiv="refresh" content="0; url={target}">',
        "",
        f"# {t(lang, 'md_moved')}",
        "",
        t(lang, "md_moved_body"),
        "",
        f"[:material-arrow-right: {t(lang, 'md_open')}]({target}index.md)"
        "{.report-link}",
        "",
    ]


# ── 7. scripts.md ─────────────────────────────────────────────────────────────
def build_scripts_page(lang: str = "en"):
    docs_root = get_docs_root(lang)
    scripts_page = docs_root / "scripts.md"
    script_dir = ROOT / "scripts"
    # Only entry points belong on this page — shared modules like edgar_common
    # are imported, not run, so a "python scripts/<name> --help" block would lie.
    py_scripts = sorted(
        p for p in script_dir.glob("*.py")
        if '__main__' in p.read_text(encoding="utf-8", errors="ignore")
    ) if script_dir.exists() else []
    sh_scripts = sorted(script_dir.glob("*.sh")) if script_dir.exists() else []

    lines = [
        "# Download Scripts",
        "",
        f"> Python and Bash tools for batch-downloading SEC filings. Last updated: **{TODAY}**",
        "",
        "## Installation",
        "",
        "```bash",
        "git clone https://github.com/yennanliu/finance_data.git",
        "cd finance_data",
        "uv sync",
        "```",
        "",
        "## Python Scripts",
        "",
    ]

    for script in py_scripts:
        lines += [
            f"### `{script.name}`",
            "",
            "```bash",
            f"python scripts/{script.name} --help",
            "```",
            "",
        ]

    if sh_scripts:
        lines += ["## Bash Scripts", ""]
        for script in sh_scripts:
            lines += [
                f"### `{script.name}`",
                "",
                "```bash",
                f"bash scripts/{script.name}",
                "```",
                "",
            ]

    lines += [
        "## SEC EDGAR API Notes",
        "",
        "- Maximum 10 requests/second (SEC rate limit)",
        "- Always include a `User-Agent` header with your contact email",
        "- Reports downloaded in PDF or HTML format",
        "",
        "```python",
        "headers = {'User-Agent': 'your.email@example.com'}",
        "```",
    ]

    write(scripts_page, "\n".join(lines))


# ── 8. .pages files for awesome-pages plugin ──────────────────────────────────
def build_nav_pages(lang: str = "en"):
    """Write .pages files so awesome-pages controls navigation order."""
    docs_root = get_docs_root(lang)
    root_pages = docs_root / ".pages"
    # investor_day is deliberately absent: the section is still built and its
    # pages stay reachable by URL, but it no longer occupies a top-level tab.
    #
    # `zh` is listed on the EN root so the Traditional Chinese tree is part of
    # the nav at all. Without it awesome-pages drops docs/zh/ entirely (a `nav:`
    # with no `...` is exhaustive), every ZH page inherited the *English* tab
    # row, and the localised titles written below were never rendered — the ZH
    # Market Data pages existed but nothing on the site linked to them.
    # overrides/partials/tabs.html reads this subtree to build the ZH tab row.
    nav_sections = [
        # Titled for the tab row only: untitled, the first tab repeated the
        # site name that already sits beside the logo above it. The page's own
        # front-matter title still names it in <title> and in shared links.
        f"  - {t(lang, 'nav_home')}: index.md",
        "  - reports",
        "  - data",
        "  - market_news",
        "  - notebooks",
        "  - sec",
        # Titled explicitly: the page body is English-only, so on the ZH tree
        # its H1 would otherwise put "Download Scripts" in the Chinese tab row.
        f"  - {t(lang, 'download_scripts')}: scripts.md",
    ]
    if lang == "en":
        nav_sections.append("  - zh")
    write(root_pages, "\n".join([
        # A translated tree is a nav section, and carries its own language as
        # the section title. On the EN root — which *is* the site root — a
        # `title:` would rename the whole site instead.
        *([f"title: {t(lang, 'lang_name')}"] if lang != "en" else []),
        "nav:",
        *nav_sections,
        "",
    ]))

    DST_REPORTS = docs_root / "reports"
    DST_MARKET_DATA = docs_root / MD_DIR
    DST_MARKET_NEWS = docs_root / "market_news"
    DST_NOTEBOOKS = docs_root / "notebooks"
    DST_SEC = docs_root / "sec"
    DST_INV_DAY = docs_root / "investor_day"

    # Titled, not just ordered: without a `title:` awesome-pages falls back to
    # the directory name and the tab reads "Sec" in both languages.
    for subdir, title_key in [(DST_SEC, "sec_filings"),
                              (DST_INV_DAY, "investor_day")]:
        if subdir.exists():
            pages_file = subdir / ".pages"
            write(pages_file,
                  f"title: {t(lang, title_key)}\nnav:\n  - index.md\n  - ...\n")

    # Market Data section: localised nav title, index first then the tickers.
    # The /prices/ and /fundamentals/ trees it replaced still exist as redirect
    # stubs; build_legacy_redirects() writes their .pages with `hide: true`, so
    # they stay out of the nav rather than doubling every ticker in it.
    if DST_MARKET_DATA.exists():
        write(DST_MARKET_DATA / ".pages",
              f"title: {t(lang, 'md')}\nnav:\n  - index.md\n  - ...\n")
        for ticker_dir in DST_MARKET_DATA.iterdir():
            if ticker_dir.is_dir():
                # Quoted for the same reason as the report dirs: an all-digit
                # ticker ("0050") would otherwise parse as a YAML int.
                write(ticker_dir / ".pages", f'title: "{ticker_dir.name.upper()}"\n')

    # Reports section: rename the nav tab from "Reports" → "AI Gen Reports"
    if DST_REPORTS.exists():
        write(DST_REPORTS / ".pages", f"title: {t(lang, 'reports_nav_title')}\nnav:\n  - index.md\n  - ...\n")

    # Market News section: set display title in nav
    if DST_MARKET_NEWS.exists():
        market_news_title = t(lang, "market_news")
        write(DST_MARKET_NEWS / ".pages", f"title: {market_news_title}\nnav:\n  - index.md\n  - ...\n")

    # Perf fix #2b — keep individual dated reports OUT of the global nav tree.
    # Without this, awesome-pages adds every report page (~3,500) to the nav, so
    # navigation.prune can only trim collapsed branches and deep pages still
    # render thousands of nav links (~590 KB HTML each). Listing only index.md
    # per ticker keeps the sidebar to one entry per ticker; the report pages are
    # still built by MkDocs and reached via the per-ticker index tables.
    # (mkdocs.yml sets validation.nav.omitted_files: info so --strict tolerates
    # these intentionally-orphaned pages.)
    for section in [DST_REPORTS, DST_MARKET_NEWS]:
        if not section.exists():
            continue
        for ticker_dir in section.iterdir():
            if ticker_dir.is_dir():
                # Uppercase the ticker in the nav sidebar (awesome-pages would
                # otherwise title-case the folder name → "Sndk", "Tsla").
                # Quote the value: all-digit tickers (e.g. "0050") are otherwise
                # parsed as YAML ints and awesome-pages rejects a non-string title.
                write(ticker_dir / ".pages", f'title: "{ticker_dir.name.upper()}"\nnav:\n  - index.md\n')

    # Notebooks section: set display title to "NotebookLLM" in nav
    if DST_NOTEBOOKS.exists():
        write(DST_NOTEBOOKS / ".pages", "title: NotebookLLM\nnav:\n  - index.md\n  - ...\n")

    # .pages for the 10k/ and 10q/ sub-directories inside sec/
    for form in FILING_SPECS:
        form_dir = DST_SEC / form
        if form_dir.exists():
            write(form_dir / ".pages", "nav:\n  - ...\n")


# ── 9. includes/abbreviations.md ─────────────────────────────────────────────
def build_abbreviations(lang: str = "en"):
    docs_root = get_docs_root(lang)
    inc = docs_root / "includes"
    ensure(inc)
    abbr = inc / "abbreviations.md"
    if not abbr.exists():
        write(abbr, "\n".join([
            "*[SEC]: Securities and Exchange Commission",
            "*[EDGAR]: Electronic Data Gathering, Analysis, and Retrieval",
            "*[10-K]: Annual Report to Shareholders",
            "*[10-Q]: Quarterly Report",
            "*[13-F]: Institutional Investment Manager Holdings Report",
            "*[BVLOS]: Beyond Visual Line of Sight",
            "*[C-UAS]: Counter-Unmanned Aircraft System",
            "*[FAA]: Federal Aviation Administration",
            "*[P/S]: Price-to-Sales Ratio",
            "*[P/E]: Price-to-Earnings Ratio",
            "*[EBITDA]: Earnings Before Interest, Taxes, Depreciation, and Amortisation",
            "*[DCF]: Discounted Cash Flow",
            "*[TAM]: Total Addressable Market",
            "*[IoT]: Internet of Things",
            "",
        ]))


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    print(f"\n{'='*70}")
    print(" Finance Hub — building docs/ (EN + ZH)")
    print(f"{'='*70}\n")

    if _INCREMENTAL:
        print("  ⚡ Incremental mode — only changed files will be written (pass --clean to force full rebuild)")
    else:
        print("  🧹 Full rebuild mode — cleaning previously generated directories")

    if SAMPLE_BUILD:
        print(f"  🧪 SAMPLE build — capped to {SAMPLE_LIMIT} tickers/companies and "
              f"{SAMPLE_LIMIT} files per category (smoke test; not for production)")

    if _MMDC:
        print(f"  ⚡ mmdc found at {_MMDC} — Mermaid blocks will be pre-rendered to SVG")
        _load_mermaid_cache()
    else:
        print("  ℹ️  mmdc not found — Mermaid blocks will be rendered client-side")
        print("     Install with: npm install -g @mermaid-js/mermaid-cli")

    # Clean previously generated dirs (full rebuild only)
    if not _INCREMENTAL:
        for lang_dir in [DOCS, DOCS_ZH]:
            for subdir in ["reports", "data", "prices", "fundamentals",
                           "market_news", "notebooks", "sec", "investor_day"]:
                path = lang_dir / subdir
                if path.exists():
                    shutil.rmtree(path)
                    print(f"  clean {path.relative_to(ROOT)}/")

    # Build English version
    print(f"\n{'─'*70}")
    print(" Building English version (docs/)")
    print(f"{'─'*70}")

    print("\n[EN 1/10] Building ai_gen_report/stock reports...")
    build_reports(lang="en")

    print("\n[EN 2/10] Building ai_gen_report/market_news...")
    build_market_news(lang="en")

    print("\n[EN 3/10] Building notebook_llm pages...")
    build_notebooks(lang="en")

    print("\n[EN 4/10] Building 10-K + 10-Q indices...")
    build_filing_index(lang="en", form="10k")
    build_filing_index(lang="en", form="10q")

    print("\n[EN 5/10] Building other SEC indices (13-F, 6-K)...")
    build_other_sec(lang="en")

    print("\n[EN 6/10] Building investor_day pages...")
    build_investor_day(lang="en")

    print("\n[EN 7/10] Building market data pages (prices + financials)...")
    build_market_data(lang="en")

    print("\n[EN 8/10] Writing redirects for the pre-merge URLs...")
    build_legacy_redirects(lang="en")

    print("\n[EN 9/10] Building scripts page...")
    build_scripts_page(lang="en")

    print("\n[EN 10/10] Writing .pages nav files & abbreviations...")
    build_nav_pages(lang="en")
    build_abbreviations(lang="en")

    # One payload serves both landing pages (home.html fetches it relative to
    # the site root), so it is written once, after the EN tree it describes.
    print("\n[EN +] Writing the landing-page payload (docs/hub.json)...")
    write_hub_payload()

    # Build Traditional Chinese version
    print(f"\n{'─'*70}")
    print(" Building Traditional Chinese version (docs/zh/)")
    print(f"{'─'*70}")

    print("\n[ZH 1/10] Building ai_gen_report/stock reports...")
    build_reports(lang="zh")

    print("\n[ZH 2/10] Building ai_gen_report/market_news...")
    build_market_news(lang="zh")

    print("\n[ZH 3/10] Building notebook_llm pages...")
    build_notebooks(lang="zh")

    print("\n[ZH 4/10] Building 10-K + 10-Q indices...")
    build_filing_index(lang="zh", form="10k")
    build_filing_index(lang="zh", form="10q")

    print("\n[ZH 5/10] Building other SEC indices (13-F, 6-K)...")
    build_other_sec(lang="zh")

    print("\n[ZH 6/10] Building investor_day pages...")
    build_investor_day(lang="zh")

    print("\n[ZH 7/10] Building market data pages (prices + financials)...")
    build_market_data(lang="zh")

    print("\n[ZH 8/10] Writing redirects for the pre-merge URLs...")
    build_legacy_redirects(lang="zh")

    print("\n[ZH 9/10] Building scripts page...")
    build_scripts_page(lang="zh")

    print("\n[ZH 10/10] Writing .pages nav files & abbreviations...")
    build_nav_pages(lang="zh")
    build_abbreviations(lang="zh")

    if _MMDC:
        _save_mermaid_cache()
        print(f"  Mermaid cache saved → {_MERMAID_CACHE_FILE.relative_to(ROOT)}")

    print(f"\n{'='*70}")
    print(" ✅  docs/ generated successfully (EN + ZH)")
    print(f"{'='*70}\n")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
generate_analysis.py
====================
Fetches live financial data from yfinance, then calls the Claude or OpenAI API
to produce an investment analysis report in Traditional Chinese (Markdown).

Supported analysis types
-------------------------
  fundamental-analysis      Deep fundamental analysis using financial statements
  technical-analysis        Technical chart and indicator analysis
  stock-eval                Comprehensive stock evaluation (fundamental + valuation)
  economics-analysis        US economic indicators and macro environment
  portfolio-review          Portfolio performance and optimization review
  sector-analysis           US market sector rotation and analysis
  financial-report-analyst  8-phase SEC filing analysis with accounting quality score
  stock-valuation           Multi-method valuation (DCF/CCA/EV/EBITDA/P/E) + football field

Usage
-----
  python scripts/generate_analysis.py                          # AAPL fundamental (Claude)
  python scripts/generate_analysis.py TSLA --analysis-type technical-analysis
  python scripts/generate_analysis.py SPY  --analysis-type sector-analysis
  python scripts/generate_analysis.py      --analysis-type economics-analysis
  python scripts/generate_analysis.py AAPL --model claude-opus-4-6 --max-tokens 10000
  python scripts/generate_analysis.py AAPL --provider openai --model gpt-4o

Same-day runs: if fundamental_analysis_2026-02-22.md already exists,
the next run creates fundamental_analysis_2026-02-22-2.md, then -3, etc.
--skip-if-exists exits early instead (scheduled CI runs pass it).

Requirements
------------
  uv sync    (installs every provider SDK and yfinance from uv.lock)

Environment
-----------
  ANTHROPIC_API_KEY   (required for Claude provider - default)
  OPENAI_API_KEY      (required for OpenAI provider)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from analysis import ANALYSIS_TYPES, DEFAULT_MODEL, DEFAULT_TOKENS, TODAY
from analysis.config.providers import resolve_chain, resolve_max_tokens
from analysis.pipeline import existing_report_today, run_analysis, save_analysis_report


def save_report(ticker: str, content: str, output_dir: Path,
                analysis_type: str, provider: str = "claude",
                model: str = "") -> Path:
    """Save report with YAML frontmatter and same-day deduplication.

    Thin wrapper over :func:`analysis.pipeline.save_analysis_report`.
    """
    return save_analysis_report(ticker, content, output_dir, analysis_type,
                                provider=provider, model=model)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Generate a Traditional-Chinese investment analysis report via Claude or OpenAI API."
    )
    p.add_argument(
        "ticker", nargs="?", default="AAPL",
        help="Stock ticker symbol (default: AAPL)",
    )
    p.add_argument(
        "--analysis-type", default="fundamental-analysis",
        choices=list(ANALYSIS_TYPES.keys()),
        help="Type of analysis to run (default: fundamental-analysis)",
    )
    p.add_argument(
        "--output-dir", type=Path, default=None,
        help="Directory to save the report (default: ai_gen_report/<fundamental|technical|stock>/<ticker>/)",
    )
    p.add_argument(
        "--provider", default=None,
        choices=["claude", "openai", "gemini"],
        help="Primary AI provider; leads the fallback chain "
             "(default: the configured chain, gemini → openai; "
             "fundamental-analysis and technical-analysis lead with openai gpt-6-luna)",
    )
    p.add_argument(
        "--model", default=None,
        help="Model ID for the primary provider (default: that provider's default model)",
    )
    p.add_argument(
        "--max-tokens", type=int, default=None,
        help=f"Max output tokens (default: {DEFAULT_TOKENS}; "
             "fundamental-analysis and technical-analysis: 112000)",
    )
    p.add_argument(
        "--skip-if-exists", action="store_true",
        help="Exit without generating if a report of this type was already saved "
             "today (scheduled CI runs pass this, so a cron that GitHub fires hours "
             "late after a manual backfill does not write a -2 duplicate)",
    )
    return p.parse_args()


def main() -> None:
    args = parse_args()
    ticker = args.ticker.upper()
    analysis_type = args.analysis_type
    if args.output_dir:
        output_dir = args.output_dir
    elif analysis_type == "fundamental-analysis":
        output_dir = Path("ai_gen_report/fundamental") / ticker.lower()
    elif analysis_type == "technical-analysis":
        output_dir = Path("ai_gen_report/technical") / ticker.lower()
    else:
        output_dir = Path("ai_gen_report/stock") / ticker.lower()

    if args.skip_if_exists:
        existing = existing_report_today(output_dir, analysis_type)
        if existing:
            print(f"⏭️  {ticker} {analysis_type}: today's report already exists ({existing}); skipping.")
            return

    chain = " → ".join(f"{p}:{m}" for p, m in resolve_chain(args.provider, args.model, analysis_type))
    label = ANALYSIS_TYPES[analysis_type]["label"]
    banner = f"  {ticker}  |  {label}  |  chain: {chain}  |  out: {output_dir}"
    sep = "=" * max(70, len(banner) + 4)
    print(f"\n{sep}\n{banner}\n{sep}\n")

    max_tokens = resolve_max_tokens(analysis_type, args.max_tokens)
    run_analysis(ticker, analysis_type, args.provider, args.model, max_tokens, output_dir)

    print(f"\n{sep}\n  Done!\n{sep}\n")


if __name__ == "__main__":
    main()

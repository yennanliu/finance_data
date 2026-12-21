#!/usr/bin/env python3
"""
valuation_snapshot.py
=====================
Freeze the inputs of the fundamental report's valuation once, then replay them
offline, so a change to the valuation code can be compared before and after
on the same numbers (docs/REPORT_FIX_PLAN.md §2.1).

Prices, peer multiples and Yahoo's estimates move every day. A before/after
comparison on live data mixes the code change with the market; a comparison on
a frozen set shows only the code change.

``freeze`` runs the pipeline's own data path (``fetch_data`` →
``report_inputs.gather`` → ``compute_facts``) for every company in the
schedule and records the exact arguments ``context.valuation.build()`` was
called with. No LLM is called. ``run`` calls ``build()`` on those arguments
and writes one CSV row per ticker. ``diff`` compares two such CSVs, and
``check`` compares one with the front matter of the latest reports.

The frozen set is not committed; quote its date in the PR that uses it.
``build()`` also reads committed stores under ``data/`` (none today; the
cyclical margin of plan step D will), so replay on the same commit of
``data/`` when that matters.

Usage
-----
  python scripts/valuation_snapshot.py freeze --out /tmp/val/2026-12-21
  python scripts/valuation_snapshot.py freeze --out DIR --ticker NVDA --ticker SNDK
  python scripts/valuation_snapshot.py run --in DIR --csv before.csv
  python scripts/valuation_snapshot.py diff before.csv after.csv
  python scripts/valuation_snapshot.py check before.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

SCHEDULE = ROOT / "scripts" / ".ticker_schedule.json"
REPORTS = ROOT / "ai_gen_report" / "fundamental"
BUILD_ARGS = ("key", "info", "stmt", "wacc", "peers", "price", "rate")
COLUMNS = ("ticker", "archetype", "price", "dcf", "dcf_gap_pct", "valuation",
           "fair_value", "mos_pct", "rating", "confidence", "unavailable", "notes")


# ── freezing ─────────────────────────────────────────────────────────────────
def _plain(v):
    """A JSON-safe copy: numpy / pandas scalars to Python, anything else to str."""
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    item = getattr(v, "item", None)           # numpy scalar
    if callable(item):
        try:
            return _plain(item())
        except (TypeError, ValueError):
            pass
    return str(v)


def capture_build_args(ticker: str) -> "dict | None":
    """The arguments ``valuation.build()`` receives for ``ticker`` in a real
    fundamental run, or None for a fund (which has no valuation)."""
    from analysis.context import fundamental_facts as ff
    from analysis.context import valuation as val
    from analysis.data import report_inputs
    from analysis.data.sources import fetch_data

    data = fetch_data(ticker)
    inputs = report_inputs.gather(ticker, data.get("info"))
    report_inputs.prefer_newer_close(data, inputs["bars"])

    captured: dict = {}
    real = val.build

    def spy(*args, **kwargs):
        captured.update(zip(BUILD_ARGS, args))
        captured.update(kwargs)
        return real(*args, **kwargs)

    val.build = spy
    try:
        facts = ff.compute_facts(data, inputs)
    finally:
        val.build = real
    if facts.get("is_fund") or not captured:
        return None
    captured["_price_date"] = facts.get("price_date")
    return _plain(captured)


def schedule_companies() -> "list[str]":
    return json.loads(SCHEDULE.read_text(encoding="utf-8"))["tickers"]["fundamental"]


def freeze(out: Path, tickers: "list[str]") -> None:
    out.mkdir(parents=True, exist_ok=True)
    sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                         capture_output=True, text=True).stdout.strip()
    meta = {"frozen_on": date.today().isoformat(), "commit": sha, "tickers": {}}
    for t in tickers:
        try:
            args = capture_build_args(t)
        except Exception as e:                # one bad fetch must not lose the rest
            meta["tickers"][t] = f"error: {type(e).__name__}: {e}"
            print(f"  ✗ {t}: {e}", flush=True)
            continue
        if args is None:
            meta["tickers"][t] = "fund"
            print(f"  · {t}: fund, no valuation", flush=True)
            continue
        (out / f"{t.lower()}.json").write_text(json.dumps(args, ensure_ascii=False, indent=1),
                                               encoding="utf-8")
        meta["tickers"][t] = f"price_date {args.get('_price_date')}"
        print(f"  ✓ {t}", flush=True)
    (out / "_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")


# ── replaying ────────────────────────────────────────────────────────────────
def row(ticker: str, v: dict, price) -> dict:
    from analysis.context import valuation as val
    dcf = v.get("dcf") or {}
    dcf_value = dcf.get("value") if dcf.get("available") else None
    gap = (dcf_value / price - 1) * 100 if dcf_value and price else None
    return {
        "ticker": ticker,
        "archetype": v.get("archetype"),
        "price": price,
        "dcf": None if dcf_value is None else round(dcf_value, 2),
        "dcf_gap_pct": None if gap is None else round(gap, 1),
        "valuation": val.summary(v),
        "fair_value": v.get("fair_value"),
        "mos_pct": v.get("mos_pct"),
        "rating": v.get("rating"),
        "confidence": v.get("confidence"),
        "unavailable": "; ".join(v.get("unavailable") or []),
        "notes": "; ".join((v.get("confidence_reasons") or []) + (v.get("notes") or [])),
    }


def run(src: Path, csv_path: Path) -> "list[dict]":
    from analysis.context import valuation as val
    rows = []
    for f in sorted(src.glob("*.json")):
        if f.name.startswith("_"):
            continue
        args = json.loads(f.read_text(encoding="utf-8"))
        v = val.build(**{k: args[k] for k in BUILD_ARGS})
        rows.append(row(f.stem, v, args["price"]))
    with open(csv_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows({k: ("" if r[k] is None else r[k]) for k in COLUMNS} for r in rows)
    print(f"{len(rows)} ticker(s) → {csv_path}")
    return rows


def _read(path: Path) -> "dict[str, dict]":
    with open(path, encoding="utf-8") as fh:
        return {r["ticker"]: r for r in csv.DictReader(fh)}


def diff(a: Path, b: Path) -> int:
    """Print each ticker whose row differs, field by field. Returns the count."""
    before, after = _read(a), _read(b)
    changed = 0
    for t in sorted(set(before) | set(after)):
        x, y = before.get(t), after.get(t)
        if x is None or y is None:
            print(f"{t}: only in {'after' if x is None else 'before'}")
            changed += 1
            continue
        fields = [k for k in COLUMNS if k != "ticker" and x.get(k, "") != y.get(k, "")]
        if fields:
            changed += 1
            print(f"{t}:")
            for k in fields:
                print(f"    {k:12} {x.get(k, '')}  →  {y.get(k, '')}")
    rating = lambda rows: _count(r["rating"] or "none" for r in rows.values())
    print(f"\n{changed} of {len(set(before) | set(after))} ticker(s) changed")
    print(f"ratings before: {rating(before)}")
    print(f"ratings after:  {rating(after)}")
    return changed


def _count(items) -> str:
    out: "dict[str, int]" = {}
    for i in items:
        out[i] = out.get(i, 0) + 1
    return ", ".join(f"{k} {n}" for k, n in sorted(out.items(), key=lambda kv: -kv[1]))


# ── against the published reports ────────────────────────────────────────────
def front_matter(path: Path) -> dict:
    m = re.match(r"---\n(.*?)\n---\n", path.read_text(encoding="utf-8"), re.S)
    out = {}
    for line in (m.group(1) if m else "").splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            out[k.strip()] = v.strip().strip('"')
    return out


def latest_report(ticker: str) -> "Path | None":
    files = sorted((REPORTS / ticker.lower()).glob("fundamental_analysis_*.md"))
    files = [f for f in files if not re.search(r"-\d+\.md$", f.name)]   # not a -2 duplicate
    return files[-1] if files else None


def check(csv_path: Path) -> int:
    """Compare a snapshot (taken on ``main``) with the latest report of each
    ticker: the same inputs should give the same valuation, fair value and
    rating. A difference means the freeze is not faithful, or the inputs moved
    since the report was written (compare its ``price_date``)."""
    bad = 0
    for t, r in sorted(_read(csv_path).items()):
        p = latest_report(t)
        if p is None:
            continue
        fm = front_matter(p)
        same_val = fm.get("valuation", "") == r["valuation"]
        same_fv = _close(fm.get("fair_value_computed"), r["fair_value"])
        same_rating = fm.get("rating_computed", "") == r["rating"]
        if same_val and same_fv and same_rating:
            print(f"  ✓ {t}", flush=True)
            continue
        bad += 1
        print(f"  ✗ {t}  ({p.name}, price_date {fm.get('price_date')})")
        if not same_val:
            print(f"      valuation  report: {fm.get('valuation', '')}\n                 snap:   {r['valuation']}")
        if not same_fv:
            print(f"      fair value report {fm.get('fair_value_computed')}  snap {r['fair_value']}")
        if not same_rating:
            print(f"      rating     report {fm.get('rating_computed', '')}  snap {r['rating']}")
    print(f"\n{bad} ticker(s) differ from their latest report")
    return bad


def _close(a, b) -> bool:
    if not a and not b:
        return True
    try:
        return math.isclose(float(a), float(b), abs_tol=0.011)
    except (TypeError, ValueError):
        return False


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("freeze", help="fetch once and record valuation.build() inputs")
    f.add_argument("--out", required=True, type=Path)
    f.add_argument("--ticker", action="append", help="limit to these tickers (repeatable)")
    r = sub.add_parser("run", help="replay a frozen set offline into a CSV")
    r.add_argument("--in", dest="src", required=True, type=Path)
    r.add_argument("--csv", required=True, type=Path)
    d = sub.add_parser("diff", help="compare two snapshot CSVs")
    d.add_argument("before", type=Path)
    d.add_argument("after", type=Path)
    c = sub.add_parser("check", help="compare a snapshot CSV with the latest reports' front matter")
    c.add_argument("csv", type=Path)
    a = p.parse_args()

    if a.cmd == "freeze":
        freeze(a.out, a.ticker or schedule_companies())
    elif a.cmd == "run":
        run(a.src, a.csv)
    elif a.cmd == "diff":
        diff(a.before, a.after)
    elif a.cmd == "check":
        sys.exit(1 if check(a.csv) else 0)


if __name__ == "__main__":
    main()

# Fix Plan: Valuation and Front-Matter Findings N1–N7

繁體中文版：[REPORT_FIX_PLAN.zh-TW.md](REPORT_FIX_PLAN.zh-TW.md)

What to fix after the 2026-12-21 re-check (`REPORT_REVIEW.md` §0), in what
order, and how each fix is shown to work before and after it merges.

| | |
|---|---|
| **Written** | 2026-12-21 |
| **Covers** | N1–N7 from `REPORT_REVIEW.md` §0.2, plus the 2330.TW `unparsed` case |
| **Code touched** | `validate/scorecard.py`, `validate/arithmetic.py`, `pipeline.py`, `context/valuation.py`, `config/valuation.py`, `build_docs.py` |
| **Out of scope** | Prompt changes, model choice, technical reports (no open findings) |

---

## 1. Rules for this work

1. **Do not tune to the price.** The aim is not a DCF closer to the market.
   Each threshold below is fixed in this plan **before** its effect is
   measured. If a result looks wrong, change the plan in a reviewed commit,
   not the threshold in passing.
2. **Every assumption lives in `config/valuation.py`** with a comment saying
   why, as CLAUDE.md requires. No number goes into a prompt.
3. **Measure on frozen inputs.** Prices and Yahoo fields move every day, so a
   before/after comparison on live data mixes the code change with the market.
   Step 0 freezes the inputs once and replays them.
4. **One PR per row of §3.** Each PR carries its tests and its before/after
   table in the description.

---

## 2. Step 0: the validation harness

Build this first. Every later step uses it.

### 2.1 Frozen-input valuation snapshot

A new `scripts/valuation_snapshot.py` with two commands:

| Command | What it does | Network |
|---|---|---|
| `freeze --out DIR` | For every company ticker in `scripts/.ticker_schedule.json`, fetch the data the way `pipeline.py` does, then write the arguments of `context.valuation.build()` (`key`, `info`, `stmt`, `wacc`, `peers`, `price`, `rate`) to `DIR/<ticker>.json` | Yes, once |
| `run --in DIR --csv OUT` | Call `valuation.build()` on each frozen file and write one row per ticker: archetype, DCF value, DCF gap, each method's value and weight, fair value, MOS, rating, and any new flags | No |

The frozen set is not committed. It goes under `data/eval/valuation_inputs/<date>/`
or the scratchpad, and its date is quoted in every PR that uses it.

**Baseline.** Freeze once, run on `main`, and keep the CSV. Every later PR
runs the same frozen set on its branch and diffs the two CSVs.

### 2.2 Offline tests

Each fix adds pytest cases built from the real failing text or numbers (§3).
`uv run pytest tests/ -v` stays fully offline, as it is now.

### 2.3 Report-level check

After the code passes, regenerate the affected tickers once through the real
pipeline. That costs one LLM call per ticker:

```bash
gh workflow run daily_analysis.yml -f ticker=<T> -f analysis_type=fundamental-analysis
uv run python scripts/check_report_quality.py --ticker <t> --verbose
```

Check that the front matter (`rating`, `rating_computed`, `valuation`,
`arithmetic_check`) and the §8.8 table agree with the snapshot row.

### 2.4 After merge

For three daily runs after each merge, run `check_report_quality.py
--recent-days 1 --summary`, then compare the issue counts and the rating
distribution with the baseline in §5.

---

## 3. The fixes

Ordered by risk: plain bugs first, valuation policy last.

### A. N4: a refusal to rate is read as a rating (P0, bug)

**Cause.** `scorecard.stated_rating()` returns the rating word from the first
chapter-1 line that contains 評級 and exactly one rating word. ANT's line is
"…不能僅依最新季度高速成長或分析師共識給出買入評級", so it returns 買入.
`pipeline.verdict()` then prefers the stated rating to the computed one, and
the computed one is None.

**Change.**
- `stated_rating()`: skip a line whose rating word follows a negation
  (不能, 不給, 無法, 暫不, 不宜, 不予, 不作) or that says the rating is `N/A`.
- `pipeline.verdict()`: when `valuation.rating` is None, take no rating from
  the text. Rule 20 lets the model move the computed rating by one notch, so
  without a computed rating there is nothing to move.
- Write `rating: N/A` in that case, so the site shows "no rating" and not a
  blank.

**Tests.** ANT's exact line returns None. ANT's §1 returns None. A line
"評級：**買入**" still returns 買入. A report with no computed rating gets
`rating: N/A`.

**Acceptance.** Over the latest report of every ticker, no report has a
`rating` other than `N/A` while `rating_computed` is missing.

### B. N5 and 2330.TW: `unparsed` that is not a parse failure (P0, bug)

**Cause, N5.** When `valuation.methods` is empty (ANT, CRWV, SPCX), §8.8 has
no table, and `arithmetic.check()` reports `unparsed`.

**Cause, 2330.TW.** The table is well formed, but its values have no currency
mark ("2,886.09"). `_VALUE_CELL` needs `$` or a trailing `TWD`/`元`, and the
formula fallback `_TERM` needs `$`. Both find nothing, so the result is
`unparsed`. `valuation_overrides()` then reports "§8.8 table missing or
unreadable", which is the one `VALUATION_OVERRIDE` in the last three days.

**Change.**
- `pipeline.py`: when the valuation has no method rows, write
  `arithmetic_check: n/a` and skip the check.
- `arithmetic.table_rows()`: find the value column from the header (隱含每股價值
  or 價值), and accept a bare number in that column.
- `check_report_quality.py`: treat `n/a` as not an issue.

**Tests.** The 2330.TW §8.8 block parses to 4 terms and `ok`. A bare-number
table with no value header is still `unparsed`, so the change does not start
reading the wrong column. A report with an empty valuation gets `n/a`.

**Acceptance.** Over the latest reports, `arithmetic_check` is `ok`,
`corrected` or `n/a`, and no report has a valuation and is `unparsed`.
`VALUATION_OVERRIDE` does not fire on 2330.TW.

### C. Harness (Step 0, §2.1)

Its own PR, with no behaviour change. **Acceptance:** `run` on `main` returns,
for every ticker, the same `valuation` string, fair value and rating as that
day's report front matter. If any row differs, the freeze is not faithful, and
C–F cannot be trusted until it is.

### D. N2: cyclicals normalised to a cycle peak (P1, valuation)

**Cause.** `build_dcf()` fades the margin from TTM to the median of the last
`FCFF_MARGIN_YEARS` = 5 fiscal years. For SNDK, a 2025 spin-off with three
fiscal years in the store, those years are one trough and one peak, and the
median ends at 61.2%. The store's own data shows what a full cycle looks like:
MU's yearly operating margins since FY2017 run from −36.7% to 80.7%.

**Change.**
- `config/valuation.py`: add `CYCLICAL_MARGIN_YEARS = 10` and
  `CYCLICAL_MARGIN_MIN_YEARS = 7`.
- For `kind == "cyclical"`, the end margin is the median over up to 10 fiscal
  years. With fewer than 7, use the median of the other `CYCLICAL` names'
  full-cycle medians that have 7 or more years (today MU and WDC), and say so
  in the DCF basis.
- Leave capex alone. SNDK's low capex matches the quarterly filings, and it is
  probably the Kioxia JV structure, not a data error. Confirm that before
  changing anything.

**Tests.** Synthetic history: 10 years of cyclic margins give the 10-year
median, 3 years plus peers give the peers' median, and a non-cyclical still
uses 5 years.

**Acceptance (frozen inputs).** Only the 4 cyclicals change. For each of them,
the end margin, DCF and rating are shown before and after. SNDK's end margin
is no higher than the peer full-cycle median. No non-cyclical row changes.

### E. N3: one implausible input decides the rating (P1, valuation)

**Cause.** The forward P/E method is the peer median × Yahoo's `forwardEps`.
NVDA's forward EPS of $16.62 puts its own forward P/E at 8.5x against a peer
median of 29.1x. Either the EPS or the peer set is not comparable, and the
result is a value of $484.19, +243% over the price.

**Rejected:** dropping any method more than 2× from the median of the other
methods. Simulated on the latest front matter, it fires on 8 of the 29 tickers with a valuation. On
TSLA it drops both peer methods, which agree with the DCF, because analyst
consensus is the outlier. It judges a method by its neighbours, not by its
inputs.

**Change: check the input, not the output.**
- `config/valuation.py`: add `PEER_MULTIPLE_RATIO_MAX = 3.0`.
- In `method_values()`, skip a relative method when the company's own
  multiple (`forwardPE`, `enterpriseToEbitda`, …) differs from the peer median
  by more than 3× either way. Record it as unavailable with the reason, which
  §8.8 already prints for a method that has no value.

**Tests.** NVDA's numbers (own 8.5x, peers 29.1x) drop `fwd_pe` with the
reason. A 2× difference keeps it.

**Acceptance (frozen inputs).** List every ticker and method the rule drops.
Each one is read by hand and labelled justified or not. If more than one in
five is not justified, the rule goes back for review before merge. NVDA's
fair value is expected to fall from $282.77 to about $215, and its rating to
stay Strong Buy (MOS about 34%). The point of the fix is the fair value, not
the rating.

### F. N1 and N7: a rating resting on a number the pipeline distrusts (P1, policy)

**This is a policy change. The owner approved it on 2026-12-21 (§4).**

**Cause.** A DCF more than 50% from the price is already flagged `DCF_GAP` as
"a reading to review", yet it keeps its full weight and can produce Strong
Buy or Sell. Likewise, when only one method is left (PLTR DCF 90%, NBIS, ONDS,
PL and RKLB P/S 90%), the rating rests on one number.

**Change.**
- `config/valuation.py`: add `DCF_GAP_MAX_WEIGHT = 0.20`.
- In `weigh()`, when the DCF trips `DCF_GAP_WARN`, cap its share at 20% and
  rescale the other non-consensus methods.
- A valuation is **low confidence** when the DCF trips `DCF_GAP_WARN` or when
  only one non-consensus method is left. Then `rating()` holds the rating
  inside 減碼–買入, and the front matter gets `valuation_confidence: low`.
- §8.8 prints the reason, so the report says why the rating was held.

**Expected effect.** Simulated from the 2026-12-21 front matter, with D and E
not applied: 14 of 29 ratings change. 11 Sell become Reduce, and 3 Strong Buy
(MU, SNDK, VST) become Buy. No rating changes direction.

| Before | Strong Buy 4 · Buy 7 · Hold 5 · Reduce 0 · Sell 13 |
|---|---|
| After | Strong Buy 1 · Buy 10 · Hold 5 · Reduce 11 · Sell 2 (AVGO, INTC: no DCF gap, more than one method) |

That is what the rule is for: when the inputs disagree with the market by
this much, the report should not be at either end of the scale. The owner
accepted this on 2026-12-21 (§4).

**Tests.** A synthetic valuation with a DCF at +100% caps the DCF at 20% and
holds the rating at Buy. One method left holds the rating at Reduce or above.
A DCF at +40% is unchanged.

**Acceptance (frozen inputs).** The rating counts match the simulation within
the changes D and E make. No rating changes direction (buy side to sell side
or back).

### G. N6: the two reports disagree without saying so (P2, site)

**Change.** In `build_docs.py`, when a ticker's latest fundamental rating and
technical signal point in opposite directions (a Buy-side rating with
`signal: bearish`, or a Sell-side rating with `signal: bullish`), show a badge
on both report pages and the ticker index: "基本面與技術面結論相反". Add both
strings to `LANG_TEXT` (`en` and `zh`). Make no prompt change: each report
still stands alone.

**Tests.** A unit test on the pairing function. Build the site locally and
check the badge on NVDA.

**Acceptance.** The badge shows on exactly the tickers a front-matter scan
lists as opposed.

---

## 4. Decisions (made 2026-12-21)

| # | Question | Decision | Why |
|---|---|---|---|
| 1 | Hold the rating at low confidence? | **Yes.** A low-confidence valuation is rated 減碼–買入 | The ratings most likely to be wrong are the most extreme ones |
| 2 | DCF weight cap above a 50% gap | **20%** (`DCF_GAP_MAX_WEIGHT = 0.20`) | The DCF stays visible in §8.8 but cannot decide the rating. A cap of 0 would hide it |
| 3 | Existing reports | **Leave them.** The next daily run replaces them | Avoids one LLM run per ticker. Each change is checked on the reports of the first daily run after it merges (§2.4) |
| 4 | Fix E (N3) after dropping failed acceptance (3 of 7 drops not clearly justified, #128) | **Flag only.** The method keeps its value and weight, and §8.8 says its peers may not be comparable | A multiple gap cannot tell bad peers or data from a richly priced stock. Flagging changes no rating on the frozen set |

These are settled for PR 4 and PR 5. Changing them again means a reviewed edit to this
table.

---

## 5. Order, and the baseline to beat

| PR | Fix | Depends on | Size |
|---|---|---|---|
| 1 | A (N4) + B (N5, 2330.TW) | — | Small. Validate and pipeline only |
| 2 | C harness | — | Small. New script, no behaviour change |
| 3 | D (N2) | 2 | Medium |
| 4 | E (N3) | 2 | Small |
| 5 | F (N1, N7) | 2 | Medium |
| 6 | G (N6) | — | Small. Site only |

PRs 1, 2 and 6 can go in parallel.

**Baseline (latest reports, 2026-12-21).**

| Metric | Now | Target after all six |
|---|---|---|
| `rating` with no `rating_computed` | 1 (ANT) | 0 |
| `arithmetic_check: unparsed` on a report with a valuation | 1 (2330.TW) | 0 |
| `VALUATION_OVERRIDE`, last 3 days | 1 | 0 |
| `DCF_GAP` among company reports with a DCF | 12 of 21 | Fewer among the cyclicals after D. The flag itself stays |
| Strong Buy or Sell on a low-confidence valuation | 14 | 0 |
| A relative method with own and peer multiples more than 3× apart | at least 1 (NVDA) | 0 |
| Opposed fundamental and technical verdicts without a badge | at least 1 (NVDA) | 0 |
| `pytest tests/` | 1430 passed | All pass, plus the new cases |

**Done** when every row meets its target on three consecutive daily runs, and
`REPORT_REVIEW.md` §0.1 is updated with the result.

# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-12-03 |
| Bad reports, last 2 days | 69  (56.1%) |
| Bad reports, all scanned | 170 |
| CSV | [bad_reports_2026-12-03.csv](bad_reports_2026-12-03.csv) |
| Full summary | [summary_2026-12-03.txt](summary_2026-12-03.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-12-02, 2026-12-03)
Total scanned : 123
Bad reports   : 69  (56.1%)

Issue breakdown:
  DUPLICATE               55  same ticker+type+date with a -2 / -3 suffix
  DCF_GAP                 18  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  VALUATION_OVERRIDE       2  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)
  RR_MISMATCH              2  a stated R/R matches neither target from its own entry/stop
  RR_TOO_LOW               2  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price
  ARITHMETIC               1  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures

------------------------------------------------------------

All scanned reports
Total scanned : 2475
Bad reports   : 170  (6.9%)

Issue breakdown:
  DUPLICATE               94  same ticker+type+date with a -2 / -3 suffix
  DCF_GAP                 74  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  STALE_PRICE             16  a newer completed session existed before the report date
  VALUATION_OVERRIDE       3  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)
  ARITHMETIC               3  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  DERIVATION               2  a step of a $$ … $$ or $ … $ equation chain does not recompute (a = b that is false)
  RR_MISMATCH              2  a stated R/R matches neither target from its own entry/stop
  RR_TOO_LOW               2  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price

Top 10 tickers by bad-report count:
  amd             9 / 60   bad
  ktos            9 / 67   bad
  skhy            9 / 38   bad
  vst             9 / 74   bad
  amzn            8 / 68   bad
  grab            8 / 71   bad
  mrvl            8 / 35   bad
  pltr            8 / 67   bad
  sndk            8 / 20   bad
  tsla            8 / 59   bad

CSV written → qa/bad_reports_2026-12-03.csv
```

## Stage 2 — LLM review (`scripts/review_report_quality.py`)

Grades data integrity, completeness, depth, internal consistency and
language on a 1-5 scale over a rolling 2-day window (report-gen crons
run 17:00-03:00 UTC, so one cycle spans two date stamps). The judge
is never the provider that wrote the report (OpenAI grades
Gemini-generated reports, Gemini grades OpenAI-generated ones), and
is given the close each report was built on and stage 1's findings.

| Field | Value |
|-------|-------|
| CSV | [llm_review_2026-12-03.csv](llm_review_2026-12-03.csv) |
| Full summary | [llm_review_2026-12-03.txt](llm_review_2026-12-03.txt) |

```

============================================================
Reports reviewed : 165
Mean score       : 4.33 / 5

Verdict breakdown (165 grounded):
  pass             118
  warn              38
  fail               9

Mean score by dimension:
  data_integrity   4.38
  completeness     4.67
  depth            4.31
  consistency      4.42
  language         4.75

Failed review (9):
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-02_openai-2.md
      → 報告聲稱記憶體製造商 MU 的 TTM 毛利率達 80.7%、營業利益率達 74.6%、ROIC 達 86.2%，嚴重背離半導體記憶體產業經濟常理與真實財務規模。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-02_openai.md
      → 報告捏造極端不實的財務數據，宣稱 Micron (MU) TTM 營收達 $133.19B、毛利率 80.7% 及營業利益率 74.6%，與記憶體半導體製造商的實際歷史水準嚴重脫節。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-02_openai.md
      → 報告所列 TTM 營業利益率達 74.5%、TTM 淨利率達 70.1%（第 3.3 節），對於資本密集且高度競爭的記憶體半導體製造商而言明顯背離產業常理，數據嚴重失真。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-03_openai.md
      → 報告第 1 章與第 3 章宣稱 SK hynix『TTM 營業利益率 74.5%』及『毛利率 77.4%』，對資本密集記憶體硬體製造商而言屬於荒謬且捏造的極端利潤率水準。
  sndk         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/sndk/fundamental_analysis_2026-12-02_openai.md
      → 第 3.3 節與第 11.5 節指稱「最新季度為 79.6%」及「TTM 營業利益率 72.5%」，對記憶體製造商而言利潤率極度偏離產業常態。
  2330.tw      market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/2330.tw/market_news_2026-12-02_gemini.md
      → 報告稱「2026 年第一季法說會」紀錄於「2026 年 12 月 1 日」發布，並以此作為最新季度成果，時間間隔異常，季度與發布日期的可信度有重大疑慮。
  goog         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/goog/market_news_2026-12-02_gemini.md
      → 報告兩度稱 Google Cloud 營收「呈現倍增態勢」及「已實現倍增」，這是極端增幅主張，卻未交代期間或比較口徑，數字可信度存疑。
  mrvl         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mrvl/market_news_2026-12-02_gemini.md
      → 「關鍵洞察」將 Q3 營收寫成「約 3.16 億美元」，但報告其他處列為「3.16B」；兩者相差十倍。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-02_gemini.md
      → 公司概覽稱 SK hynix「成立於 1949 年」，公司沿革資料有明顯錯誤。

CSV written → qa/llm_review_2026-12-03.csv (47 row(s))
```

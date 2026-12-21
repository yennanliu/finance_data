# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-12-21 |
| Bad reports, last 2 days | 13  (13.7%) |
| Bad reports, all scanned | 331 |
| CSV | [bad_reports_2026-12-21.csv](bad_reports_2026-12-21.csv) |
| Full summary | [summary_2026-12-21.txt](summary_2026-12-21.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-12-20, 2026-12-21)
Total scanned : 95
Bad reports   : 13  (13.7%)

Issue breakdown:
  DCF_GAP                 13  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error

------------------------------------------------------------

All scanned reports
Total scanned : 1443
Bad reports   : 331  (22.9%)

Issue breakdown:
  DCF_GAP                204  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE              116  same ticker+type+date with a -2 / -3 suffix
  RR_MISMATCH              9  a stated R/R matches neither target from its own entry/stop
  ARITHMETIC               8  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  STORE_MISMATCH           8  the close the report was given is not the committed price store's close for that date
  RR_TOO_LOW               5  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price
  STALE_PRICE              3  a newer completed session existed before the report date
  VALUATION_OVERRIDE       3  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)

Top 10 tickers by bad-report count:
  ktos           24 / 44   bad
  amd            23 / 43   bad
  pltr           23 / 43   bad
  vst            23 / 43   bad
  amzn           22 / 43   bad
  tsla           22 / 43   bad
  mrvl           21 / 21   bad
  sndk           21 / 21   bad
  grab           12 / 43   bad
  nvda           12 / 43   bad

CSV written → qa/bad_reports_2026-12-21.csv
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
| CSV | [llm_review_2026-12-21.csv](llm_review_2026-12-21.csv) |
| Full summary | [llm_review_2026-12-21.txt](llm_review_2026-12-21.txt) |

```

============================================================
Reports reviewed : 151
Mean score       : 4.05 / 5

Verdict breakdown (151 grounded):
  pass              90
  warn              45
  fail              16

Mean score by dimension:
  data_integrity   4.09
  completeness     4.56
  depth            4.09
  consistency      4.15
  language         4.61

Failed review (16):
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-20_openai.md
      → 報告列出記憶體製造商的「TTM 營業利益率 79.7%」與「毛利率 84.6%」，嚴重脫離半導體與記憶體產業實際常態。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-21_openai.md
      → 報告引用極其荒謬且捏造的財務數據，例如宣稱 Micron TTM 營收達「$183.16B」且營業利益率達「79.7%」（第 3 章）。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-20_openai.md
      → 報告引用「TTM 營業利益率 74.5%」與「淨利率 70.1%」，嚴重偏離記憶體製造業的合理獲利常態，屬明顯不合理之失真數據。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-21_openai.md
      → 報告引用 TTM 營業利益率 74.5% 與營業利益 KRW 200.66T，對半導體記憶體製造商而言顯著脫離產業合理範疇與真實獲利結構。
  sndk         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/sndk/fundamental_analysis_2026-12-20_openai.md
      → 第 7.1 節表記錄 SNDK 之 P/S Ratio 為 3.63x，但第 7.2 節卻載明「SNDK 現時 P/S 0.5x」，同指標跨節嚴重自相矛盾。
  amzn         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/amzn/market_news_2026-12-20_gemini.md
      → 報告將「亞馬遜與 Google 合計持有約 5,750 億美元的 Anthropic 股權」作為核心利多；此金額極不合理，足以動搖整份分析的數據可信度。
  avav         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/avav/market_news_2026-12-20_gemini.md
      → 積壓訂單數字有十倍落差：正文稱社群貼文數據為「約 1.97 億美元」，但同段及其他章節稱約「20 億美元」；貼文標題寫「$1.97B」，換算應為 19.7 億美元。
  goog         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/goog/market_news_2026-12-20_gemini.md
      → 報告稱 Amazon 與 Google「合計持有約 5,750 億美元的 Anthropic 股權」，並將其視為 Alphabet 的重大資產支撐；此金額極不合理，足以動搖核心分析的數據可信度。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-21_gemini.md
      → 報告稱單季營收「636.1 億美元」、調整後 EPS「39.93 美元」及毛利率「87.0%」，數值與美光業務規模明顯不相稱，構成重大數據可信度問題。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-21_gemini.md
      → 深度分析稱 International Business Times 指出買盤約「18.7 億美元」，但同一報告摘要稱該媒體估計「187 億美元」，金額相差十倍。
  rklb         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/rklb/market_news_2026-12-20_gemini.md
      → 160 顆衛星本體合約金額前後矛盾：摘要與深度分析寫「26 億美元」，但「關鍵洞察」寫「2.6 億美元」，差距達十倍。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-20_gemini.md
      → 公司概覽稱 SK 海力士「成立於 1949 年」；此成立年份有重大事實錯誤。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-21_gemini.md
      → 公司概覽稱 SK hynix「成立於 1949 年」，公司沿革資料有重大錯誤。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-21_gemini.md
      → 長約與保證金數字前後差 10 倍：正文稱「88.9 億美元」及「16.5 億美元」，但所列 TIKR 標題寫「$88.9 Billion」及「$16.5 Billion」。
  soxq         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/soxq/market_news_2026-12-20_gemini.md
      → 報告稱 2027 年 7 月到期合約屬「長達 18 個月以上的 LEAPS」，但報告日期為 2026-12-20，距到期約 7 個月，時間跨度明顯錯誤。
  vti          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/vti/market_news_2026-12-21_gemini.md
      → 報告稱「前幾大市值巨頭……權重遠高於後 3,000 餘檔中小型股的總和」，這項集中度比較明顯不合理，並被用來支撐風險結論。

CSV written → qa/llm_review_2026-12-21.csv (61 row(s))
```

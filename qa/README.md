# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-11-29 |
| Bad reports, last 2 days | 35  (28.2%) |
| Bad reports, all scanned | 49 |
| CSV | [bad_reports_2026-11-29.csv](bad_reports_2026-11-29.csv) |
| Full summary | [summary_2026-11-29.txt](summary_2026-11-29.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-11-28, 2026-11-29)
Total scanned : 124
Bad reports   : 35  (28.2%)

Issue breakdown:
  DCF_GAP                 18  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  STALE_PRICE             13  a newer completed session existed before the report date
  DUPLICATE               11  same ticker+type+date with a -2 / -3 suffix
  ARITHMETIC               1  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures

------------------------------------------------------------

All scanned reports
Total scanned : 2180
Bad reports   : 49  (2.2%)

Issue breakdown:
  DCF_GAP                 31  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  STALE_PRICE             13  a newer completed session existed before the report date
  DUPLICATE               11  same ticker+type+date with a -2 / -3 suffix
  DERIVATION               1  a step of a $$ … $$ or $ … $ equation chain does not recompute (a = b that is false)
  ARITHMETIC               1  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures

Top 10 tickers by bad-report count:
  skhy            4 / 33   bad
  amd             3 / 51   bad
  amzn            3 / 60   bad
  grab            3 / 63   bad
  ktos            3 / 58   bad
  mrvl            3 / 30   bad
  pltr            3 / 59   bad
  sndk            3 / 15   bad
  tsla            3 / 51   bad
  vst             3 / 65   bad

CSV written → qa/bad_reports_2026-11-29.csv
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
| CSV | [llm_review_2026-11-29.csv](llm_review_2026-11-29.csv) |
| Full summary | [llm_review_2026-11-29.txt](llm_review_2026-11-29.txt) |

```

============================================================
Reports reviewed : 197
Mean score       : 4.09 / 5

Verdict breakdown (197 grounded):
  pass             119
  warn              60
  fail              18

Mean score by dimension:
  data_integrity   4.19
  completeness     4.55
  depth            4.09
  consistency      4.16
  language         4.64

Failed review (18):
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-11-28_openai.md
      → 報告中 Micron 的 TTM 營收達 $133.19B、營業利益率高達 74.6%（最新季度達 80.7%），屬明顯不合理且脫離記憶體製造業常態的失真數據。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-11-29_openai.md
      → 記憶體製造商 MU 之 TTM 營收 $133.19B（YoY +256.3%）、營業利益率達 74.6% 且最新季度達 80.7%，嚴重背離半導體記憶體產業現實與合理營運規模。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-11-28_openai.md
      → 報告列示記憶體製造商之「TTM 營業利益率 74.5%」與單季「79.7%」，數值明顯脫離半導體產業合理常態。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-11-29_openai.md
      → 報告引用的財務數據極不合理，記憶體製造商出現 TTM 營業利益率 74.5%、淨利率 70.1% 及最新一季營收年增 327.9% 等脫離產業現實的失真數據。
  sndk         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/sndk/fundamental_analysis_2026-11-28_openai.md
      → 報告引用記憶體製造商達到 TTM 毛利率 80.0% 與最新一季營業利益率 79.6%（TTM 營業利益率 72.5%），完全背離記憶體產業現實且屬明顯不合理數字。
  amzn         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/amzn/market_news_2026-11-28_gemini.md
      → 報告將感恩節線上銷售寫成「7.1 億美元」，但所列來源標題明確為「$7.1B」，金額相差十倍。
  ant          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/ant/market_news_2026-11-29_gemini.md
      → 報告稱「Anthropic（ANT）與通用汽車（GM）即將被納入 Nasdaq-100」；GM 在 NYSE 上市，不符合 Nasdaq-100 的上市交易所資格，屬明確重大事實錯誤。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-11-28_gemini.md
      → 同為 2026-11-27 的行情，報告一處稱 MU 上漲「4.29%」，另一處稱單日大漲「19%」，兩者與交付收盤價 646.95 的行情敘述互相衝突。
  nvda         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/nvda/market_news_2026-11-28_gemini.md
      → 報告將「黃仁勳在辭任執行長引發市場震動僅 11 天後」於 11 月 23 日復職這項極重大且異常的事件當作既定事實，卻未區分傳聞與確認資訊，核心分析因此有嚴重可信度風險。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-11-29_gemini.md
      → 報告多處宣稱「Anthropic 與通用汽車（GM）將納入」那斯達克 100；Anthropic 為非上市公司、GM 在紐約證券交易所上市，與指數成分資格不符，屬重大數據錯誤。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-11-28_gemini.md
      → 報告稱每日買回約「70 萬股」、股價「119.5 美元」，同時稱每日買回金額達「5.81 億美元」；按報告所列股價計算，70 萬股約為 8,365 萬美元，金額明顯不符。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-11-29_gemini.md
      → 「營業利益率達到傲人的 80%」是極不合理的公司獲利數字，並被多處用作估值與週期判斷的核心依據。
  soxq         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/soxq/market_news_2026-11-28_gemini.md
      → 報告日期為 2026-11-28，卻將「2026 年 12 月 95 USD 看漲期權」解讀為「未來兩年」的布局，期限明顯不符。
  soxx         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/soxx/market_news_2026-11-28_gemini.md
      → 報告將「黃仁勳重新出任輝達執行長」當作市場轉折事件；黃仁勳原本即持續擔任輝達執行長，這項關鍵事實錯誤使相關行情因果分析失去基礎。
  soxx         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/soxx/market_news_2026-11-29_gemini.md
      → 報告多次稱「黃仁勳重返輝達擔任執行長」並將其作為股價反彈催化劑；此說法與他持續擔任輝達執行長的事實不符，屬重大新聞事實錯誤。
  spcx         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/spcx/market_news_2026-11-28_gemini.md
      → 報告將「FCC 正式核准」部署「高達 100 萬顆」軌道數據中心衛星當作已確定事實，屬極重大且需嚴格核實的監管與數量主張。
  spcx         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/spcx/market_news_2026-11-29_gemini.md
      → 報告將「FCC 正式批准高達 100 萬顆衛星」當作確定事實，並據此宣稱商業化進程開啟；如此巨大的核准數量屬重大且高度可疑的數字主張，報告未呈現任何限制或條件。
  uber         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/uber/market_news_2026-11-29_gemini.md
      → 併購金額前後相差十倍：報告多處寫「148 億美元」及「$14.8 Billion」，但深度分析第 1 節卻寫「14.8 億美元收購案」。

CSV written → qa/llm_review_2026-11-29.csv (78 row(s))
```

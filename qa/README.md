# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-12-15 |
| Bad reports, last 2 days | 53  (42.7%) |
| Bad reports, all scanned | 338 |
| CSV | [bad_reports_2026-12-15.csv](bad_reports_2026-12-15.csv) |
| Full summary | [summary_2026-12-15.txt](summary_2026-12-15.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-12-14, 2026-12-15)
Total scanned : 124
Bad reports   : 53  (42.7%)

Issue breakdown:
  STORE_MISMATCH          43  the close the report was given is not the committed price store's close for that date
  DCF_GAP                 17  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  VALUATION_OVERRIDE       1  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)

------------------------------------------------------------

All scanned reports
Total scanned : 3299
Bad reports   : 338  (10.2%)

Issue breakdown:
  DCF_GAP                184  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE               98  same ticker+type+date with a -2 / -3 suffix
  STORE_MISMATCH          47  the close the report was given is not the committed price store's close for that date
  STALE_PRICE             19  a newer completed session existed before the report date
  RR_MISMATCH              9  a stated R/R matches neither target from its own entry/stop
  VALUATION_OVERRIDE       6  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)
  ARITHMETIC               6  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  RR_TOO_LOW               5  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price
  DERIVATION               2  a step of a $$ … $$ or $ … $ equation chain does not recompute (a = b that is false)

Top 10 tickers by bad-report count:
  ktos           23 / 92   bad
  amd            22 / 84   bad
  pltr           22 / 92   bad
  vst            22 / 98   bad
  tsla           21 / 84   bad
  amzn           20 / 93   bad
  mrvl           20 / 47   bad
  sndk           20 / 32   bad
  skhy           13 / 50   bad
  grab           12 / 96   bad

CSV written → qa/bad_reports_2026-12-15.csv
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
| CSV | [llm_review_2026-12-15.csv](llm_review_2026-12-15.csv) |
| Full summary | [llm_review_2026-12-15.txt](llm_review_2026-12-15.txt) |

```

============================================================
Reports reviewed : 208
Mean score       : 4.06 / 5

Verdict breakdown (208 grounded):
  pass             120
  warn              72
  fail              16

Mean score by dimension:
  data_integrity   4.14
  completeness     4.51
  depth            4.02
  consistency      4.14
  language         4.60

Failed review (16):
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-14_openai.md
      → 第 3.3 節宣稱 TTM 營業利益率達 74.6%、最新季度營業利益率達 80.7%，對記憶體製造商而言屬極度不合理之捏造數據。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-15_openai.md
      → 報告宣稱記憶體製造商 TTM 營業利益率達 74.6%、最新季度營業利益率達 80.7% 且毛利率達 80.7%，為極度不合理的虛假數據。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-14_openai.md
      → 報告宣稱「最新一季營業利益率 74.5%」與「TTM 淨利率 70.1%」，對記憶體製造商而言數值明顯脫離現實且極度不合理。
  amd          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/amd/market_news_2026-12-15_gemini.md
      → 市場規模換算錯誤：報告將 AI 加速 HPC 平台市場 2026 年數字寫為「43.62 億美元」，但所列新聞標題為「$43.62 Billion」，正確換算應為 436.2 億美元；摘要與深度分析均重複此錯誤。
  ant          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/ant/market_news_2026-12-15_gemini.md
      → 資料中心租約金額前後矛盾：報告寫「1.9 億美元（1.9 Billion USD）」，但「1.9 Billion」等於 19 億美元，且其他段落也寫「19 億美元」。
  crwv         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/crwv/market_news_2026-12-15_gemini.md
      → 報告多處稱「Anthropic」將加入 Nasdaq-100 並取代 CoreWeave；Anthropic 並非公開上市公司，這項指數成分股敘述明顯不可信，且是報告核心新聞之一。
  meta         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/meta/market_news_2026-12-15_gemini.md
      → 報告稱 META 於 2026-12-14 收盤價為「660.80 美元」，與可信流水線提供的收盤價 659.1400146484375 不符。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-14_gemini.md
      → 報告將「高達 15% 的庫藏股回購」描述為可能規模及防禦支撐，卻未說明 15% 的計算基礎；若指股份或市值比例，規模極不合理，足以誤導投資判斷。
  nbis         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/nbis/market_news_2026-12-15_gemini.md
      → 報告稱前瞻市銷率「3.0 倍」低於「五年平均的 11 倍」，但 Nebius 現有業務自 2024 年分拆、更名後才形成，未說明可比歷史口徑，使這項估值基準的可信度存疑。
  nu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/nu/market_news_2026-12-15_gemini.md
      → 單季獲利數字前後相差十倍：摘要稱「1.1 億美元」，深度分析稱「1.1 億美元」，但新聞標題列為「Record $1.1 Billion Quarter」，應釐清是 1.1 億或 11 億美元。
  orcl         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/orcl/market_news_2026-12-15_gemini.md
      → Tepper 持股數量前後相差 100 倍：洞察稱「1.25 萬股」，新聞標題則稱「1.25 Million Oracle Shares」，數據抽取或轉述明顯不一致。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-14_gemini.md
      → 報告將「Anthropic 將於 12 月 21 日正式納入」納斯達克100當作已確定事件，但未交代上市與指數資格；Anthropic 若仍為未上市公司，便不可能作為指數成分股，這是核心新聞的重大可信度疑慮。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-15_gemini.md
      → 報告稱「AI 獨角獸 Anthropic 預計於 12 月 21 日正式納入指數成分」及「納入 QQQ」；未上市的私人公司不符合納斯達克 100 指數成分資格，這是重大事實錯誤。
  rklb         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/rklb/market_news_2026-12-14_gemini.md
      → 報告將「FCC 正式批准 SpaceX 部署多達 100 萬顆 AI 衛星」當作已完成的監管決定，屬重大且高度可疑的事實陳述。
  robo         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/robo/market_news_2026-12-14_gemini.md
      → Robo Taxi 新聞標題寫「USD 17.55 Bn」，正文卻多次寫「17.55 億美元」，兩者相差十倍，核心市場規模數字互相矛盾。
  spcx         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/spcx/market_news_2026-12-14_gemini.md
      → 同一電網升級承諾前後不一：正文稱「3.6 億美元」，風險段落卻寫「36 億美元」，相差十倍。

CSV written → qa/llm_review_2026-12-15.csv (88 row(s))
```

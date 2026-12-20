# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-12-20 |
| Bad reports, last 2 days | 19  (19.0%) |
| Bad reports, all scanned | 384 |
| CSV | [bad_reports_2026-12-20.csv](bad_reports_2026-12-20.csv) |
| Full summary | [summary_2026-12-20.txt](summary_2026-12-20.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-12-19, 2026-12-20)
Total scanned : 100
Bad reports   : 19  (19.0%)

Issue breakdown:
  DCF_GAP                 14  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE                5  same ticker+type+date with a -2 / -3 suffix

------------------------------------------------------------

All scanned reports
Total scanned : 3633
Bad reports   : 384  (10.6%)

Issue breakdown:
  DCF_GAP                236  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE              127  same ticker+type+date with a -2 / -3 suffix
  STALE_PRICE             19  a newer completed session existed before the report date
  ARITHMETIC               9  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  RR_MISMATCH              9  a stated R/R matches neither target from its own entry/stop
  STORE_MISMATCH           8  the close the report was given is not the committed price store's close for that date
  VALUATION_OVERRIDE       7  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)
  RR_TOO_LOW               5  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price
  DERIVATION               2  a step of a $$ … $$ or $ … $ equation chain does not recompute (a = b that is false)

Top 10 tickers by bad-report count:
  ktos           27 / 102  bad
  amd            26 / 94   bad
  pltr           26 / 102  bad
  vst            26 / 108  bad
  amzn           25 / 103  bad
  mrvl           25 / 52   bad
  sndk           25 / 37   bad
  tsla           25 / 94   bad
  skhy           16 / 55   bad
  grab           15 / 106  bad

CSV written → qa/bad_reports_2026-12-20.csv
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
| CSV | [llm_review_2026-12-20.csv](llm_review_2026-12-20.csv) |
| Full summary | [llm_review_2026-12-20.txt](llm_review_2026-12-20.txt) |

```

============================================================
Reports reviewed : 156
Mean score       : 4.09 / 5

Verdict breakdown (156 grounded):
  pass              95
  warn              42
  fail              19

Mean score by dimension:
  data_integrity   4.09
  completeness     4.58
  depth            4.12
  consistency      4.18
  language         4.63

Failed review (19):
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-19_openai.md
      → 報告第 3.3 節與第 1.0 節稱 Micron「TTM 營業利益率 79.7%」與「毛利率 80.7%」，為記憶體製造業極度不合理的失真數據。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-20_openai.md
      → 報告出現嚴重荒謬且虛構的財務數據，宣稱 Micron TTM 營收達「$183.16B」且營業利益率達「79.7%」，遠超其歷史與半導體製造業常態。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-19_openai.md
      → 第 1.0 與 3.3 節稱「TTM 營業利益率 74.5%」與「TTM 淨利率 70.1%」，對記憶體製造商而言數值明顯不合理且失真。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-20_openai.md
      → 第 1.0 與 3.3 節引用的 TTM 營業利益率高達 74.5%、淨利率 70.1%，對於記憶體製造業而言屬於極端不合理且不可信的數據。
  sndk         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/sndk/fundamental_analysis_2026-12-19_openai.md
      → 報告第 3.3 節宣稱記憶體製造商 SNDK「最新一季營業利益率 79.6%」及「毛利率 80.0%」，命中評分指引明訂之荒謬數據範例。
  2330.tw      market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/2330.tw/market_news_2026-12-19_gemini.md
      → 報告稱 Q1 FY2026 業績於「2026 年 12 月 17 日」發布，與台積電日曆年度會計年度的第一季時序不符。
  3008.tw      market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/3008.tw/market_news_2026-12-19_gemini.md
      → 公司概覽把「隱形眼鏡」列為核心產品，並稱拓展至「光纖雷射、太空通訊及先進電池材料」，與大立光主要精密光學鏡頭業務不符，包含明顯可疑的業務資訊。
  ant          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/ant/market_news_2026-12-20_gemini.md
      → 報告將 Anthropic 標示為「NASDAQ: ANT」，並稱股價為「155.07 美元」、即將納入 Nasdaq-100；Anthropic 並非可確認的上市公司，這使核心股價與指數納入敘事的數據基礎高度可疑。
  msft         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/msft/market_news_2026-12-19_gemini.md
      → 報告稱股價由「555.80 美元」跌至「452.15 美元」回檔「超過20%」及「24%」，但按所列數字計算跌幅約為18.65%，屬明確數字錯誤。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-19_gemini.md
      → 「第一季度營收達到創紀錄的 636 億美元」及「第二季度營收指引中位數為 680 億美元」遠超記憶體製造商合理的季度營收規模，核心財務數據可信度嚴重不足。
  onds         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/onds/market_news_2026-12-19_gemini.md
      → 2027 年營收目標出現十倍差異：新聞摘要引述「$1.1B revenue target for 2027」，深度分析卻寫「2027年達1.1億美元」，屬重大數字矛盾。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-19_gemini.md
      → 公司概覽稱「SK hynix Inc.（代碼：SKHY）成立於 1949 年」，此成立年份明顯錯誤，屬基本公司資料的重大數據誠信問題。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-20_gemini.md
      → 公司概覽稱 SK hynix「成立於 1949 年」，此成立年份錯誤，將公司歷史資料誤植。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-19_gemini.md
      → 報告引述 NAND 營業利益率「從 74% 降至 60%」並據此推論下行幅度溫和；對 NAND 製造商而言，此營業利益率數字極不合理，可能混淆了其他利潤率口徑，足以扭曲分析。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-20_gemini.md
      → 報告稱 NAND「營運利潤率（OPM）」將由 2026 年預估的 74% 降至 2028 年的 60%；對記憶體製造業而言，此 OPM 數值明顯不合理，削弱數據可信度。
  soxq         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/soxq/market_news_2026-12-20_gemini.md
      → 報告日期為 2026-12-20，所列 2027 年 7 月選擇權距到期約 7 個月，卻稱為「LEAPS」並聲稱此類合約通常由「長達 18 個月以上」的部位主導，期限描述明顯不符。
  spcx         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/spcx/market_news_2026-12-19_gemini.md
      → 報告在關鍵洞察及市場情緒中稱股價「在 171 美元附近」，但流水線提供的 2026-12-18 收盤價為 154.0，且報告價格欄也列 154.0，形成明確數據矛盾。
  wdc          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/wdc/market_news_2026-12-20_gemini.md
      → 公司概覽稱 WDC「與 Open Quantum Design 合作開發量子錯誤修正技術」，這項與報告所述硬碟業務關聯甚低的重大合作被當作事實陳述，可信度存疑。
  wqtm         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/wqtm/market_news_2026-12-20_gemini.md
      → Yahoo Finance 新聞列出的內容是選擇權圖表或歷史價格頁面，報告卻稱「市場出現大量」24 美元合約並推斷「機構投資人」建立部位，所列資料未提供足以支持這些交易量或投資人身分的數字。

CSV written → qa/llm_review_2026-12-20.csv (61 row(s))
```

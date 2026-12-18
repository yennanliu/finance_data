# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-12-18 |
| Bad reports, last 2 days | 26  (22.4%) |
| Bad reports, all scanned | 354 |
| CSV | [bad_reports_2026-12-18.csv](bad_reports_2026-12-18.csv) |
| Full summary | [summary_2026-12-18.txt](summary_2026-12-18.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-12-17, 2026-12-18)
Total scanned : 116
Bad reports   : 26  (22.4%)

Issue breakdown:
  DUPLICATE               16  same ticker+type+date with a -2 / -3 suffix
  DCF_GAP                 14  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error

------------------------------------------------------------

All scanned reports
Total scanned : 3500
Bad reports   : 354  (10.1%)

Issue breakdown:
  DCF_GAP                212  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE              122  same ticker+type+date with a -2 / -3 suffix
  STALE_PRICE             19  a newer completed session existed before the report date
  ARITHMETIC               9  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  RR_MISMATCH              9  a stated R/R matches neither target from its own entry/stop
  STORE_MISMATCH           8  the close the report was given is not the committed price store's close for that date
  VALUATION_OVERRIDE       6  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)
  RR_TOO_LOW               5  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price
  DERIVATION               2  a step of a $$ … $$ or $ … $ equation chain does not recompute (a = b that is false)

Top 10 tickers by bad-report count:
  ktos           25 / 98   bad
  amd            24 / 90   bad
  pltr           24 / 98   bad
  vst            24 / 104  bad
  amzn           23 / 99   bad
  mrvl           23 / 50   bad
  sndk           23 / 35   bad
  tsla           23 / 90   bad
  skhy           14 / 53   bad
  grab           13 / 102  bad

CSV written → qa/bad_reports_2026-12-18.csv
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
| CSV | [llm_review_2026-12-18.csv](llm_review_2026-12-18.csv) |
| Full summary | [llm_review_2026-12-18.txt](llm_review_2026-12-18.txt) |

```

============================================================
Reports reviewed : 176
Mean score       : 4.17 / 5

Verdict breakdown (176 grounded):
  pass             113
  warn              46
  fail              17

Mean score by dimension:
  data_integrity   4.24
  completeness     4.60
  depth            4.17
  consistency      4.27
  language         4.69

Failed review (17):
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-17_openai.md
      → 第 11.5 節列示「營業利益率 TTM 74.6%；最新季度 80.7%」與毛利率 80.7%，記憶體製造商出現高達 80% 之營業利益率，屬於嚴重背離產業常理的異常數據。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-18_openai.md
      → 報告第 3.3 節宣稱「單季營業利益率為 80.7%」且 TTM 營業利益率達「74.6%」，嚴重偏離記憶體製造商合理的利潤率水準。
  sndk         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/sndk/fundamental_analysis_2026-12-17_openai.md
      → 第 3.3 節與第 1.3 節列出 NAND 記憶體硬體製造商 TTM 毛利率達 80.0%、最新一季營業利益率達 79.6%，屬於明顯不合理之極端數據。
  amd          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/amd/market_news_2026-12-17_gemini.md
      → 報告多次稱富國銀行 650 美元目標價相對「現價」有約 43% 上行空間，但報告所列收盤價為 507.18 美元，按此計算上行約 28.2%，關鍵數字與算術不符。
  ant          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/ant/market_news_2026-12-18_gemini.md
      → 報告將 Anthropic 寫為「NASDAQ: ANT」，並稱已 IPO、納入 Nasdaq-100；Anthropic 並非已知的公開上市公司，這使報告的核心標的身分與上市事件具有重大可信度問題。
  goog         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/goog/market_news_2026-12-17_gemini.md
      → 報告將 267 美元描述為「52 週低點」，但新聞摘要所列 X 貼文稱 52 週低點為 255 美元、當時股價為 262 美元，關鍵價格資料互相矛盾。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-17_gemini.md
      → 報告稱美光毛利率「已超越 Sandisk 先前 85% 的水準」並多次以此作為分析前提；對記憶體製造商而言，此毛利率數字極不尋常，屬重大數據可信度疑慮。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-18_gemini.md
      → 報告稱單季營收「636 億美元」、毛利率「87%」及自由現金流「360 億美元」；對記憶體製造商而言，這組規模與獲利數字極不合理，構成重大數據誠信問題。
  nvda         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/nvda/market_news_2026-12-17_gemini.md
      → 報告引用「Jensen Huang returned as CEO」作為股價回檔敘事的一部分；黃仁勳長期擔任 NVIDIA 執行長，將其描述為「回任」是明顯錯誤的事實前提。
  rklb         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/rklb/market_news_2026-12-17_gemini.md
      → 積壓訂單金額有十倍差異：正文多處寫「3.6 億美元」，但所列新聞標題為「$3.6 Billion Backlog」，兩者口徑不一致。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-17_gemini.md
      → 公司概覽稱 SK hynix「最早成立於 1949 年」，公司沿革資訊錯誤，削弱報告基本事實可靠性。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-18_gemini.md
      → 公司概覽稱 SK hynix「最早成立於 1949 年」，這項公司基本資料錯誤，足以損害報告數據可信度。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-17_gemini.md
      → 報告多處將 SNDK 毛利率「從 30% 飆升至 85%」當作核心事實；對 NAND 記憶體業者而言，85% 毛利率明顯異常，報告未交代口徑或解釋，並據此延伸出獲利與估值結論。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-18_gemini.md
      → 報告多次稱美光營收年增「366%」，並據此推論 AI 出貨強勁；此公司整體營收增幅極不尋常，應先確認數字口徑，否則核心新聞分析的數據基礎不可靠。
  tsla         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/tsla/market_news_2026-12-17_gemini.md
      → 同一新聞的 SpaceX AI 部門第三季營收出現十倍差異：新聞標題寫「$7.56 Billion」，深度分析卻寫「7.56 億美元」。
  tsm          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/tsm/market_news_2026-12-17_gemini.md
      → 短期關注重點寫「德州 22.6 億美元建廠」，但報告其他處均稱 226 億美元，金額相差十倍，屬重大數字不一致。
  vti          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/vti/market_news_2026-12-18_gemini.md
      → 基金概覽將 VTI 稱為「Vanguard Morningstar Total Stock Market ETF」，基金名稱有誤。

CSV written → qa/llm_review_2026-12-18.csv (63 row(s))
```

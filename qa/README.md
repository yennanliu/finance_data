# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-12-17 |
| Bad reports, last 2 days | 53  (42.7%) |
| Bad reports, all scanned | 360 |
| CSV | [bad_reports_2026-12-17.csv](bad_reports_2026-12-17.csv) |
| Full summary | [summary_2026-12-17.txt](summary_2026-12-17.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-12-16, 2026-12-17)
Total scanned : 124
Bad reports   : 53  (42.7%)

Issue breakdown:
  STORE_MISMATCH          36  the close the report was given is not the committed price store's close for that date
  DCF_GAP                 17  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE                8  same ticker+type+date with a -2 / -3 suffix
  ARITHMETIC               3  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures

------------------------------------------------------------

All scanned reports
Total scanned : 3433
Bad reports   : 360  (10.5%)

Issue breakdown:
  DCF_GAP                203  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE              106  same ticker+type+date with a -2 / -3 suffix
  STORE_MISMATCH          43  the close the report was given is not the committed price store's close for that date
  STALE_PRICE             19  a newer completed session existed before the report date
  ARITHMETIC               9  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  RR_MISMATCH              9  a stated R/R matches neither target from its own entry/stop
  VALUATION_OVERRIDE       6  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)
  RR_TOO_LOW               5  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price
  DERIVATION               2  a step of a $$ … $$ or $ … $ equation chain does not recompute (a = b that is false)

Top 10 tickers by bad-report count:
  ktos           25 / 96   bad
  amd            24 / 88   bad
  pltr           24 / 96   bad
  amzn           23 / 97   bad
  tsla           23 / 88   bad
  vst            23 / 102  bad
  mrvl           22 / 49   bad
  sndk           22 / 34   bad
  grab           14 / 100  bad
  skhy           14 / 52   bad

CSV written → qa/bad_reports_2026-12-17.csv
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
| CSV | [llm_review_2026-12-17.csv](llm_review_2026-12-17.csv) |
| Full summary | [llm_review_2026-12-17.txt](llm_review_2026-12-17.txt) |

```

============================================================
Reports reviewed : 200
Mean score       : 4.08 / 5

Verdict breakdown (200 grounded):
  pass             120
  warn              63
  fail              17

Mean score by dimension:
  data_integrity   4.17
  completeness     4.54
  depth            4.04
  consistency      4.18
  language         4.64

Failed review (17):
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-16_openai.md
      → 數據存在極度不合理的幻覺：記憶體製造商 MU 的 TTM 營業利益率宣稱為 74.6%（營業利益 $99.34B、營收 $133.19B），且毛利率達 80.7%，明顯脫離半導體記憶體產業真實財務結構。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-17_openai.md
      → 第 3.3 節宣稱 TTM 營業利益率高達 74.6%、毛利率 80.7%（第 11.5 節甚至提及最新季度營業利益率 80.7%），嚴重背離記憶體產業真實財務結構。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-17_openai.md
      → 第 3.3 節宣稱「最新一季營業利益率 74.5%」及第 3.2 節「2026 Q3 營收年增 327.9%」，在半導體記憶體硬體製造業出現高達 74.5% 的單季營業利益率明顯脫離產業合理常態。
  sndk         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/sndk/fundamental_analysis_2026-12-16_openai.md
      → 報告列出 TTM 營業利益率 72.5%、最新季度 79.6% 及毛利率 80.0%，對於重資產 NAND 記憶體硬體製造商顯著不合產業常理
  ant          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/ant/market_news_2026-12-17_gemini.md
      → 報告將 170 億美元融資稱為「千億規模負債融資」，與全文反覆出現的「170 億美元」不符，存在明顯數量級錯誤。
  crwv         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/crwv/market_news_2026-12-16_gemini.md
      → 報告稱「Anthropic」將納入 Nasdaq-100，並稱其取代 CoreWeave；Anthropic 並非公開上市公司，不能作為該指數成分股，這使核心指數調整事件失真。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-16_gemini.md
      → 報告多次稱「市場共識預估 EPS 達 38.24 美元」，作為單季 EPS 數字極不合理，且被用作核心獲利論據。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-17_gemini.md
      → 報告稱美光毛利率「已超越 Sandisk 先前 85% 的水準」；美光毛利率高於 85% 是極不合理的重大數據主張。
  nvda         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/nvda/market_news_2026-12-16_gemini.md
      → 報告將 Oracle 融資寫為「15.7 億美元」，但新聞標題及 X 貼文寫的是「$15.7 billion」；兩者相差十倍，屬重大數字錯誤。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-16_gemini.md
      → HBM 市場預測把新聞標題中的「$12.56 Billion」及「$46.82 Billion」寫成「12.56 億美元」及「46.82 億美元」，金額均少算十倍。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-17_gemini.md
      → 報告多次稱 DRAM 價格「今年飆漲 322%」，對整體 DRAM 報價而言數值極不尋常，卻據此推導超級週期延續，構成重大數據可信度疑慮。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-17_gemini.md
      → 報告多處稱 Sandisk 毛利率從 30% 升至「85%」，並以此推論其獲利能力；對 NAND 儲存製造商而言，此數字極不合理，構成重大數據誠信疑慮。
  sofi         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sofi/market_news_2026-12-17_gemini.md
      → 內部人售股金額前後矛盾：摘要稱「價值約 155 萬美元」，但關鍵洞察及深度分析稱「1.55 萬美元」，相差 100 倍。
  soxq         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/soxq/market_news_2026-12-16_gemini.md
      → 報告稱 2027 年 7 月到期賣權是「長達一年半以上」的遠期合約；以 2026 年 12 月 15 日為基準，距到期約七個月，期限描述明顯錯誤。
  tsm          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/tsm/market_news_2026-12-16_gemini.md
      → 德州投資金額有十倍換算錯誤：正文多處寫「22.6 億至 23 億美元」，但新聞標題寫「$22.6 Billion」及「$23 Billion」，兩者不一致。
  vst          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/vst/market_news_2026-12-16_gemini.md
      → 報告將「至 2030 年約 108 GW」描述為「新增約 108 GW 的電力需求」，把預計需求規模表述成新增量，可能重大扭曲核心需求數據。
  wqtm         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/wqtm/market_news_2026-12-17_gemini.md
      → 報告把「05 / 100」轉述為「市場看跌分數高達 95%」，但該指標分數不能直接換算成 95% 看跌，屬於新增且無根據的數字。

CSV written → qa/llm_review_2026-12-17.csv (80 row(s))
```

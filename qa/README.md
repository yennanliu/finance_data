# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-12-14 |
| Bad reports, last 2 days | 18  (14.5%) |
| Bad reports, all scanned | 292 |
| CSV | [bad_reports_2026-12-14.csv](bad_reports_2026-12-14.csv) |
| Full summary | [summary_2026-12-14.txt](summary_2026-12-14.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-12-13, 2026-12-14)
Total scanned : 124
Bad reports   : 18  (14.5%)

Issue breakdown:
  DCF_GAP                 16  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  RR_MISMATCH              2  a stated R/R matches neither target from its own entry/stop

------------------------------------------------------------

All scanned reports
Total scanned : 3232
Bad reports   : 292  (9.0%)

Issue breakdown:
  DCF_GAP                174  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE               98  same ticker+type+date with a -2 / -3 suffix
  STALE_PRICE             19  a newer completed session existed before the report date
  RR_MISMATCH              9  a stated R/R matches neither target from its own entry/stop
  ARITHMETIC               6  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  VALUATION_OVERRIDE       5  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)
  RR_TOO_LOW               5  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price
  STORE_MISMATCH           4  the close the report was given is not the committed price store's close for that date
  DERIVATION               2  a step of a $$ … $$ or $ … $ equation chain does not recompute (a = b that is false)

Top 10 tickers by bad-report count:
  ktos           21 / 90   bad
  amd            20 / 82   bad
  pltr           20 / 90   bad
  vst            20 / 96   bad
  amzn           19 / 91   bad
  mrvl           19 / 46   bad
  sndk           19 / 31   bad
  tsla           19 / 82   bad
  skhy           13 / 49   bad
  grab           12 / 94   bad

CSV written → qa/bad_reports_2026-12-14.csv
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
| CSV | [llm_review_2026-12-14.csv](llm_review_2026-12-14.csv) |
| Full summary | [llm_review_2026-12-14.txt](llm_review_2026-12-14.txt) |

```

============================================================
Reports reviewed : 208
Mean score       : 4.04 / 5

Verdict breakdown (208 grounded):
  pass             118
  warn              73
  fail              17

Mean score by dimension:
  data_integrity   4.14
  completeness     4.52
  depth            4.00
  consistency      4.14
  language         4.62

Failed review (17):
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-13_openai.md
      → 第 1.3 節與第 3.3 節列示 TTM 營業利益率「74.6%」與毛利率「80.7%」，記憶體晶圓製造商出現此等利潤率顯著脫離產業常理與合理範疇。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-14_openai.md
      → 報告出現嚴重不合理的財務數據，宣稱記憶體製造商 MU 最新單季營業利益率達 80.7% 且 TTM 營業利益率達 74.6%，脫離產業現實。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-13_openai.md
      → 報告出現不合常理的財務數字，例如第 1.3 節與第 3.3 節宣稱最新季度營業利益率高達 74.5% 及 TTM 毛利率 77.4%，嚴重偏離記憶體製造業常態。
  sndk         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/sndk/fundamental_analysis_2026-12-13_openai.md
      → 第 3.3 節與 11.5 節引用的「最新一季營業利益率 79.6%」及「TTM 營業利益率 72.5%」，對周期性記憶體製造商而言屬於極不合理且失真的數據。
  0050         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/0050/market_news_2026-12-13_gemini.md
      → 報告稱 12 月 11 日盤中低點為「86.45 元」，但同時列出當日收盤價「86.15 元」；收盤價低於所稱盤中低點，數據互相矛盾。
  2330.tw      market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/2330.tw/market_news_2026-12-13_gemini.md
      → 報告將「2026-12-07」列為「Q1 FY2026 earnings call transcript」日期；台積電 2026 年第一季已於 3 月結束，將第一季財報電話會議列在 12 月，時間線明顯不合理。
  amd          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/amd/market_news_2026-12-13_gemini.md
      → 報告將 AMD 與李飛飛新創公司的「82 億美元 AI 合約」描述為已敲定且能鎖定未來出貨，但對一家新創公司而言此合約規模極不尋常，並據此推演營收支撐，核心數字可信度不足。
  crwv         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/crwv/market_news_2026-12-14_gemini.md
      → 核心事件稱「Anthropic 將於 12 月 21 日正式納入納斯達克 100 指數」，又將其稱為「生成式 AI 獨角獸」並使用「$ANT」；報告未交代其已成為合資格上市證券，這使整份分析的關鍵前提存在重大可信度疑點。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-13_gemini.md
      → 報告將「350 億美元」回購授權與「回購至多 15% 的流通股」並列；以報告引用的股價 756.75 美元計，350 億美元約可買回 4,600 萬股，與 15% 的說法明顯不相稱。
  orcl         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/orcl/market_news_2026-12-13_gemini.md
      → 報告把「2,880 億美元的額外租賃承諾已計入風險溢價」延伸成 Oracle 實際承擔「高達 2,880 億美元」租賃承諾及表外槓桿，混淆定價分析與公司承諾金額。
  rklb         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/rklb/market_news_2026-12-14_gemini.md
      → 報告將「FCC 近期正式批准 SpaceX 高達 100 萬顆 AI 衛星」作為既成事實並據此推導產業需求，這項重大數字與監管結論缺乏可靠支撐，可能混淆申請與核准。
  robo         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/robo/market_news_2026-12-14_gemini.md
      → Robo Taxi 市場數字單位自相矛盾：報告寫「17.55 億美元（USD 17.55 Bn）」；17.55 億是 1.755 billion，與 17.55 billion 相差十倍。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-13_gemini.md
      → 將 Solidigm 退出「450 億美元紐約半導體建廠案」及股價回檔「1.52%」作為重大事實與因果分析，存在明顯的公司／專案辨識疑點，削弱關鍵新聞的數據可信度。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-14_gemini.md
      → 報告兩度稱「記憶體市場規模長期上看 2 兆美元」，把該數字直接當作記憶體市場規模，量級明顯不合理，疑似混淆了更廣泛的 AI 或半導體市場。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-13_gemini.md
      → 報告多處將「約 80% 的毛利率」描述為 Sandisk 合約底價可保障的毛利率能見度，對 NAND 儲存業務而言數值明顯不合理，且被用作核心利多。
  spcx         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/spcx/market_news_2026-12-14_gemini.md
      → 電網升級承諾金額前後不一：關鍵洞察稱「3.6 億美元」，市場情緒則稱「36 億美元」，相差十倍。
  wdc          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/wdc/market_news_2026-12-14_gemini.md
      → 公司概覽稱 WDC「與 Open Quantum Design 展開量子糾錯技術合作」，此項與報告其餘硬碟業務內容無關且高度可疑，構成重大事實可信度疑慮。

CSV written → qa/llm_review_2026-12-14.csv (90 row(s))
```

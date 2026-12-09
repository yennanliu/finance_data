# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-12-09 |
| Bad reports, last 2 days | 49  (39.5%) |
| Bad reports, all scanned | 271 |
| CSV | [bad_reports_2026-12-09.csv](bad_reports_2026-12-09.csv) |
| Full summary | [summary_2026-12-09.txt](summary_2026-12-09.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-12-08, 2026-12-09)
Total scanned : 124
Bad reports   : 49  (39.5%)

Issue breakdown:
  STORE_MISMATCH          38  the close the report was given is not the committed price store's close for that date
  DCF_GAP                 14  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  ARITHMETIC               1  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  RR_TOO_LOW               1  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price

------------------------------------------------------------

All scanned reports
Total scanned : 2897
Bad reports   : 271  (9.4%)

Issue breakdown:
  DCF_GAP                130  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE               98  same ticker+type+date with a -2 / -3 suffix
  STORE_MISMATCH          38  the close the report was given is not the committed price store's close for that date
  STALE_PRICE             19  a newer completed session existed before the report date
  ARITHMETIC               5  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  RR_MISMATCH              5  a stated R/R matches neither target from its own entry/stop
  RR_TOO_LOW               5  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price
  VALUATION_OVERRIDE       4  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)
  DERIVATION               2  a step of a $$ … $$ or $ … $ equation chain does not recompute (a = b that is false)

Top 10 tickers by bad-report count:
  ktos           17 / 80   bad
  amd            16 / 72   bad
  vst            16 / 86   bad
  tsla           15 / 72   bad
  amzn           14 / 81   bad
  grab           14 / 84   bad
  mrvl           14 / 41   bad
  pltr           14 / 80   bad
  sndk           14 / 26   bad
  skhy           13 / 44   bad

CSV written → qa/bad_reports_2026-12-09.csv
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
| CSV | [llm_review_2026-12-09.csv](llm_review_2026-12-09.csv) |
| Full summary | [llm_review_2026-12-09.txt](llm_review_2026-12-09.txt) |

```

============================================================
Reports reviewed : 208
Mean score       : 3.99 / 5

Verdict breakdown (208 grounded):
  pass             118
  warn              66
  fail              24

Mean score by dimension:
  data_integrity   4.09
  completeness     4.51
  depth            3.99
  consistency      4.12
  language         4.62

Failed review (24):
  ant          fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/ant/fundamental_analysis_2026-12-09_openai.md
      → 報告存在嚴重數據失真與幻覺，如第 2.1 節稱 Anthropic 市值 $1.56T 且流通股數 7.73B，以及第 5.1 節淨利出現 -$23.29B 荒謬數值。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-08_openai.md
      → 財務數據極度失真且不合理，記憶體製造商之 TTM 毛利率達 80.7%、營業利益率達 74.6%，完全偏離產業常態。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-09_openai.md
      → 報告引用之記憶體製造商利潤率嚴重脫離現實，第 3.3 節宣稱「最新季度營業利益率為 80.7%」與「TTM 營業利益率 74.6%」，毛利率亦高達 80.7%，屬典型捏造不合理數據。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-08_openai.md
      → 報告引用極端且不合理的財務數據，如第 1.0 與 3.3 節稱「最新一季營業利益率 74.5%」，對記憶體製造商而言顯著脫離產業常態。
  sndk         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/sndk/fundamental_analysis_2026-12-08_openai.md
      → 第 3.3 節與第 1.3 節列出「最新季度營業利益率為 79.6%」與「TTM 營業利益率 72.5%」，記憶體硬體製造業出現近 80% 營業利益率屬明顯不合理的失真數據。
  0050         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/0050/market_news_2026-12-08_gemini.md
      → 報告將0050與006208合計「超過 3 兆元」的基金規模直接說成京元電「超過 3 兆元被動資金的集體拋售」，把總資產規模誤當成該次換股交易金額，嚴重誇大數據。
  2330.tw      market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/2330.tw/market_news_2026-12-08_gemini.md
      → 報告稱「2026 年會計年度第一季」財報，並引用「法說會逐字稿（發布時間：2026-12-07）」；台積電採曆年制，第一季財報通常於該季結束後公布，將其列為 12 月最新財報存在重大時間線疑點。
  amzn         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/amzn/market_news_2026-12-08_gemini.md
      → 報告多次將「自 2029 年起斥資 20 億美元建造 5,000 顆衛星群」作為已確認計畫及商業化依據；此投資規模與衛星數量明顯不相稱，屬重大數據可信度疑慮。
  amzn         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/amzn/market_news_2026-12-09_gemini.md
      → 報告稱 Amazon「自 2029 年起投入 20 億美元打造 5,000 顆衛星網路」，但未清楚區分已核准計畫、規劃與報導推測，且此規模與金額組合高度可疑，構成重大數據可信度疑慮。
  ant          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/ant/market_news_2026-12-08_gemini.md
      → 報告將 Anthropic 標示為「NASDAQ: ANT」，並以「ANT 股價 115.68 美元」及「17 位分析師」共識目標價作為上市股票數據；這些核心上市與行情陳述高度可疑，足以動搖整份分析的數據基礎。
  ant          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/ant/market_news_2026-12-09_gemini.md
      → 報告將「IPO 成功募資達 810 億美元」及「市值一度逼近 9,050 億美元」作為已確立事實；這些數字規模極端，報告未提供足以支撐其可信度的脈絡，構成重大數據誠信疑慮。
  goog         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/goog/market_news_2026-12-09_gemini.md
      → OCR 市場規模被寫成「16.8 億美元」至「56.8 億美元」，但所列新聞標題為 16.8 Billion 至 56.8 Billion，中文換算少了 10 倍。
  meta         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/meta/market_news_2026-12-08_gemini.md
      → 澳洲青少年帳號數量前後矛盾：報告多處寫「150 萬」或「1.5M」，但深度分析寫成「1.5 億（1.5M）」，中文數字與括號數字相差 100 倍。
  mrvl         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mrvl/market_news_2026-12-08_gemini.md
      → 客製化 AI 加速器市場規模前後不一：新聞標題寫 2025 年「$15.7 Billion」，正文卻寫「15.7 億美元」，兩者相差 10 倍。
  mrvl         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mrvl/market_news_2026-12-09_gemini.md
      → 報告稱機構持股比例為「74.3%」，同時列出「總投資額達 175.3B 美元」；此金額與所述持股比例及報告股價 146.79 美元所隱含的市值量級明顯不相稱，構成重大數據可信度疑慮。
  msft         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/msft/market_news_2026-12-09_gemini.md
      → 報告多次稱「OpenAI 在上一季度約佔微軟營收的 11%」及「OpenAI 佔微軟上季銷售額約 11%」，但未釐清這個比例的計算口徑，且作為重大營收集中度數字可信度不足。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-09_gemini.md
      → 公司概覽將美光四大事業群列為「Cloud Memory、Core Data Center、Mobile and Client、Automotive and Embedded」，分類名稱與美光通常採用的事業群架構不符，核心
  orcl         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/orcl/market_news_2026-12-09_gemini.md
      → 同一筆 Project Jupiter 聯貸在多處寫為「180 億美元」，但市場情緒負面因素中寫成「18 億美元」，金額相差十倍。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-09_gemini.md
      → 公司概覽稱 SK hynix「成立於 1949 年」，其公司沿革事實錯誤，損害基本資料可信度。
  spcx         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/spcx/market_news_2026-12-08_gemini.md
      → 深度分析稱「近期股價收於 132.01 美元」，與可信流水線紀錄提供的 2026-12-07 收盤價 128.2 不符。

CSV written → qa/llm_review_2026-12-09.csv (90 row(s))
```

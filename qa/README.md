# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-12-23 |
| Bad reports, last 2 days | 30  (25.4%) |
| Bad reports, all scanned | 366 |
| CSV | [bad_reports_2026-12-23.csv](bad_reports_2026-12-23.csv) |
| Full summary | [summary_2026-12-23.txt](summary_2026-12-23.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-12-22, 2026-12-23)
Total scanned : 118
Bad reports   : 30  (25.4%)

Issue breakdown:
  DCF_GAP                 17  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE               12  same ticker+type+date with a -2 / -3 suffix
  RR_MISMATCH              2  a stated R/R matches neither target from its own entry/stop
  ARITHMETIC               1  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  VALUATION_OVERRIDE       1  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)
  STALE_PRICE              1  a newer completed session existed before the report date

------------------------------------------------------------

All scanned reports
Total scanned : 1577
Bad reports   : 366  (23.2%)

Issue breakdown:
  DCF_GAP                226  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE              128  same ticker+type+date with a -2 / -3 suffix
  RR_MISMATCH             11  a stated R/R matches neither target from its own entry/stop
  ARITHMETIC               9  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  STORE_MISMATCH           8  the close the report was given is not the committed price store's close for that date
  RR_TOO_LOW               5  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price
  STALE_PRICE              4  a newer completed session existed before the report date
  VALUATION_OVERRIDE       4  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)

Top 10 tickers by bad-report count:
  ktos           26 / 48   bad
  amd            25 / 47   bad
  pltr           25 / 47   bad
  vst            25 / 47   bad
  amzn           24 / 47   bad
  tsla           24 / 47   bad
  mrvl           23 / 23   bad
  sndk           23 / 23   bad
  grab           14 / 47   bad
  nvda           13 / 47   bad

CSV written → qa/bad_reports_2026-12-23.csv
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
| CSV | [llm_review_2026-12-23.csv](llm_review_2026-12-23.csv) |
| Full summary | [llm_review_2026-12-23.txt](llm_review_2026-12-23.txt) |

```

============================================================
Reports reviewed : 184
Mean score       : 4.08 / 5

Verdict breakdown (184 grounded):
  pass             113
  warn              50
  fail              21

Mean score by dimension:
  data_integrity   4.17
  completeness     4.57
  depth            4.11
  consistency      4.25
  language         4.65

Failed review (21):
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-22_openai.md
      → 報告出現嚴重失真的營運數據，如「TTM 營收 $183.16B」與「TTM 營業利益率 79.7%」，完全背離記憶體製造業的合理財務現實。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-23_openai.md
      → 報告出現記憶體製造商極端不合理的獲利能力數字，如「TTM 營業利益率 79.7%」與最新季度「82.9%」，嚴重脫離產業現實。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-23_openai.md
      → 報告引用之 TTM 營業利益率 74.5% 及 2026 Q3 單季營業利益率 79.7%（KRW 83.33T/104.62T）明顯脫離記憶體製造業之合理常態。
  sndk         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/sndk/fundamental_analysis_2026-12-22_openai.md
      → 第 1.2 節與第 11.5 節列出最新季度營業利益率「79.6%」及毛利率「80.0%」，對記憶體硬體製造商而言嚴重背離產業現實與商業常理。
  2330.tw      market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/2330.tw/market_news_2026-12-22_gemini.md
      → 報告稱「2026 年 12 月 18 日發布的 2026 會計年度第一季法說會」；台積電採曆年制，第一季法說會不可能在該年度 12 月才舉行，核心新聞的期間與日期明顯不可信。
  crwv         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/crwv/market_news_2026-12-23_gemini.md
      → 股價數據互相衝突：報告標示 2026-12-22 收盤價為 52.27 美元，卻又稱當日股價「下跌 6.73% 至 51.17 美元」，與提供的收盤價不符。
  mrvl         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mrvl/market_news_2026-12-23_gemini.md
      → 報告將「成功獲得美國 NIST…後量子密碼學安全認證」寫成明確事實，並據此推導技術護城河；但把後量子標準或加密模組驗證概括為公司取得 NIST 後量子安全認證，且連結至「AI 輔助密碼分析」，有明顯概念混淆與誇大。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-22_gemini.md
      → 新聞清單轉述 X 貼文稱「季度營收 63.6 billion」且「年增 360%」；此營收規模與美光業務量級明顯不符，屬重大數據可信度疑慮。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-23_gemini.md
      → 報告引用「單季營收 63.6 billion」及「年增 360%」，數字規模極不合理，屬重大數據誠信疑慮。
  onds         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/onds/market_news_2026-12-22_gemini.md
      → 報告把「美國陸軍選擇 DZYNE」直接當作 Ondas 的利多，並稱其「驗證了 Ondas 旗下技術」及「將直接挹注公司」；但文中未交代 DZYNE 與 Ondas 的關係，核心合約歸屬因此可能被錯誤連結。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-22_gemini.md
      → 報告稱那斯達克 100 指數納入「Anthropic」並分析其「股價」及納入後表現；Anthropic 並非上市公司，這項核心新聞與相關價格敘述不可信。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-23_gemini.md
      → 報告多處稱「QQQ 成分股調整正式納入」及「指數納入」金百利克拉克（Kimberly-Clark）；該公司在 NYSE 上市，不符合 Nasdaq-100 的 Nasdaq 上市資格要求，屬重大成分資訊錯誤。
  robo         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/robo/market_news_2026-12-22_gemini.md
      → 報告稱 2027 年 1 月 15 日到期的買權是「跨度約一年的遠期合約（LEAPS 屬性）」；以報告日期 2026-12-22 計，距到期僅約 24 天，期限描述明顯錯誤。
  robo         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/robo/market_news_2026-12-23_gemini.md
      → 報告引用股價「71.48 美元」，與流水線提供的 2026-12-22 收盤價「71.31」不符。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-22_gemini.md
      → 公司概覽稱「SK hynix Inc.（代碼：SKHY）成立於 1949 年」；此成立年份錯誤，SK hynix 的前身創立於 1983 年，屬於明確的基本事實錯誤。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-23_gemini.md
      → 公司概覽稱 SK hynix「成立於 1949 年」；此成立年份錯誤，屬重要公司基本資料失實。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-23_gemini.md
      → 報告將「889 億美元在手訂單」描述為公司總市值的「91%」，並據此推論未來 1 至 3 年營收與現金流有高度保障；此訂單金額對 NAND 儲存公司的規模極不尋常，且將 backlog 直接視為可轉化營收的強保證，構成重
  wdc          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/wdc/market_news_2026-12-22_gemini.md
      → 報告稱 WDC「2026 年全年漲幅仍維持在約 80%」，但同一份報告列出的 2026-12-20 新聞標題稱其「今年只上漲 112%」，兩者在相隔數日的期間內明顯不一致。
  wdc          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/wdc/market_news_2026-12-23_gemini.md
      → 公司概覽稱 Western Digital「正與 Open Quantum Design 合作開發量子錯誤修正技術及相關系統」；這項與報告所述 HDD 業務無明確關聯的重大合作主張高度可疑，降低了報告的事實可信度。
  wqtm         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/wqtm/market_news_2026-12-22_gemini.md
      → 報告日期為 2026-12-22，但合約代碼「WQTM261218C00032000」及「WQTM261218C00025000」指向 2026-12-18 到期；報告卻將其描述為未來到期風險，並列為後續關注標的。

CSV written → qa/llm_review_2026-12-23.csv (71 row(s))
```

# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-12-28 |
| Bad reports, last 2 days | 14  (13.9%) |
| Bad reports, all scanned | 438 |
| CSV | [bad_reports_2026-12-28.csv](bad_reports_2026-12-28.csv) |
| Full summary | [summary_2026-12-28.txt](summary_2026-12-28.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-12-27, 2026-12-28)
Total scanned : 101
Bad reports   : 14  (13.9%)

Issue breakdown:
  DCF_GAP                 12  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  RR_TOO_LOW               2  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price

------------------------------------------------------------

All scanned reports
Total scanned : 1912
Bad reports   : 438  (22.9%)

Issue breakdown:
  DCF_GAP                281  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE              133  same ticker+type+date with a -2 / -3 suffix
  RR_MISMATCH             13  a stated R/R matches neither target from its own entry/stop
  STALE_PRICE             11  a newer completed session existed before the report date
  ARITHMETIC               9  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  STORE_MISMATCH           8  the close the report was given is not the committed price store's close for that date
  RR_TOO_LOW               8  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price
  VALUATION_OVERRIDE       5  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)

Top 10 tickers by bad-report count:
  ktos           31 / 58   bad
  amd            30 / 57   bad
  pltr           30 / 57   bad
  tsla           30 / 57   bad
  vst            30 / 57   bad
  amzn           29 / 57   bad
  mrvl           28 / 28   bad
  sndk           28 / 28   bad
  grab           23 / 57   bad
  nvda           13 / 57   bad

CSV written → qa/bad_reports_2026-12-28.csv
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
| CSV | [llm_review_2026-12-28.csv](llm_review_2026-12-28.csv) |
| Full summary | [llm_review_2026-12-28.txt](llm_review_2026-12-28.txt) |

```

============================================================
Reports reviewed : 163
Mean score       : 4.08 / 5

Verdict breakdown (163 grounded):
  pass              98
  warn              47
  fail              18

Mean score by dimension:
  data_integrity   4.15
  completeness     4.55
  depth            4.08
  consistency      4.25
  language         4.66

Failed review (18):
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-27_openai.md
      → 報告列出「TTM 營業利益率 79.7%」與「最新一季營業利益率 82.9%」，嚴重背離記憶體製造商合理獲利水準，屬明顯不合理之捏造數據。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-28_openai.md
      → 報告出現嚴重捏造且不合常理的財務數字：宣稱 Micron（MU）TTM 營收達「$183.16B」且年增「332.9%」、FY2026 營收達「$133.19B」，遠超該公司實際歷史規模。
  sndk         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/sndk/fundamental_analysis_2026-12-27_openai.md
      → 第 3.3 節出現記憶體儲存製造商「最新一季則為 79.6%」之營業利益率及第 7.1 節「毛利率（TTM） 80.0%」，數據明顯偏離半導體硬體製造業常態。
  2330.tw      market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/2330.tw/market_news_2026-12-27_gemini.md
      → 報告稱「2026 會計年度第一季法說會」於「12 月 23 日」公布；第一季尚未結束便發布該季業績，時間邏輯不成立，且此數據是報告核心論據。
  amd          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/amd/market_news_2026-12-27_gemini.md
      → 報告稱股價「近期交易價格已接近 490 美元」，但可信流水線紀錄的 2026-12-24 收盤價為 481.1，引用股價與基準不符。
  ant          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/ant/market_news_2026-12-28_gemini.md
      → 報告把 Anthropic 寫成「NASDAQ: ANT」，並多次把「IPO 五週後」及「2026 年 12 月 24 日收盤報 157.05 美元」當作既定事實；Anthropic 並非公開上市公司，核心股價與上市敘述
  mrvl         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mrvl/market_news_2026-12-27_gemini.md
      → 報告多次稱「Lumentum 與 Marvell 高達 1,150 億美元的交易案」，金額極不合理，疑似將小數或單位誤植，卻據此分析重大併購風險。
  mrvl         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mrvl/market_news_2026-12-28_gemini.md
      → 報告多次將「Lumentum 1,150 億美元收購案」及「Lumentum 與 Marvell 涉及的 1,150 億美元交易案」當作重大事實；此交易規模相對相關公司極不合理，且報告未能說清交易內容，構成重大數據可信度
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-27_gemini.md
      → 公司概覽將美光列為「雲端記憶體、核心資料中心、行動與客戶端、車用與嵌入式」四大部門，並稱其「積極開發」SiC 解決方案；這些業務描述與美光既有記憶體、儲存產品定位不符，疑有捏造或錯置。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-27_gemini.md
      → 報告稱「Anthropic（NASDAQ: ANT）」且股價「160 美元」、市值「2.1 兆美元」；Anthropic 並非 Nasdaq 上市公司，這些數字及上市身分屬重大失實。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-28_gemini.md
      → 報告稱「金百利克拉克……納入 QQQ」，但該公司在紐約證券交易所上市，與納斯達克 100 指數的上市資格不符，這項成分股事件及其後續分析不可信。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-27_gemini.md
      → 公司概覽稱 SK hynix「成立於 1949 年」，此公司沿革資訊錯誤，降低報告基本事實的可信度。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-28_gemini.md
      → 公司概覽稱 SK hynix「成立於 1949 年」；公司實際創立於 1983 年，屬明確的基本事實錯誤。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-27_gemini.md
      → 合約金額前後相差十倍：摘要寫「889 億美元（$88.9 Billion）」，但多處改寫為「88.9 億美元」，兩者不是同一數值。
  spcx         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/spcx/market_news_2026-12-27_gemini.md
      → 報告把「Space Exploration Technologies Corp.（SPCX.US）」當作已上市股票，並列出「155.15 美元」股價、「市值已達 2 兆美元」及「40 位華爾街分析師」等市場數據；Spac
  spcx         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/spcx/market_news_2026-12-28_gemini.md
      → 公司概覽將 SPCX 定義為「三大營運部門：太空（Space）、連網（Connectivity）與人工智慧（AI）」，後文又稱「AI 部門」；報告其餘內容僅描述 AI 願景與測試，將願景寫成現有營運部門，造成重大事實混淆
  wdc          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/wdc/market_news_2026-12-27_gemini.md
      → 報告將「69.2% 的利潤率」反覆當作 WDC 已實現的獲利數據，並據此推論其現金流與估值；此數字對硬碟製造商極不尋常，且報告未說明利潤率的口徑。
  wdc          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/wdc/market_news_2026-12-28_gemini.md
      → 報告多次將「69.2% 的毛利率」列為 WDC 的核心財務事實；對硬碟製造商而言此數值極不合理，且報告據此推導盈利韌性與估值重評，構成重大數據誠信風險。

CSV written → qa/llm_review_2026-12-28.csv (65 row(s))
```

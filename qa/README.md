# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-12-05 |
| Bad reports, last 2 days | 18  (17.8%) |
| Bad reports, all scanned | 203 |
| CSV | [bad_reports_2026-12-05.csv](bad_reports_2026-12-05.csv) |
| Full summary | [summary_2026-12-05.txt](summary_2026-12-05.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-12-04, 2026-12-05)
Total scanned : 101
Bad reports   : 18  (17.8%)

Issue breakdown:
  DCF_GAP                 11  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  STORE_MISMATCH           6  the close the report was given is not the committed price store's close for that date
  VALUATION_OVERRIDE       1  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)
  RR_MISMATCH              1  a stated R/R matches neither target from its own entry/stop
  RR_TOO_LOW               1  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price

------------------------------------------------------------

All scanned reports
Total scanned : 2629
Bad reports   : 203  (7.7%)

Issue breakdown:
  DUPLICATE               94  same ticker+type+date with a -2 / -3 suffix
  DCF_GAP                 94  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  STALE_PRICE             19  a newer completed session existed before the report date
  STORE_MISMATCH           8  the close the report was given is not the committed price store's close for that date
  VALUATION_OVERRIDE       4  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)
  ARITHMETIC               4  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  RR_MISMATCH              3  a stated R/R matches neither target from its own entry/stop
  RR_TOO_LOW               3  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price
  DERIVATION               2  a step of a $$ … $$ or $ … $ equation chain does not recompute (a = b that is false)

Top 10 tickers by bad-report count:
  ktos           12 / 72   bad
  0050           11 / 82   bad
  amd            11 / 64   bad
  skhy           11 / 40   bad
  vst            11 / 78   bad
  amzn           10 / 73   bad
  grab           10 / 76   bad
  mrvl           10 / 37   bad
  pltr           10 / 72   bad
  sndk           10 / 22   bad

CSV written → qa/bad_reports_2026-12-05.csv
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
| CSV | [llm_review_2026-12-05.csv](llm_review_2026-12-05.csv) |
| Full summary | [llm_review_2026-12-05.txt](llm_review_2026-12-05.txt) |

```

============================================================
Reports reviewed : 162
Mean score       : 4.06 / 5

Verdict breakdown (162 grounded):
  pass              97
  warn              46
  fail              19

Mean score by dimension:
  data_integrity   4.15
  completeness     4.56
  depth            4.05
  consistency      4.22
  language         4.65

Failed review (19):
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-04_openai.md
      → 記憶體製造商出現明顯不合理的極端利潤率，如第 3.3 節「毛利率 80.7%」及第 11.5 節「最新季營業利益率 80.7%」。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-05_openai.md
      → 報告捏造極度不合理的財務數據，包含「TTM 營收 $133.19B、TTM 成長 256.3%」與「TTM 營業利益率 74.6%（最新一季 80.7%）」，完全背離記憶體產業現實。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-05_openai.md
      → 報告第 1 章與第 3.3 節宣稱 TTM 營業利益率達 74.5%、淨利率達 70.1%，對於半導體記憶體製造商而言數值明顯失真且不合理。
  sndk         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/sndk/fundamental_analysis_2026-12-04_openai.md
      → 報告第 3.3 節與第 1.3 節宣稱「TTM 毛利率 80.0%」及「TTM 營業利益率 72.5%」（最新季度更達 79.6%），對記憶體儲存硬體製造商而言數值極端異常且背離產業常態。
  amzn         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/amzn/market_news_2026-12-05_gemini.md
      → 報告標示 2026-12-04 收盤價為 254.52 美元，但深度分析稱當日收報 252.76 美元，與可信流水線紀錄不符。
  ant          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/ant/market_news_2026-12-05_gemini.md
      → 報告稱公司於「11 月 19 日」公開上市，卻稱「12 月 15 日」即閉鎖期解禁，僅相隔 26 天，時間安排極不尋常，關鍵籌碼面數據可信度存疑。
  avav         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/avav/market_news_2026-12-05_gemini.md
      → 新聞清單中的 2026-12-04 X 貼文寫 AVAV 股價為「$105.68」，與可信流水線提供的 2026-12-04 收盤價 104.06 不符，構成數據誠信問題。
  goog         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/goog/market_news_2026-12-05_gemini.md
      → 報告稱「Anthropic 市值攀升至 1.7 兆美元」並以「市值」描述私人公司估值，數字極不合理且概念使用不當，卻當作重要事實推論。
  mrvl         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mrvl/market_news_2026-12-04_gemini.md
      → 報告將 Lumentum 交易的終止費列為「32 億至 58 億美元」，並據此判定為可能重創資產負債表的高風險；如此巨額費用明顯不尋常，屬核心風險數字，須先確認數字量級正確。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-05_gemini.md
      → Anthropic IPO 金額前後相差十倍：正文稱「93.5 億美元」，但引用標題寫「$93.5 Billion IPO」。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-04_gemini.md
      → 公司概覽稱「SK hynix Inc.（代碼：SKHY）成立於 1949 年」，公司成立年份明顯錯誤，損害基本資料可信度。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-05_gemini.md
      → 公司概覽稱 SK hynix「成立於 1949 年」；此年份錯誤，SK hynix 的前身 Hyundai Electronics 成立於 1983 年，屬明確的公司基本資料錯誤。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-04_gemini.md
      → 報告多次稱企業客戶採購「數百萬 Exabytes（EB）」級別 SSD，數量級明顯不合理，疑似把「many, many exabytes」誤譯為「數百萬」，並據此支撐核心論點。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-05_gemini.md
      → 報告多次稱「資料中心已佔整個 NAND 市場的 50%」且「未來更可能提升至 60%」，此市場占比明顯可疑，並被用作核心供需與獲利推論的依據，構成重大數據誠信疑慮。
  spcx         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/spcx/market_news_2026-12-05_gemini.md
      → 報告多次稱 Bernstein 預測 SPCX「2031 年營收可達 7,920 億美元」，此規模極不合理，疑有單位或位數錯誤，且報告未提供足以支撐此預測的推導。
  tsla         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/tsla/market_news_2026-12-04_gemini.md
      → 報告將「Anthropic 市值已達到 1.7 兆美元並超越特斯拉」寫成既成事實；此數字極不尋常，存在重大數據可信度疑慮。
  uber         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/uber/market_news_2026-12-04_gemini.md
      → 報告將「DoorDash Is Buying Instacart’s $37 Billion of Orders」解讀為 DoorDash 收購 Instacart，並稱「斥資收購 Instacart」及「吃下 Inst
  uber         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/uber/market_news_2026-12-05_gemini.md
      → 報告將「DoorDash 正進行收購 Instacart」當作已發生的交易事實，並多處據此推導競爭影響；但列出的新聞標題只提到「$37 Billion of Orders」，報告未能區分訂單規模與交易本身。
  vst          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/vst/market_news_2026-12-05_gemini.md
      → 專案金額有十倍錯誤：報告多處稱「2.3 億美元」，但同文摘要稱「23 億美元」，新聞標題亦標示「$2.3B」。

CSV written → qa/llm_review_2026-12-05.csv (65 row(s))
```

# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-12-24 |
| Bad reports, last 2 days | 17  (16.0%) |
| Bad reports, all scanned | 378 |
| CSV | [bad_reports_2026-12-24.csv](bad_reports_2026-12-24.csv) |
| Full summary | [summary_2026-12-24.txt](summary_2026-12-24.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-12-23, 2026-12-24)
Total scanned : 106
Bad reports   : 17  (16.0%)

Issue breakdown:
  DCF_GAP                 13  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  VALUATION_OVERRIDE       1  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)
  DUPLICATE                1  same ticker+type+date with a -2 / -3 suffix
  STALE_PRICE              1  a newer completed session existed before the report date
  RR_MISMATCH              1  a stated R/R matches neither target from its own entry/stop

------------------------------------------------------------

All scanned reports
Total scanned : 1644
Bad reports   : 378  (23.0%)

Issue breakdown:
  DCF_GAP                237  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE              129  same ticker+type+date with a -2 / -3 suffix
  RR_MISMATCH             11  a stated R/R matches neither target from its own entry/stop
  ARITHMETIC               9  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  STORE_MISMATCH           8  the close the report was given is not the committed price store's close for that date
  RR_TOO_LOW               5  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price
  STALE_PRICE              4  a newer completed session existed before the report date
  VALUATION_OVERRIDE       4  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)

Top 10 tickers by bad-report count:
  ktos           27 / 50   bad
  amd            26 / 49   bad
  pltr           26 / 49   bad
  vst            26 / 49   bad
  amzn           25 / 49   bad
  tsla           25 / 49   bad
  mrvl           24 / 24   bad
  sndk           24 / 24   bad
  grab           15 / 49   bad
  nvda           13 / 49   bad

CSV written → qa/bad_reports_2026-12-24.csv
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
| CSV | [llm_review_2026-12-24.csv](llm_review_2026-12-24.csv) |
| Full summary | [llm_review_2026-12-24.txt](llm_review_2026-12-24.txt) |

```

============================================================
Reports reviewed : 171
Mean score       : 4.07 / 5

Verdict breakdown (171 grounded):
  pass             101
  warn              47
  fail              23

Mean score by dimension:
  data_integrity   4.10
  completeness     4.54
  depth            4.08
  consistency      4.17
  language         4.65

Failed review (23):
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-23_openai.md
      → 報告第 3.3 節稱 TTM 營業利益率達 79.7%、毛利率達 84.6%，對記憶體製造業而言嚴重背離產業現實與合理財務常理。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-24_openai.md
      → 報告宣稱 Micron「TTM 營業利益率 79.7%」且最新一季達「82.9%」，對記憶體製造商而言屬極度不合理之異常數據。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-24_openai.md
      → 報告宣稱 SK hynix「TTM 營業利益率 74.5%」與「淨利率 70.1%」，對重資本週期的半導體記憶體製造商而言數據嚴重偏離常理與歷史常態。
  sndk         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/sndk/fundamental_analysis_2026-12-23_openai.md
      → 第 3.3 節列出「最新一季營業利益率為 79.6%」及「TTM 營業利益率 72.5%」，對於記憶體硬體產業而言獲利率嚴重脫離常理。
  2330.tw      market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/2330.tw/market_news_2026-12-23_gemini.md
      → 報告日期為「2026-12-23」，但新聞總覽引用「2026-12-24」的 ARK 新聞，並將其內容當作報告日已知資訊，時間順序不成立。
  avav         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/avav/market_news_2026-12-23_gemini.md
      → 報告稱「同業 Ondas 獲得陸軍 5 億美元反無人機訂單」，但列出的新聞標題指的是陸軍選擇 DZYNE，將合約歸給 Ondas 屬重大事實錯誤。
  crwv         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/crwv/market_news_2026-12-23_gemini.md
      → 同一交易日股價互相矛盾：報告稱「下跌 6.73% 至 51.17 美元」，又稱「收盤報 52.27 美元」，兩者均指 2026-12-22。
  meta         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/meta/market_news_2026-12-23_gemini.md
      → 報告將「Meta 已宣布將於 2027 年 1 月執行『1 拆 2』股票拆分計畫」當作已確定的重大公司事件及市場催化劑，屬高度可疑且可能捏造的核心事實，足以影響投資判斷。
  mrvl         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mrvl/market_news_2026-12-23_gemini.md
      → 報告多次宣稱 Marvell「成功獲得美國 NIST 後量子密碼學安全認證」，並據此推論形成技術護城河、取得政府標案優勢；將 NIST 的標準制定或特定模組驗證概括成產品安全認證，屬重大且可能失實的核心新聞主張。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-23_gemini.md
      → 報告引用社群貼文稱美光單季營收「$63.6 billion」且年增「+360%」，數字與美光營運規模明顯不符，卻被列為創紀錄業績。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-24_gemini.md
      → Apple 新聞標題寫「$8.5 billion」，正文卻多次寫「8.5 億美元」，金額相差十倍。
  nvda         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/nvda/market_news_2026-12-23_gemini.md
      → 報告將 SpaceX 於 2027 年採購「2,500 億美元」晶片、占輝達「7,000 億美元」預估營收近 36%作為核心催化劑；此單一客戶採購規模極端不合理，足以動搖數據可信度。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-23_gemini.md
      → 報告多處稱「金百利克拉克（Kimberly-Clark）」已納入 QQQ／那斯達克 100 指數；該公司在 NYSE 上市，這項成分股變更說法是重大事實錯誤。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-24_gemini.md
      → 報告多處稱金百利克拉克（KMB）已納入那斯達克 100 指數及 QQQ；KMB 在 NYSE 上市，不符合那斯達克 100 指數的 Nasdaq 上市資格，屬重大成分股事實錯誤。
  rklb         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/rklb/market_news_2026-12-23_gemini.md
      → 報告日期為 2026-12-23，流水線提供的當日收盤價為 57.395 美元，但深度分析稱股價「反彈 0.52% 至 56.53 美元」，構成同日股價數據不一致。
  robo         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/robo/market_news_2026-12-24_gemini.md
      → 報告稱 2027 年 1 月 15 日到期的買權是「距今約一年期」及「LEAPS」，但報告日期為 2026-12-24，距到期僅約 22 天，對衍生品期限的描述有重大錯誤。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-23_gemini.md
      → 公司概覽稱「SK hynix Inc.（代碼：SKHY）成立於 1949 年」，公司沿革資訊明顯錯誤，損及基本資料可信度。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-24_gemini.md
      → 公司概覽稱「成立於 1949 年」，SK hynix 的成立年份錯誤，屬明確公司基本資料錯誤。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-23_gemini.md
      → 報告多處稱在手訂單為「889 億美元」且占市值「91%」；88.9 billion 美元的積壓訂單對 SNDK 規模極不合理，並被當作核心利多反覆推導，屬重大數字可信度疑慮。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-24_gemini.md
      → 新聞標題寫「$88.9 Billion Backlog」，正文則稱「88.9 億美元」；兩者相差十倍，且報告據此反覆援引市值 91% 的比例，屬重大數字矛盾。

CSV written → qa/llm_review_2026-12-24.csv (70 row(s))
```

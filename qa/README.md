# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-12-22 |
| Bad reports, last 2 days | 14  (14.0%) |
| Bad reports, all scanned | 344 |
| CSV | [bad_reports_2026-12-22.csv](bad_reports_2026-12-22.csv) |
| Full summary | [summary_2026-12-22.txt](summary_2026-12-22.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-12-21, 2026-12-22)
Total scanned : 100
Bad reports   : 14  (14.0%)

Issue breakdown:
  DCF_GAP                 12  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  ARITHMETIC               1  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  RR_MISMATCH              1  a stated R/R matches neither target from its own entry/stop

------------------------------------------------------------

All scanned reports
Total scanned : 1510
Bad reports   : 344  (22.8%)

Issue breakdown:
  DCF_GAP                215  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE              116  same ticker+type+date with a -2 / -3 suffix
  RR_MISMATCH             10  a stated R/R matches neither target from its own entry/stop
  ARITHMETIC               9  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  STORE_MISMATCH           8  the close the report was given is not the committed price store's close for that date
  RR_TOO_LOW               5  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price
  STALE_PRICE              3  a newer completed session existed before the report date
  VALUATION_OVERRIDE       3  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)

Top 10 tickers by bad-report count:
  ktos           25 / 46   bad
  amd            24 / 45   bad
  pltr           24 / 45   bad
  vst            24 / 45   bad
  amzn           23 / 45   bad
  tsla           23 / 45   bad
  mrvl           22 / 22   bad
  sndk           22 / 22   bad
  grab           13 / 45   bad
  nvda           12 / 45   bad

CSV written → qa/bad_reports_2026-12-22.csv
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
| CSV | [llm_review_2026-12-22.csv](llm_review_2026-12-22.csv) |
| Full summary | [llm_review_2026-12-22.txt](llm_review_2026-12-22.txt) |

```

============================================================
Reports reviewed : 160
Mean score       : 4.03 / 5

Verdict breakdown (160 grounded):
  pass              95
  warn              43
  fail              22

Mean score by dimension:
  data_integrity   4.09
  completeness     4.55
  depth            4.05
  consistency      4.12
  language         4.61

Failed review (22):
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-21_openai.md
      → 報告數據嚴重荒謬且捏造，例如宣稱 MU「TTM 營收 $183.16B」、「TTM 營業利益率 79.7%」及「TTM 淨利 $126.94B」，完全脫離半導體記憶體產業真實財務規模。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-22_openai.md
      → 報告引用 TTM 營業利益率 79.7%、最新季 82.9% 及毛利率 84.6%，對記憶體製造商而言屬嚴重失真且脫離現實的荒謬數據。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-21_openai.md
      → 報告出現記憶體製造商不切實際的獲利數據，如「TTM 營業利益率 74.5%」與「TTM 淨利率 70.1%」，嚴重脫離半導體產業現實。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-22_openai.md
      → TTM 營業利益率高達 74.5%（費用率僅 2.9%）且市值標註 USD 926.39B，數字明顯背離記憶體製造業常理與公司實際規模。
  sndk         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/sndk/fundamental_analysis_2026-12-21_openai.md
      → 報告引用記憶體製造商最新一季營業利益率高達「79.6%」、TTM 營業利益率達「72.5%」及單季年增「377.9%」，數據嚴重脫離產業現實與合理營運常態。
  2330.tw      market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/2330.tw/market_news_2026-12-21_gemini.md
      → 報告將「2026 會計年度第一季法說會」標為「2026-12-18」，但台積電會計年度按曆年計，第一季不可能在同年 12 月才公布，核心財報新聞的季度與日期明顯錯置。
  6643.tw      market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/6643.tw/market_news_2026-12-22_gemini.md
      → 報告稱「本期（最近 14 天）無與 6643.TW 相關的可用新聞」，但未提供任何新聞事件或對無新聞情況的具體解讀，市場新聞分析內容有限。
  ant          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/ant/market_news_2026-12-22_gemini.md
      → 報告將 Anthropic, PBC 描述為股票代碼「ANT」的上市公司，並宣稱「11 月 IPO」及「正式納入那斯達克 100 指數」；核心上市身分與交易資訊高度可疑，足以使股價分析失去可信基礎。
  goog         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/goog/market_news_2026-12-22_gemini.md
      → 報告多處將 Google Cloud「5,610 億美元」積壓訂單當作核心事實；此規模相對雲端業務營收顯著偏大，數字可信度存疑，且支撐了多項後續結論。
  meta         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/meta/market_news_2026-12-22_gemini.md
      → 報告稱 Alphabet 自 2025 年 1 月以來發行「132 億美元」公司債，該數字相對其融資規模極不尋常，且被用作資本密集風險的重要依據，需核實。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-21_gemini.md
      → 「第一季營收達到 636.1 億美元」及「調整後毛利率達 87.0%」對美光而言極不合理，核心財務數字可信度不足。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-22_gemini.md
      → 新聞清單稱美光單季營收達「$63.6 billion」且年增「+360%」，數字與美光營運規模明顯不相稱，屬重大數據可信度問題。
  orcl         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/orcl/market_news_2026-12-22_gemini.md
      → 報告引用 X 貼文的「自 2025 年 1 月以來」科技巨頭「4,280 億美元」公司債及 Alphabet「132 億美元」發債數字，雖標為未經證實，仍將其納入債務風險論述，數字可信度存疑。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-21_gemini.md
      → 同一筆被動買盤數字前後矛盾：新聞標題稱「$18.7 Billion」，正文卻寫「約 18.7 億美元」，相差十倍。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-22_gemini.md
      → 報告稱「納入 Anthropic」且描述「Anthropic 納入首日股價即走跌」及「Why Anthropic Stock Is Down Today」；Anthropic 並非公開上市公司，不能以其股票身分成為 QQ
  rklb         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/rklb/market_news_2026-12-22_gemini.md
      → 報告多次稱 Rocket Lab 完成「與 Iridium 相關」的收購並獲 FCC 核准，但所列相關新聞標題只提及 Cerberus 與 Rocket Lab 完成太空實體收購，未支持 Iridium 這一核心交易描述
  robo         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/robo/market_news_2026-12-22_gemini.md
      → 報告稱 2027 年 1 月 15 日到期的買權是「跨度約一年的遠期合約（LEAPS 屬性）」，但報告日期為 2026-12-22，距到期僅約 24 天，期限判斷明顯錯誤。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-21_gemini.md
      → 公司概覽稱 SK 海力士「成立於 1949 年」；該公司前身 Hyundai Electronics 成立於 1983 年，這是明確的公司基本資料錯誤。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-22_gemini.md
      → 公司概覽稱 SK hynix「成立於 1949 年」；此成立年份錯誤，屬於明確的基本公司資料錯誤。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-21_gemini.md
      → 核心合約數字與報告列出的英文新聞標題相差十倍：標題寫「$88.9 Billion」及「$16.5 Billion」，內文卻稱「88.9 億美元」及「16.5 億美元」。

CSV written → qa/llm_review_2026-12-22.csv (65 row(s))
```

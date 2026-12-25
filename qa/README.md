# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-12-25 |
| Bad reports, last 2 days | 13  (12.4%) |
| Bad reports, all scanned | 390 |
| CSV | [bad_reports_2026-12-25.csv](bad_reports_2026-12-25.csv) |
| Full summary | [summary_2026-12-25.txt](summary_2026-12-25.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-12-24, 2026-12-25)
Total scanned : 105
Bad reports   : 13  (12.4%)

Issue breakdown:
  DCF_GAP                 13  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error

------------------------------------------------------------

All scanned reports
Total scanned : 1711
Bad reports   : 390  (22.8%)

Issue breakdown:
  DCF_GAP                248  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE              129  same ticker+type+date with a -2 / -3 suffix
  RR_MISMATCH             11  a stated R/R matches neither target from its own entry/stop
  ARITHMETIC               9  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  STORE_MISMATCH           8  the close the report was given is not the committed price store's close for that date
  STALE_PRICE              5  a newer completed session existed before the report date
  RR_TOO_LOW               5  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price
  VALUATION_OVERRIDE       4  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)

Top 10 tickers by bad-report count:
  ktos           28 / 52   bad
  amd            27 / 51   bad
  pltr           27 / 51   bad
  vst            27 / 51   bad
  amzn           26 / 51   bad
  tsla           26 / 51   bad
  mrvl           25 / 25   bad
  sndk           25 / 25   bad
  grab           16 / 51   bad
  nvda           13 / 51   bad

CSV written → qa/bad_reports_2026-12-25.csv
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
| CSV | [llm_review_2026-12-25.csv](llm_review_2026-12-25.csv) |
| Full summary | [llm_review_2026-12-25.txt](llm_review_2026-12-25.txt) |

```

============================================================
Reports reviewed : 170
Mean score       : 4.06 / 5

Verdict breakdown (170 grounded):
  pass             104
  warn              41
  fail              25

Mean score by dimension:
  data_integrity   4.12
  completeness     4.55
  depth            4.08
  consistency      4.21
  language         4.64

Failed review (25):
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-24_openai.md
      → 報告出現記憶體製造商極不合理的獲利數據，宣稱「TTM 營業利益率 79.7%」且最新一季達「82.9%」。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-25_openai.md
      → 報告列示「TTM 營業利益率 79.7%」及「最新季度為 82.9%」，記憶體製造商出現約 80% 之營業利益率極不合理。
  sndk         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/sndk/fundamental_analysis_2026-12-24_openai.md
      → 報告第 1 章與第 11.5 節出現「最新一季營業利益率 79.6%」與「TTM 營業利益率 72.5%」，記憶體硬體製造商出現近 80% 營業利益率，明顯背離產業真實財務常理與指引規範。
  2330.tw      market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/2330.tw/market_news_2026-12-24_gemini.md
      → 報告日期為「2026-12-24」，卻將「最新公布之 Q1 2026 法說會資訊」當作最新營運消息；截至該日期，Q2、Q3 資訊已先後公布，時效敘述具重大誤導性。
  ant          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/ant/market_news_2026-12-25_gemini.md
      → 報告將 Anthropic, PBC 標為「代碼：ANT」，並稱其「納入納斯達克 100 指數」及股價為「157.05 美元」；Anthropic 已知為非上市公司，這些核心上市與行情陳述構成重大數據誠信疑慮。
  avav         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/avav/market_news_2026-12-24_gemini.md
      → 新聞清單列出「AeroVironment Books $1.2 Billion」，正文卻稱 AVAV 斬獲「1.2 億美元訂單」；兩者相差十倍，且未釐清所指是否為同一事件。
  goog         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/goog/market_news_2026-12-24_gemini.md
      → 報告多次稱 Anthropic 估值達「2 兆美元」，並據此推論其持股是 Alphabet 市值的重要部分；此估值量級極不合理，卻被當成已成立的價值基礎。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-24_gemini.md
      → 報告列出 X 貼文所稱單季營收「$63.6 billion」、EPS「$39.93」、淨利「$47.2B」及毛利率「87%」；這組數字對記憶體製造商極不合理，雖標示為未證實傳聞，仍被納入市場焦點與分析。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-25_gemini.md
      → 報告列出「Q1 FY27」單季營收「$63.6B」及 Non-GAAP EPS「$39.93」，數字規模極不合理，屬重大數據可信度缺陷。
  nvda         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/nvda/market_news_2026-12-24_gemini.md
      → 報告將「SpaceX 計劃採購高達 2,500 億美元」及「佔輝達預估 7,000 億美元銷售額的約 36%」當作核心催化劑；如此巨額採購與銷售預估極不尋常，卻據此推導營收與客戶集中度影響，數字可信度不足。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-24_gemini.md
      → 報告稱「金百利克拉克（KMB）被納入那斯達克 100 指數及 QQQ 投資組合」；KMB 在紐約證券交易所上市，不符合納斯達克 100 指數的上市資格，屬重大事實錯誤。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-25_gemini.md
      → 報告稱 Anthropic（NASDAQ: ANT）「估值達到 2.1 兆美元」，並稱其反彈為 QQQ 投資人帶來回報；這項極端估值及其對 QQQ 的直接曝險說法高度可疑，卻被當成核心事實與指數上漲動能。
  robo         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/robo/market_news_2026-12-24_gemini.md
      → 報告稱 2027 年 1 月 15 日到期的買權「距今約一年期」並稱為「LEAPS」，但報告日期為 2026-12-24，距到期僅約 22 天，時間描述錯誤且影響衍生品分析。
  robo         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/robo/market_news_2026-12-25_gemini.md
      → 報告稱「ROBO 2027 年 1 月到期」買權是「長達數年的長天期 LEAPS」；以報告日期 2026-12-25 計，距到期僅數週，期限描述明顯錯誤。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-24_gemini.md
      → 公司概覽稱 SK hynix「成立於 1949 年」，與公司於 1983 年以 Hyundai Electronics 成立的歷史不符。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-25_gemini.md
      → 報告稱「100 億美元」約等於公司「兩週的利潤水準」，換算隱含年獲利約 2,600 億美元，數字明顯不合理。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-24_gemini.md
      → 合約積壓金額前後相差十倍：新聞標題寫「$88.9 Billion Backlog」，正文則稱「88.9 億美元」（即 $8.89 billion）。
  sofi         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sofi/market_news_2026-12-24_gemini.md
      → 報告把「56% 的借貸邊際貢獻率」進一步稱為借貸業務「貢獻絕大部分獲利來源」，混淆利潤率與獲利占比，並以此推導核心獲利地位。
  soxq         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/soxq/market_news_2026-12-25_gemini.md
      → 報告稱 2027 年 7 月到期選擇權是在為「未來 18 個月」定價；但報告日期為 2026-12-25，距 2027 年 7 月僅約 7 個月。
  soxx         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/soxx/market_news_2026-12-24_gemini.md
      → 報告列出「SOXX Jun 2027 685.000 put」，但報告股價為 143.13 美元；此履約價遠高於股價，屬深度價內賣權，不是報告所稱的長期價外合約。

CSV written → qa/llm_review_2026-12-25.csv (66 row(s))
```

# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-12-29 |
| Bad reports, last 2 days | 14  (13.6%) |
| Bad reports, all scanned | 450 |
| CSV | [bad_reports_2026-12-29.csv](bad_reports_2026-12-29.csv) |
| Full summary | [summary_2026-12-29.txt](summary_2026-12-29.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-12-28, 2026-12-29)
Total scanned : 103
Bad reports   : 14  (13.6%)

Issue breakdown:
  DCF_GAP                 13  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  RR_TOO_LOW               1  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price

------------------------------------------------------------

All scanned reports
Total scanned : 1979
Bad reports   : 450  (22.7%)

Issue breakdown:
  DCF_GAP                293  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE              133  same ticker+type+date with a -2 / -3 suffix
  RR_MISMATCH             13  a stated R/R matches neither target from its own entry/stop
  STALE_PRICE             11  a newer completed session existed before the report date
  ARITHMETIC               9  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  STORE_MISMATCH           8  the close the report was given is not the committed price store's close for that date
  RR_TOO_LOW               8  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price
  VALUATION_OVERRIDE       5  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)

Top 10 tickers by bad-report count:
  ktos           32 / 60   bad
  amd            31 / 59   bad
  pltr           31 / 59   bad
  tsla           31 / 59   bad
  vst            31 / 59   bad
  amzn           30 / 59   bad
  mrvl           29 / 29   bad
  sndk           29 / 29   bad
  grab           24 / 59   bad
  mu             13 / 30   bad

CSV written → qa/bad_reports_2026-12-29.csv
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
| CSV | [llm_review_2026-12-29.csv](llm_review_2026-12-29.csv) |
| Full summary | [llm_review_2026-12-29.txt](llm_review_2026-12-29.txt) |

```

============================================================
Reports reviewed : 167
Mean score       : 4.02 / 5

Verdict breakdown (167 grounded):
  pass              98
  warn              47
  fail              22

Mean score by dimension:
  data_integrity   4.12
  completeness     4.53
  depth            4.04
  consistency      4.14
  language         4.62

Failed review (22):
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-28_openai.md
      → 報告列出 Micron TTM 營收達「$183.16B」且年增「332.9%」、FY2026 營收達「$133.19B」，數據嚴重失真且背離記憶體產業與該公司實際營收規模。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-29_openai.md
      → 報告宣稱 MU 的 TTM 營業利益率達「79.7%」（最新一季達「82.9%」），嚴重脫離記憶體半導體製造業現實，屬典型數據幻覺。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-28_openai.md
      → 第 3.3 節「TTM 毛利率 77.4%、營業利益率 74.5%、淨利率 70.1%」對記憶體製造商而言嚴重失真，遠超合理產業常態。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-29_openai.md
      → 報告引用記憶體製造商「TTM 營業利益率 74.5%」與「淨利率 70.1%」，屬於極端不合常理的數據失真。
  sndk         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/sndk/fundamental_analysis_2026-12-28_openai.md
      → 報告出現明顯悖離記憶體製造業常理的極端數據，如第 3.3 節列出「最新一季營業利益率為 79.6%」與「毛利率（TTM）80.0%」。
  amd          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/amd/market_news_2026-12-29_gemini.md
      → 報告日期為「2026-12-29」，卻將「OpenAI 第四季度業績未達預期」當作已發生的結果；2026 年第四季度當時尚未結束，這使核心利空催化的時間與事實敘述不可信。
  ant          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/ant/market_news_2026-12-29_gemini.md
      → 報告將 Anthropic「正式納入那斯達克 100 指數」及 ANT 作為公開交易股票的情節當作既成事實，並以此作為分析核心，屬重大上市身份與市場事件的可信度疑慮。
  goog         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/goog/market_news_2026-12-29_gemini.md
      → 報告稱 Alphabet 持有的「SpaceX 與 Anthropic 等投資部位價值達約 3,650 億美元」，此持股價值明顯不合理，屬重大數據可信度問題。
  meta         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/meta/market_news_2026-12-29_gemini.md
      → TikTok 罰款金額前後相差十倍：文中寫「1.91 億歐元」，又標示「約 €1.91 billion」，造成重大數字與內部一致性錯誤。
  mrvl         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mrvl/market_news_2026-12-28_gemini.md
      → 報告多處將「Lumentum 1,150 億美元」交易當成重大既定事件並據此推導審批與股價影響；此交易規模及描述高度可疑，核心數據可信度不足。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-28_gemini.md
      → 報告稱美光「積極拓展用於先進封裝的碳化矽（SiC）解決方案」，並把持有 Wolfspeed「9.6% 被動股權」解讀為相關策略布局，對美光業務與 SiC 用途的描述存在重大事實疑慮。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-29_gemini.md
      → 報告稱美光至 2028 財年前可能回購「約 3000 億美元」股票，並稱相當於市值約 35%；如此短期內規模極大的回購數字明顯不合理，且被用作股價支撐論據。
  nbis         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/nbis/market_news_2026-12-29_gemini.md
      → 報告稱 NBIS「以約 278.8 億美元市值交易於 95.17 美元水平」；交付流程提供的 2026-12-28 收盤價為 93.86，股價數字不符。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-28_gemini.md
      → 報告稱 Anthropic（NASDAQ: ANT）股價為 160 美元、市值達 2.1 兆美元，並稱其為 QQQ 成分股；這些關鍵事實不可信，足以使主要分析失去可靠性。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-29_gemini.md
      → 報告多處寫美國貿易赤字為「-162.7 億美元」，但引用標題明載「-$162.7B」；換算應為「-1627 億美元」，相差十倍。
  rklb         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/rklb/market_news_2026-12-29_gemini.md
      → 報告多處將「80 億美元 Iridium 收購案」描述為已獲 FCC 批准並正式結案，並據此推導 Rocket Lab 已取得衛星通訊網絡及營收結構轉型；這項重大交易主張高度不可信，足以使核心分析失效。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-28_gemini.md
      → 公司概覽稱 SK hynix「成立於 1949 年」，公司沿革年份錯誤，屬明確事實錯誤。
  soxq         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/soxq/market_news_2026-12-29_gemini.md
      → 報告將 77.36 美元稱為近期／當前股價，但流水線提供的 2026-12-28 收盤價是 77.31 美元，兩者不一致。
  tsla         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/tsla/market_news_2026-12-29_gemini.md
      → 報告日期為 2026-12-29，卻稱特斯拉已在「12 月底截止日前」兌現 12 月 31 日銷售承諾；列出的新聞日期「2026-12-28」也早於截止日，時間順序不成立。
  vst          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/vst/market_news_2026-12-29_gemini.md
      → 報告將「賓夕法尼亞州的 960 MW 核能專案」及「12 座小型模組化反應爐」描述為 Amazon、Vistra、X-energy 共同推動，混淆了合作方與專案地點，是核心新聞事實錯誤。

CSV written → qa/llm_review_2026-12-29.csv (69 row(s))
```

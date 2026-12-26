# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-12-26 |
| Bad reports, last 2 days | 23  (21.9%) |
| Bad reports, all scanned | 411 |
| CSV | [bad_reports_2026-12-26.csv](bad_reports_2026-12-26.csv) |
| Full summary | [summary_2026-12-26.txt](summary_2026-12-26.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-12-25, 2026-12-26)
Total scanned : 105
Bad reports   : 23  (21.9%)

Issue breakdown:
  DCF_GAP                 13  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  STALE_PRICE              6  a newer completed session existed before the report date
  RR_MISMATCH              2  a stated R/R matches neither target from its own entry/stop
  VALUATION_OVERRIDE       1  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)
  DUPLICATE                1  same ticker+type+date with a -2 / -3 suffix
  RR_TOO_LOW               1  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price

------------------------------------------------------------

All scanned reports
Total scanned : 1778
Bad reports   : 411  (23.1%)

Issue breakdown:
  DCF_GAP                259  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE              130  same ticker+type+date with a -2 / -3 suffix
  RR_MISMATCH             13  a stated R/R matches neither target from its own entry/stop
  STALE_PRICE             11  a newer completed session existed before the report date
  ARITHMETIC               9  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  STORE_MISMATCH           8  the close the report was given is not the committed price store's close for that date
  RR_TOO_LOW               6  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price
  VALUATION_OVERRIDE       5  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)

Top 10 tickers by bad-report count:
  ktos           29 / 54   bad
  amd            28 / 53   bad
  pltr           28 / 53   bad
  tsla           28 / 53   bad
  vst            28 / 53   bad
  amzn           27 / 53   bad
  mrvl           26 / 26   bad
  sndk           26 / 26   bad
  grab           19 / 53   bad
  nvda           13 / 53   bad

CSV written → qa/bad_reports_2026-12-26.csv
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
| CSV | [llm_review_2026-12-26.csv](llm_review_2026-12-26.csv) |
| Full summary | [llm_review_2026-12-26.txt](llm_review_2026-12-26.txt) |

```

============================================================
Reports reviewed : 169
Mean score       : 4.05 / 5

Verdict breakdown (169 grounded):
  pass              99
  warn              47
  fail              23

Mean score by dimension:
  data_integrity   4.12
  completeness     4.55
  depth            4.05
  consistency      4.20
  language         4.64

Failed review (23):
  ant          fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/ant/fundamental_analysis_2026-12-25_openai.md
      → 第 8 章 DCF 估值核心小節（8.1 至 8.8）全部呈現「N/A」，未完成每股內在價值推導與敏感性分析。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-25_openai.md
      → 報告列示 MU「TTM 營業利益率 79.7%」與「毛利率（TTM）84.6%」，對記憶體製造商而言嚴重違背產業常態且不切實際。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-26_openai.md
      → 報告列示之 TTM 營收 $183.16B、營業利益率 79.7% 及毛利率 84.6% 嚴重背離記憶體產業現實與 Micron 實際營運規模，屬明顯不合理之捏造數據。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-25_openai.md
      → 報告出現嚴重脫離半導體製造現實的異常數據：宣稱 SK hynix『TTM 營業利益率 74.5%』及『TTM 淨利率 70.1%』，嚴重失真。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-26_openai.md
      → 報告引用的「TTM 營業利益率 74.5%」與「最新一季毛利率約 85.7%」嚴重脫離記憶體半導體製造業的合理常態。
  sndk         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/sndk/fundamental_analysis_2026-12-25_openai.md
      → 記憶體儲存製造商最新季度營業利益率達 79.6%、TTM 營業利益率達 72.5%，偏離記憶體產業合理的週期獲利常態。
  2330.tw      market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/2330.tw/market_news_2026-12-25_gemini.md
      → 報告稱「2026 年 12 月 23 日公布的法說會紀錄」包含「2026 年第一季」業績，時間順序不合理，且將其描述為近期營運訊息。
  3008.tw      market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/3008.tw/market_news_2026-12-26_gemini.md
      → 公司概覽將大立光業務描述為拓展至「光纖雷射、太空通訊產品及先進材料」，並稱產品涵蓋「音圈馬達」與「影像感測模組」，對公司業務範圍有明顯失實疑慮。
  ant          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/ant/market_news_2026-12-26_gemini.md
      → 報告多處將「九個月內虧損 1,040 億美元」當作確定財務數字；這是極端異常的規模，且未提供可理解的口徑或背景，數據可信度不足。
  goog         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/goog/market_news_2026-12-25_gemini.md
      → 報告稱 Anthropic 估值達「2.1 兆美元」，並以 Alphabet 持有「13.3% 股權」推導逾 2,700 億美元價值；這個估值數字極不合理，會重大扭曲資產價值分析。
  mrvl         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mrvl/market_news_2026-12-26_gemini.md
      → 報告多處稱 MRVL 與 Lumentum 交易價值「1,150 億美元」，金額極不合理，疑似將 115 億美元誤寫為 1,150 億美元，屬重大數據誠信問題。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-25_gemini.md
      → 新聞清單引用「Q1 FY27」營收「$63.6B」及 EPS「$39.93」，同時稱年增 366%；單季營收規模極不合理，足以動搖報告核心數據可信度。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-26_gemini.md
      → 公司概覽稱美光「積極研發應用於先進封裝的碳化矽（SiC）解決方案」，這不是美光已知的核心產品或業務，屬重大事實錯誤。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-25_gemini.md
      → 報告稱 Anthropic 為「NASDAQ: ANT」，並稱其「估值達到 2.1 兆美元」且為 QQQ 投資人帶來回報；將 Anthropic 描述為上市證券及 QQQ 曝險，屬重大且高度可疑的數據錯誤。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-26_gemini.md
      → 報告稱 Anthropic 為「NASDAQ:ANT」，並表示其「在那斯達克100指數中佔據顯著權重」及直接支撐 QQQ 淨值；Anthropic 並非公開上市的 Nasdaq-100 成分股，相關股價、權重與 ETF 
  robo         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/robo/market_news_2026-12-25_gemini.md
      → 報告將「2027 年 1 月到期」的買權稱為「長達數年的長天期 LEAPS」，但報告日期為 2026-12-25，該合約距到期僅數週，期限描述明顯錯誤。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-25_gemini.md
      → 報告多處稱「100 億美元」約等同 SK 海力士「兩週的利潤水準」，這隱含年利潤約 2,600 億美元，數字極不合理，嚴重影響數據誠信。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-26_gemini.md
      → 公司概覽稱 SK hynix「成立於 1949 年」，與其公司沿革不符，屬重大基本事實錯誤。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-26_gemini.md
      → 合約金額單位前後矛盾：「88.9 億美元」等於 8.89 billion 美元，但同段括號寫「$88.9 Billion」，相差十倍。
  sofi         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sofi/market_news_2026-12-25_gemini.md
      → 內部人售股金額多處寫成「1.55萬美元」，但所列新聞標題明確寫「Worth About $1.55M」；1.55M 應為 155 萬美元，金額相差 100 倍。

CSV written → qa/llm_review_2026-12-26.csv (70 row(s))
```

# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-12-07 |
| Bad reports, last 2 days | 17  (14.7%) |
| Bad reports, all scanned | 220 |
| CSV | [bad_reports_2026-12-07.csv](bad_reports_2026-12-07.csv) |
| Full summary | [summary_2026-12-07.txt](summary_2026-12-07.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-12-06, 2026-12-07)
Total scanned : 116
Bad reports   : 17  (14.7%)

Issue breakdown:
  DCF_GAP                 15  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  RR_MISMATCH              2  a stated R/R matches neither target from its own entry/stop
  RR_TOO_LOW               1  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price

------------------------------------------------------------

All scanned reports
Total scanned : 2763
Bad reports   : 220  (8.0%)

Issue breakdown:
  DCF_GAP                114  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE               98  same ticker+type+date with a -2 / -3 suffix
  STALE_PRICE             19  a newer completed session existed before the report date
  RR_MISMATCH              5  a stated R/R matches neither target from its own entry/stop
  VALUATION_OVERRIDE       4  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)
  ARITHMETIC               4  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  RR_TOO_LOW               4  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price
  DERIVATION               2  a step of a $$ … $$ or $ … $ equation chain does not recompute (a = b that is false)

Top 10 tickers by bad-report count:
  ktos           14 / 76   bad
  amd            13 / 68   bad
  skhy           13 / 42   bad
  vst            13 / 82   bad
  amzn           12 / 77   bad
  grab           12 / 80   bad
  mrvl           12 / 39   bad
  pltr           12 / 76   bad
  sndk           12 / 24   bad
  tsla           12 / 68   bad

CSV written → qa/bad_reports_2026-12-07.csv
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
| CSV | [llm_review_2026-12-07.csv](llm_review_2026-12-07.csv) |
| Full summary | [llm_review_2026-12-07.txt](llm_review_2026-12-07.txt) |

```

============================================================
Reports reviewed : 193
Mean score       : 4.04 / 5

Verdict breakdown (193 grounded):
  pass             110
  warn              64
  fail              19

Mean score by dimension:
  data_integrity   4.10
  completeness     4.51
  depth            3.99
  consistency      4.13
  language         4.61

Failed review (19):
  ant          fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/ant/fundamental_analysis_2026-12-07_openai.md
      → 第 8.1 節模型假設總表與第 8.8 節估值驗證整表充斥 'N/A' 佔位符，缺少實質估值推導。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-06_openai.md
      → 報告列出 MU 的「毛利率（TTM） 80.7%」與「營業利益率（TTM） 74.6%」（第 11.5 節更稱最新一季營業利益率達 80.7%），嚴重偏離記憶體製造業的合理獲利結構，屬極端不合理數據。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-07_openai.md
      → 報告出現明顯不合理的捏造財務數據，如宣稱記憶體製造商「TTM 營業利益率 74.6%」且「最新一季營業利益率 80.7%」，嚴重違背半導體產業真實財務常態。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-06_openai.md
      → 數據存在極度不合理之捏造：第 3.3 節宣稱 TTM 營收 KRW 269.34T、營業利益 KRW 200.66T，導致營業利益率高達 74.5%，遠脫離半導體記憶體製造業常理。
  sndk         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/sndk/fundamental_analysis_2026-12-06_openai.md
      → 第 3.3 與 7.1 節宣稱記憶體製造商 TTM 毛利率達 80.0%、營業利益率達 72.5%，數值嚴重脫離半導體記憶體產業常態與真實性。
  0050         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/0050/market_news_2026-12-06_gemini.md
      → 報告把「0050」與「006208」合計逾 3 兆元的資產規模，直接說成「超過 3 兆元被動資金的位移」；基金總資產不等於換股實際買賣金額，屬重大數量級誤導。
  2330.tw      market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/2330.tw/market_news_2026-12-06_gemini.md
      → 報告稱台積電於「2026 年 12 月 3 日」公布「2026 年第一季」法說資料；第一季財報不可能在同一年度 12 月才公布，這使關鍵業績資訊的日期與季度標示存在重大可信度疑慮。
  meta         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/meta/market_news_2026-12-07_gemini.md
      → 澳洲青少年帳號移除數字前後矛盾：摘要及多處寫「150 萬」，但深度分析寫「1.5 萬名」，相差 100 倍，屬重大數據錯誤。
  mrvl         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mrvl/market_news_2026-12-06_gemini.md
      → 公司概覽稱資料中心營收「2.65 億美元」，但新聞摘要與深度分析均稱「2.65 億美元」以外的 26.5 億美元，兩者相差 10 倍，核心營運數據互相矛盾。
  nbis         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/nbis/market_news_2026-12-07_gemini.md
      → 報告引用來源標題中的「$17.4 Billion Microsoft Deal」，卻多處寫成「17.4 億美元」；正確中文數量級應為 174 億美元，存在十倍換算錯誤。
  robo         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/robo/market_news_2026-12-07_gemini.md
      → 新聞標題稱市場規模為「USD 17.55 Bn」，正文卻寫「17.55 億美元」；兩者相差 10 倍，且錯誤數字在多處重複。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-06_gemini.md
      → 公司概覽稱「SK hynix Inc.（代碼：SKHY）成立於 1949 年」，公司沿革年份錯誤；SK hynix 前身 Hyundai Electronics 成立於 1983 年。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-07_gemini.md
      → 公司概覽稱 SK 海力士「最早成立於 1949 年」，與公司沿革不符；並稱其「跨足晶圓代工業務」，公司背景資訊有重大錯誤。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-06_gemini.md
      → 報告多處把「資料中心佔 NAND 市場比例已達半數」及「朝 60% 邁進」當作市場事實；這個占比明顯可疑，且未區分整體 NAND 市場與 Sandisk 自身產品組合，影響核心需求論述。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-07_gemini.md
      → 報告多處將「80% 的毛利率」描述為超大規模雲端合約支撐的高毛利成果，並據此推論產品壁壘與估值重估；對 NAND／SSD 業務而言此數字極不尋常，且未交代是特定合約、產品還是公司整體口徑，核心財務判斷因此不可靠。
  sofi         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sofi/market_news_2026-12-07_gemini.md
      → 公司概覽稱 SoFi 業務涵蓋「美國、拉丁美洲、加拿大及香港」，對其營運地域的描述明顯失實。
  spcx         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/spcx/market_news_2026-12-06_gemini.md
      → 報告將「2031 年營收可達 7,920 億美元」作為核心長期預測，數值極端且未交代支撐情境，重大影響報告可信度。
  spcx         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/spcx/market_news_2026-12-07_gemini.md
      → 報告將「華盛頓監管機構批准在太空設立 100 萬個 AI 資料中心」當作已確認的重大監管進展，這個極不尋常的數字缺乏可信的事件脈絡，足以動搖核心分析。
  vst          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/vst/market_news_2026-12-07_gemini.md
      → 核心專案金額前後相差 10 倍：新聞標題及摘要寫「$2.3B」或「23 億美元」，但深度分析與市場情緒段落寫「2.3 億美元」。

CSV written → qa/llm_review_2026-12-07.csv (83 row(s))
```

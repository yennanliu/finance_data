# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-12-11 |
| Bad reports, last 2 days | 42  (33.9%) |
| Bad reports, all scanned | 285 |
| CSV | [bad_reports_2026-12-11.csv](bad_reports_2026-12-11.csv) |
| Full summary | [summary_2026-12-11.txt](summary_2026-12-11.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-12-10, 2026-12-11)
Total scanned : 124
Bad reports   : 42  (33.9%)

Issue breakdown:
  STORE_MISMATCH          29  the close the report was given is not the committed price store's close for that date
  DCF_GAP                 15  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  RR_MISMATCH              2  a stated R/R matches neither target from its own entry/stop
  VALUATION_OVERRIDE       1  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)

------------------------------------------------------------

All scanned reports
Total scanned : 3031
Bad reports   : 285  (9.4%)

Issue breakdown:
  DCF_GAP                147  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE               98  same ticker+type+date with a -2 / -3 suffix
  STORE_MISMATCH          32  the close the report was given is not the committed price store's close for that date
  STALE_PRICE             19  a newer completed session existed before the report date
  RR_MISMATCH              7  a stated R/R matches neither target from its own entry/stop
  VALUATION_OVERRIDE       5  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)
  ARITHMETIC               5  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  RR_TOO_LOW               5  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price
  DERIVATION               2  a step of a $$ … $$ or $ … $ equation chain does not recompute (a = b that is false)

Top 10 tickers by bad-report count:
  ktos           19 / 84   bad
  amd            18 / 76   bad
  pltr           17 / 84   bad
  vst            17 / 90   bad
  amzn           16 / 85   bad
  mrvl           16 / 43   bad
  sndk           16 / 28   bad
  tsla           16 / 76   bad
  skhy           14 / 46   bad
  grab           12 / 88   bad

CSV written → qa/bad_reports_2026-12-11.csv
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
| CSV | [llm_review_2026-12-11.csv](llm_review_2026-12-11.csv) |
| Full summary | [llm_review_2026-12-11.txt](llm_review_2026-12-11.txt) |

```

============================================================
Reports reviewed : 208
Mean score       : 4.00 / 5

Verdict breakdown (208 grounded):
  pass             118
  warn              68
  fail              22

Mean score by dimension:
  data_integrity   4.12
  completeness     4.51
  depth            4.00
  consistency      4.12
  language         4.60

Failed review (22):
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-10_openai.md
      → 報告列出 FY2026 營業利益率 74.6%、最新季度營業利益率 80.7% 及毛利率 80.7%，對記憶體製造商而言屬明顯不合常理的失真數據。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-11_openai.md
      → 報告捏造極度脫離產業與公司常態的數據：宣稱 MU TTM 營收達 $133.19B、營業利益率達 74.6%、單季 YoY 達 379.3%。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-10_openai.md
      → 報告第 3.3 節最新一季營業利益率高達 74.5%、淨利率 70.1%，第 5.1 節 TTM 淨利竟達 KRW 188.90T（遠超全年營收常軌且與 FY2025 淨利 42.92T 脫節），數據明顯扭曲且不合理。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-11_openai.md
      → 報告引用記憶體製造商單季「營業利益率 74.5%」與 TTM 營業利益 200.66 兆韓元（占營收 74.5%），嚴重偏離半導體產業常理與合理獲利區間。
  sndk         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/sndk/fundamental_analysis_2026-12-10_openai.md
      → 報告第 3.3 節與第 1.3 節宣稱 TTM 毛利率達 80.0%、最新季營業利益率達 79.6%，顯著悖離記憶體製造業的產業實際常態與歷史水準。
  2330.tw      market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/2330.tw/market_news_2026-12-10_gemini.md
      → 報告將「2026-12-01」的 Q1 FY2026 財報電話會議記錄當作最新披露；Q1 已於年初結束，這個日期與季度披露時序明顯不符，令核心財報數字的可信度存疑。
  2330.tw      market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/2330.tw/market_news_2026-12-11_gemini.md
      → 報告稱「2026-12-01 法說會」公布「2026 年第一季」成果；台積電第一季為 1–3 月，將該季度法說會列在 12 月，時間脈絡不合理，足以動搖所列財報數字的可信度。
  amd          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/amd/market_news_2026-12-11_gemini.md
      → 報告對 AMD 於 2026-12-10 的股價表現互相矛盾：稱「單日重挫 7%」、「AMD 股價卻下跌 4%」，新聞標題又稱「AMD Stocks Rise 0.5%」，且未交代不同時段或計算口徑。
  ant          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/ant/market_news_2026-12-11_gemini.md
      → 報告稱股價由「97.17 美元」升至「116.2 美元」累計上漲「24%」，但按這兩個數字計算漲幅約為 19.6%。
  goog         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/goog/market_news_2026-12-11_gemini.md
      → 報告稱「分析師預期 Alphabet 2027 年營收可望年增 27%」，但所列 Motley Fool 新聞標題是預測 2027 年股價，未支持這項營收成長數字，存在重要數字誤述風險。
  mrvl         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mrvl/market_news_2026-12-10_gemini.md
      → 併購金額前後嚴重不一：摘要稱「百億美元級別」，深度分析又稱「110 億至 1,150 億美元」，相差逾十倍，足以誤導讀者理解交易規模。
  msft         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/msft/market_news_2026-12-11_gemini.md
      → 報告稱市場正以「19 倍本益比」評估微軟，並稱其處於「約 19 倍本益比」環境；所列新聞標題是「The Five-Year Assumption Behind Its 19x Earnings Multiple」，把五年
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-10_gemini.md
      → 回購金額前後矛盾：摘要及多處稱「352 億美元」，深度分析卻稱「35.2 億美元」，相差十倍。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-11_gemini.md
      → 公司概覽將美光的四個事業部列為「Cloud Memory Business Unit、Core Data Center Business Unit、Mobile and Client Business Unit、Auto
  nvda         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/nvda/market_news_2026-12-10_gemini.md
      → 報告將「黃仁勳年薪將削減至1美元」「放棄約1.89億美元未歸屬股權」及CFO獲2,025萬美元補償、1,500萬美元留任RSU等極端薪酬安排，連同相關治理風暴，作為已發生事實呈現；這些核心事件與數字的可信度高度可疑。
  nvda         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/nvda/market_news_2026-12-11_gemini.md
      → 報告列出 2026-12-10 股價「跌至 $128.23」，與流水線提供的同日收盤價 125.57 不符。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-11_gemini.md
      → 報告稱「QQQ 預計將於 12 月 21 日納入……Anthropic」，但未交代 Anthropic 已上市並符合納入指數的條件；若其仍為非上市公司，便不可能成為 QQQ 持股，這是足以影響核心新聞可信度的重大疑點。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-10_gemini.md
      → 公司概覽稱 SK hynix「成立於 1949 年」，與其通常記載的 1983 年成立年份不符，屬明確基本資料錯誤。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-11_gemini.md
      → 公司概覽稱「成立於 1949 年」；SK hynix 的公司前身 Hyundai Electronics 創立於 1983 年，這是明確的公司基本資料錯誤。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-10_gemini.md
      → 報告多處稱「TLC 512GB NAND 晶圓」並據此稱價格下跌 20.46%；NAND 現貨晶圓報價的容量單位應核對是否為 512Gb，GB/Gb 差異會造成重大數據誤讀。

CSV written → qa/llm_review_2026-12-11.csv (90 row(s))
```

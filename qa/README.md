# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-12-12 |
| Bad reports, last 2 days | 34  (27.4%) |
| Bad reports, all scanned | 286 |
| CSV | [bad_reports_2026-12-12.csv](bad_reports_2026-12-12.csv) |
| Full summary | [summary_2026-12-12.txt](summary_2026-12-12.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-12-11, 2026-12-12)
Total scanned : 124
Bad reports   : 34  (27.4%)

Issue breakdown:
  STORE_MISMATCH          17  the close the report was given is not the committed price store's close for that date
  DCF_GAP                 16  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  RR_MISMATCH              2  a stated R/R matches neither target from its own entry/stop
  VALUATION_OVERRIDE       1  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)
  ARITHMETIC               1  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures

------------------------------------------------------------

All scanned reports
Total scanned : 3098
Bad reports   : 286  (9.2%)

Issue breakdown:
  DCF_GAP                156  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE               98  same ticker+type+date with a -2 / -3 suffix
  STORE_MISMATCH          21  the close the report was given is not the committed price store's close for that date
  STALE_PRICE             19  a newer completed session existed before the report date
  RR_MISMATCH              7  a stated R/R matches neither target from its own entry/stop
  ARITHMETIC               6  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  VALUATION_OVERRIDE       5  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)
  RR_TOO_LOW               5  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price
  DERIVATION               2  a step of a $$ … $$ or $ … $ equation chain does not recompute (a = b that is false)

Top 10 tickers by bad-report count:
  amd            19 / 78   bad
  ktos           19 / 86   bad
  vst            19 / 92   bad
  pltr           18 / 86   bad
  amzn           17 / 87   bad
  mrvl           17 / 44   bad
  sndk           17 / 29   bad
  tsla           17 / 78   bad
  skhy           14 / 47   bad
  grab           12 / 90   bad

CSV written → qa/bad_reports_2026-12-12.csv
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
| CSV | [llm_review_2026-12-12.csv](llm_review_2026-12-12.csv) |
| Full summary | [llm_review_2026-12-12.txt](llm_review_2026-12-12.txt) |

```

============================================================
Reports reviewed : 208
Mean score       : 4.03 / 5

Verdict breakdown (208 grounded):
  pass             121
  warn              64
  fail              23

Mean score by dimension:
  data_integrity   4.12
  completeness     4.51
  depth            4.00
  consistency      4.14
  language         4.60

Failed review (23):
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-11_openai.md
      → 報告出現嚴重不合常理的失真數據：記憶體廠商 MU 的 TTM 營收被膨脹至 $133.19B、營業利益率達 74.6%、毛利率達 80.7%，單季 EPS 竟達 $32.85，遠脫離真實產業與公司基本面規模。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-12_openai.md
      → 報告第 3.3 節宣稱記憶體製造商 MU 之 TTM「毛利率 80.7%、營業利益率 74.6%」，嚴重脫離半導體記憶體產業常理與實際營運範疇。
  sndk         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/sndk/fundamental_analysis_2026-12-11_openai.md
      → 報告出現記憶體製造商不合理之極端獲利率，如最新季營業利益率達「79.6%」與 TTM「72.5%」，符合數據失真特徵。
  0050         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/0050/market_news_2026-12-12_gemini.md
      → 報告稱 12 月 11 日盤中最低為「86.45 元」，又稱當日收盤「86.15 元」；收盤價低於所稱盤中最低價，數據自相矛盾。
  2330.tw      market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/2330.tw/market_news_2026-12-11_gemini.md
      → 報告將「2026-12-01」的「Q1 FY2026 earnings call」當作近期第一季財報；台積電 FY2026 第一季為 2026 年 1 至 3 月，該日期與季度時序不符，核心新聞事件的日期或季度標示有重大
  2330.tw      market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/2330.tw/market_news_2026-12-12_gemini.md
      → 報告稱「2026 年 12 月 10 日」發布「Q1 FY2026」法說會並公布營收 359 億美元、毛利率 66.2% 等數據；第一季業績不應到同年 12 月才首次發布，事件日期與季度標示明顯不合理，相關數據可信度存疑
  amd          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/amd/market_news_2026-12-12_gemini.md
      → 報告將「李飛飛旗下 AI 新創公司」與 AMD「82 億美元」交易當作已簽署的大額訂單，並據此推論營收能見度；對單一新創而言金額極大，報告也未交代交易期間、承諾性質或認列條件，核心數字可信度存疑。
  ant          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/ant/market_news_2026-12-11_gemini.md
      → 報告稱股價由「97.17 美元」升至「116.2 美元」累計上漲「24%」，但按這兩個數字計算漲幅約為 19.6%。
  goog         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/goog/market_news_2026-12-11_gemini.md
      → 報告稱「2027 年營收可望年增 27%」，但所列 Motley Fool 文章標題是預測 Alphabet 2027 年股價，將股價預測與營收成長率混為一談，該數字可信度不足。
  ktos         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/ktos/market_news_2026-12-11_gemini.md
      → 報告稱 AeroVironment「公布獲利激增 34%」，但所列新聞標題是「Stock Soared 34%」，深度分析也稱其「單日股價暴漲 34%」；把股價漲幅寫成獲利增幅，屬重大數據與事實錯誤。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-11_gemini.md
      → 公司概覽列出的「雲端記憶體事業部（Cloud Memory Business Unit）」及「核心數據中心事業部（Core Data Center Business Unit）」等部門名稱，不符合美光正式事業部架構，屬於
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-12_gemini.md
      → 報告將「《晶片法案》的兩年期股份回購限制」描述為 12 月 9 日到期解除，並以此作為回購催化劑；這項法律限制的說法有重大疑義，足以影響核心投資論點。
  nvda         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/nvda/market_news_2026-12-11_gemini.md
      → 同一份報告對 10-Q 時程說法互相矛盾：稱「延遲五天出爐」及「錯過原定期限」，但新聞清單所引標題稱「beat its 10-Q deadline by less than an hour」。
  nvda         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/nvda/market_news_2026-12-12_gemini.md
      → 報告多處稱 10-Q「延遲提交」或「延遲申報」，但同時寫明公司在「法定期限截止前不到一小時」完成申報，且新聞標題稱「beat its 10-Q deadline」；核心事件描述互相矛盾。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-11_gemini.md
      → 報告稱 QQQ 將於「12 月 21 日納入人工智慧獨角獸 Anthropic」，卻未說明其符合納入 NASDAQ-100 所需的公開上市資格；這項關鍵成分調整主張存在重大可信度疑慮。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-12_gemini.md
      → 報告將「Anthropic 預計於 12 月 21 日正式納入那斯達克 100 指數」當作已確認事件，卻未交代其上市及具備指數納入資格的情況；此核心新聞存在重大真實性風險。
  robo         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/robo/market_news_2026-12-12_gemini.md
      → 自駕計程車市場新聞標題寫「USD 17.55 Bn」，正文卻寫「17.55 億美元」，兩者相差 10 倍，且報告多處沿用正文數字。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-11_gemini.md
      → 公司概覽稱 SK hynix「成立於 1949 年」，此公司沿革資訊明顯錯誤。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-12_gemini.md
      → 公司概覽稱 SK hynix「成立於 1949 年」，與公司沿革不符；報告又多次稱公司取消「450 億美元」紐約州建廠計畫，該計畫規模與地點均有重大事實疑慮，削弱核心敘述的可信度。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-12_gemini.md
      → 報告多次稱價格底線協議可提供「約 80% 的毛利率」，對 NAND 儲存產品而言此毛利率極不合理，且被當作核心獲利保障，嚴重影響數據可信度。

CSV written → qa/llm_review_2026-12-12.csv (87 row(s))
```

# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-12-13 |
| Bad reports, last 2 days | 19  (15.3%) |
| Bad reports, all scanned | 283 |
| CSV | [bad_reports_2026-12-13.csv](bad_reports_2026-12-13.csv) |
| Full summary | [summary_2026-12-13.txt](summary_2026-12-13.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-12-12, 2026-12-13)
Total scanned : 124
Bad reports   : 19  (15.3%)

Issue breakdown:
  DCF_GAP                 16  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  RR_MISMATCH              2  a stated R/R matches neither target from its own entry/stop
  ARITHMETIC               1  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures

------------------------------------------------------------

All scanned reports
Total scanned : 3165
Bad reports   : 283  (8.9%)

Issue breakdown:
  DCF_GAP                165  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE               98  same ticker+type+date with a -2 / -3 suffix
  STALE_PRICE             19  a newer completed session existed before the report date
  RR_MISMATCH              9  a stated R/R matches neither target from its own entry/stop
  ARITHMETIC               6  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  VALUATION_OVERRIDE       5  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)
  RR_TOO_LOW               5  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price
  STORE_MISMATCH           4  the close the report was given is not the committed price store's close for that date
  DERIVATION               2  a step of a $$ … $$ or $ … $ equation chain does not recompute (a = b that is false)

Top 10 tickers by bad-report count:
  ktos           20 / 88   bad
  amd            19 / 80   bad
  pltr           19 / 88   bad
  vst            19 / 94   bad
  amzn           18 / 89   bad
  mrvl           18 / 45   bad
  sndk           18 / 30   bad
  tsla           18 / 80   bad
  skhy           13 / 48   bad
  grab           12 / 92   bad

CSV written → qa/bad_reports_2026-12-13.csv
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
| CSV | [llm_review_2026-12-13.csv](llm_review_2026-12-13.csv) |
| Full summary | [llm_review_2026-12-13.txt](llm_review_2026-12-13.txt) |

```

============================================================
Reports reviewed : 208
Mean score       : 4.05 / 5

Verdict breakdown (208 grounded):
  pass             121
  warn              65
  fail              22

Mean score by dimension:
  data_integrity   4.13
  completeness     4.51
  depth            4.03
  consistency      4.16
  language         4.64

Failed review (22):
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-12_openai.md
      → 第 3.3 節與第 11.5 節宣稱 TTM 營業利益率高達 74.6%、毛利率 80.7%，甚至提及最新季度營業利益率達 80.7%，對記憶體製造商而言嚴重違背產業現實。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-13_openai.md
      → 第 3.3 節標示毛利率為 TTM 80.7%、營業利益率為 TTM 74.6%，記憶體製造商出現如此高利潤率嚴重脫離產業經濟常理與歷史真實規模。
  0050         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/0050/market_news_2026-12-12_gemini.md
      → 報告多處稱 2026-12-11 盤中低點為「86.45 元」，但同日收盤價是「86.15 元」；收盤低於所稱盤中最低價，數據互相矛盾。
  0050         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/0050/market_news_2026-12-13_gemini.md
      → 報告稱 12 月 11 日盤中低點為「86.45 元」，但同日收盤價為「86.15 元」；收盤價低於當日低點，數字互相矛盾。
  2330.tw      market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/2330.tw/market_news_2026-12-12_gemini.md
      → 報告稱「2026 年第一季」法說會內容於「2026 年 12 月 10 日」發布，日期與季度時序不符，所列財報數據及指引的時間脈絡因此不可信。
  2330.tw      market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/2330.tw/market_news_2026-12-13_gemini.md
      → 報告把「2026-12-07」的 Q1 FY2026 earnings call 列為近期新聞，並稱其業績與指引為近期發生；這與台積電曆年制的第一季財報時序明顯不合。
  amd          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/amd/market_news_2026-12-12_gemini.md
      → 將「82 億美元」描述為李飛飛新創公司的已簽 AI 晶片合約，並進一步推導未來季度營收與產品競爭力；對單一新創而言金額極不尋常，報告也未說明合約期限或承諾性質，核心數字可信度存疑。
  amd          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/amd/market_news_2026-12-13_gemini.md
      → 「AMD 成功與李飛飛旗下的 AI 新創團隊簽署一項規模達 82 億美元的人工智慧協議」是極重大且不尋常的交易主張，報告卻將其當作已確定的營收支撐，構成核心數據可信度疑慮。
  ant          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/ant/market_news_2026-12-13_gemini.md
      → 報告多次將「12月15日」的「350億美元」稱為資金或持股考驗，卻未說明具體事件；後文再猜測可能涉及衍生品解約或限售條款，將未明確的推測包裝成確定的重大市場事件。
  crwv         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/crwv/market_news_2026-12-12_gemini.md
      → 報告稱「Anthropic 獲納入 Nasdaq-100」，卻未交代其上市及交易資格；指數成分股須為可交易證券，這項核心事件高度可疑，並牽動多處賣壓分析。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-13_gemini.md
      → 報告稱「350 億美元」回購可達「流通股數的 15%」；以文中股價 756.75 美元計，350 億美元約只能買回 4,625 萬股，與美光實際股本規模下的 15% 明顯不符。
  nvda         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/nvda/market_news_2026-12-12_gemini.md
      → 報告將「黃仁勳為其婚外情道歉」及「短暫離職 11 天」等重大個人與治理事件當作事實陳述，主要依據社群貼文，可能嚴重誤導讀者。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-12_gemini.md
      → 報告將「Anthropic 預計於 12 月 21 日正式納入那斯達克 100 指數」寫成確定事件，並稱 QQQ 必須買入該股，卻未交代上市及符合指數納入資格的必要前提，這項核心市場資訊可信度存疑。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-13_gemini.md
      → 報告稱「Anthropic 預計將於 12 月 21 日納入那斯達克 100 指數」，卻未說明其上市或可交易股票狀態；若沒有公開上市股票，便不可能成為指數成分或由 QQQ 持有，這是重大數據可信度疑慮。
  robo         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/robo/market_news_2026-12-12_gemini.md
      → 自駕計程車新聞標題寫「USD 17.55 Bn」，正文卻多次寫「17.55 億美元」；兩者相差 10 倍，屬重大數字錯誤。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-12_gemini.md
      → 公司概覽稱 SK hynix「成立於 1949 年」，這與公司可查知的創立沿革不符，屬基本公司資料錯誤。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-13_gemini.md
      → 報告多處將 Solidigm 退出「450 億美元紐約州建廠計畫」當成已確認的 SK hynix 專案，並據此分析股價與資本配置；此金額及專案歸屬高度可疑，可能混淆其他企業的紐約投資案。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-12_gemini.md
      → 報告多次稱價格底線協議可提供「約 80% 的毛利率」，並據此宣稱高利潤已被鎖定；對 NAND 儲存產品而言，此毛利率數字極不合理，且是核心分析依據。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-13_gemini.md
      → 報告多次將「合約底價」描述為可提供「約 80% 的毛利率」或「80% 的高水準毛利率」，對 NAND 儲存業務而言數值極不合理，足以嚴重影響分析可信度。
  sofi         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sofi/market_news_2026-12-12_gemini.md
      → 公司概覽稱 SoFi「於美國、拉丁美洲、加拿大及香港營運」，對其主要營運地域的描述明顯失實，屬重大公司基本資料錯誤。

CSV written → qa/llm_review_2026-12-13.csv (87 row(s))
```

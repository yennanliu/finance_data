# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2027-01-01 |
| Bad reports, last 2 days | 21  (18.6%) |
| Bad reports, all scanned | 500 |
| CSV | [bad_reports_2027-01-01.csv](bad_reports_2027-01-01.csv) |
| Full summary | [summary_2027-01-01.txt](summary_2027-01-01.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-12-31, 2027-01-01)
Total scanned : 113
Bad reports   : 21  (18.6%)

Issue breakdown:
  DCF_GAP                 17  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE                2  same ticker+type+date with a -2 / -3 suffix
  DERIVATION               1  a step of a $$ … $$ or $ … $ equation chain does not recompute (a = b that is false)
  ARITHMETIC               1  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  RR_TOO_LOW               1  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price

------------------------------------------------------------

All scanned reports
Total scanned : 2180
Bad reports   : 500  (22.9%)

Issue breakdown:
  DCF_GAP                330  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE              148  same ticker+type+date with a -2 / -3 suffix
  RR_MISMATCH             13  a stated R/R matches neither target from its own entry/stop
  ARITHMETIC              12  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  STALE_PRICE             11  a newer completed session existed before the report date
  RR_TOO_LOW               9  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price
  STORE_MISMATCH           8  the close the report was given is not the committed price store's close for that date
  VALUATION_OVERRIDE       6  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)
  DERIVATION               1  a step of a $$ … $$ or $ … $ equation chain does not recompute (a = b that is false)

Top 10 tickers by bad-report count:
  ktos           35 / 66   bad
  tsla           35 / 65   bad
  amd            34 / 65   bad
  pltr           34 / 65   bad
  vst            34 / 65   bad
  amzn           33 / 65   bad
  mrvl           32 / 32   bad
  sndk           32 / 32   bad
  grab           27 / 65   bad
  mu             16 / 33   bad

CSV written → qa/bad_reports_2027-01-01.csv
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
| CSV | [llm_review_2027-01-01.csv](llm_review_2027-01-01.csv) |
| Full summary | [llm_review_2027-01-01.txt](llm_review_2027-01-01.txt) |

```

============================================================
Reports reviewed : 184
Mean score       : 4.07 / 5

Verdict breakdown (184 grounded):
  pass             109
  warn              54
  fail              21

Mean score by dimension:
  data_integrity   4.11
  completeness     4.56
  depth            4.07
  consistency      4.17
  language         4.65

Failed review (21):
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-31_openai.md
      → 數據出現嚴重幻覺：MU 的 TTM 營收被捏造為 $183.16B、年增 332.9%，且最新單季營收寫為 $63.613B，完全脫離美光真實財務規模。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2027-01-01_openai.md
      → 報告列出「TTM 營業利益率 79.7%」與「毛利率（TTM） 84.6%」，對半導體記憶體製造商而言屬明顯捏造且背離產業常理的極端數據。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-31_openai.md
      → 報告引用「TTM 營業利益率 74.5%」及淨利率 70.1%，對於記憶體半導體製造商屬於明顯脫離常軌且不合理的極端數據。
  sndk         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/sndk/fundamental_analysis_2026-12-31_openai.md
      → 報告引用記憶體硬體製造業明顯不合理的極端數據，如「TTM 營業利益率 72.5%」、「最新季度 79.6%」及「ROIC 141.2%」，嚴重脫離產業現實。
  amd          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/amd/market_news_2026-12-31_gemini.md
      → 報告稱「2028 年記憶體可能占據資料中心 60%–65% 資本支出」，並稱 2025 年僅 10%–15%；以整體超大規模業者資本支出包含資料中心建設、電力、伺服器及網路設備等項目來看，此比例與跳升幅度明顯不合理，屬重
  ant          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/ant/market_news_2027-01-01_gemini.md
      → 報告將 Anthropic, PBC 描述為有公開交易股票「ANT」，並列出股價「144.7」及「142.79 美元」；Anthropic 並非公開上市公司，這些股票行情不可信。
  avav         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/avav/market_news_2026-12-31_gemini.md
      → 報告多次將「美軍空襲哈瓦那」及「美軍對哈瓦那展開突襲」當作已發生事件，並據此推論反無人機採購需求；這一重大且異常的事件主張使核心分析前提的可信度存疑。
  goog         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/goog/market_news_2026-12-31_gemini.md
      → 報告稱資本支出年增約 30% 至「460 億至 590 億美元」，但以 2026 年底的 Alphabet 支出規模來看，該區間明顯偏低，且與文中「創紀錄的 AI 資本支出」表述不符，關鍵財務數字可信度不足。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-31_gemini.md
      → 報告多處稱美光「在三個月內賺進 470 億美元」及「單季賺進 470 億美元」，將不合理的獲利數字當作核心論據。
  orcl         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/orcl/market_news_2026-12-31_gemini.md
      → 報告把「Oracle Stock Is 3 Days From Its Longest Run of Losing Quarters」解讀成甲骨文公司連續季度虧損，並多次寫成「連續季度虧損紀錄」；原標題說的是股票連續下跌
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-31_gemini.md
      → 報告稱「Anthropic（ANT）股價」達 160 美元、估值突破 2.1 兆美元，並稱其為 QQQ 的持倉或支撐來源；Anthropic 並非 QQQ 成分股，將其描述為可交易的 QQQ 持倉是重大事實錯誤。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2027-01-01_gemini.md
      → 報告稱 Anthropic 為「NASDAQ: ANT」、股價「160 美元」且市值「2.1 兆美元」，並稱其納入 QQQ；這些關鍵標的與市值資訊嚴重失實。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2027-01-01_gemini.md
      → 公司概覽稱 SK hynix「成立於 1949 年」，此公司沿革數字錯誤；SK hynix 前身 Hyundai Electronics 成立於 1983 年，屬明確事實錯誤。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-31_gemini.md
      → 報告多處稱公司有「105 億美元」未執行庫藏股額度，金額相對 SNDK 股價 85.55 美元所對應的公司規模極不尋常，且被描述為可大規模護盤，存在重大數據誠信疑慮。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2027-01-01_gemini.md
      → 長期合約金額前後差十倍：摘要稱「889 億美元」，多處又稱「88.9 億美元」，兩者不能同時成立。
  sofi         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sofi/market_news_2026-12-31_gemini.md
      → 公司概覽稱 SoFi「在美國、拉丁美洲、加拿大及香港提供多元化的數位金融服務」，將平台合作或技術業務的地區範圍混同於 SoFi 自身的金融服務市場，構成重大事實性誤述。
  tsla         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/tsla/market_news_2026-12-31_gemini.md
      → 報告多次稱 2026 年跌幅約「13% 至 14%」是「歷史上第二差」年度表現，但特斯拉過往已有遠大於此的年度跌幅（例如 2022 年約跌 65%），核心數字判斷明顯錯誤。
  vst          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/vst/market_news_2027-01-01_gemini.md
      → 報告將「亞馬遜長達 20 年的核能採購合作」與「Vistra、X-energy、賓州 960 MW 專案」合併描述，並稱 Vistra 因此取得長期供電合約；這把不同交易／專案的關係寫成已確立的 Vistra 現金流利多
  wdc          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/wdc/market_news_2027-01-01_gemini.md
      → 報告稱 NAND 跌價將「直接削弱產品平均售價與毛利率」，並將其列為 WDC 的「儲存景氣週期下行風險」；但 WDC 已分拆 SanDisk 閃存業務，這把 NAND 市場變化誤寫成 WDC 本身的直接營運與毛利風險。
  wqtm         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/wqtm/market_news_2026-12-31_gemini.md
      → 同業規模數字相差 10 倍：正文稱 QTUM 管理規模「4.6 億美元」，引用的 X 貼文則寫「$4.6B」。

CSV written → qa/llm_review_2027-01-01.csv (75 row(s))
```

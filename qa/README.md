# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-12-08 |
| Bad reports, last 2 days | 17  (14.4%) |
| Bad reports, all scanned | 229 |
| CSV | [bad_reports_2026-12-08.csv](bad_reports_2026-12-08.csv) |
| Full summary | [summary_2026-12-08.txt](summary_2026-12-08.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-12-07, 2026-12-08)
Total scanned : 118
Bad reports   : 17  (14.4%)

Issue breakdown:
  DCF_GAP                 14  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  RR_MISMATCH              2  a stated R/R matches neither target from its own entry/stop
  ARITHMETIC               1  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  RR_TOO_LOW               1  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price

------------------------------------------------------------

All scanned reports
Total scanned : 2830
Bad reports   : 229  (8.1%)

Issue breakdown:
  DCF_GAP                122  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE               98  same ticker+type+date with a -2 / -3 suffix
  STALE_PRICE             19  a newer completed session existed before the report date
  ARITHMETIC               5  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  RR_MISMATCH              5  a stated R/R matches neither target from its own entry/stop
  VALUATION_OVERRIDE       4  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)
  RR_TOO_LOW               4  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price
  DERIVATION               2  a step of a $$ … $$ or $ … $ equation chain does not recompute (a = b that is false)

Top 10 tickers by bad-report count:
  ktos           15 / 78   bad
  amd            14 / 70   bad
  vst            14 / 84   bad
  amzn           13 / 79   bad
  mrvl           13 / 40   bad
  pltr           13 / 78   bad
  skhy           13 / 43   bad
  sndk           13 / 25   bad
  tsla           13 / 70   bad
  grab           12 / 82   bad

CSV written → qa/bad_reports_2026-12-08.csv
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
| CSV | [llm_review_2026-12-08.csv](llm_review_2026-12-08.csv) |
| Full summary | [llm_review_2026-12-08.txt](llm_review_2026-12-08.txt) |

```

============================================================
Reports reviewed : 196
Mean score       : 4.03 / 5

Verdict breakdown (196 grounded):
  pass             113
  warn              60
  fail              23

Mean score by dimension:
  data_integrity   4.11
  completeness     4.53
  depth            4.03
  consistency      4.14
  language         4.63

Failed review (23):
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-07_openai.md
      → 報告中身為記憶體製造商的 MU 出現極不合理的利潤率，如「TTM 營業利益率 74.6%」與「最新一季營業利益率 80.7%」，顯著背離半導體硬體製造業常態。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-08_openai.md
      → 報告出現記憶體製造商極端不合理的獲利數據，如第 3.3 節「毛利率 80.7% TTM、營業利益率 74.6% TTM」與「TTM 營收 $133.19B、年增 256.3%」，屬嚴重失真與捏造數據。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-07_openai.md
      → 報告引用之「TTM 營業利益率 74.5%」與「TTM 淨利率 70.1%」嚴重背離半導體記憶體製造業的合理盈利常態與歷史極限。
  sndk         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/sndk/fundamental_analysis_2026-12-07_openai.md
      → 報告出現記憶體製造商不可能存在的極端獲利數據，如 TTM 營業利益率 72.5%、最新一季 79.6% 與 TTM 毛利率 80.0%，嚴重背離半導體硬體製造實務。
  0050         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/0050/market_news_2026-12-08_gemini.md
      → 報告把 0050 與 006208「合計超過 3 兆元」的總管理規模，誤寫成對台塑「逾 3 兆元被動資金」買進、對京元電「超過 3 兆元被動資金」賣出的金額；總 AUM 並非此次成分股調整的交易金額，屬重大數字誤導。
  2330.tw      market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/2330.tw/market_news_2026-12-08_gemini.md
      → 報告稱「2026 年會計年度第一季」財報逐字稿於「2026-12-07」發布，並稱其為最新法說會；第一季財報在年末才發布與季度時序明顯不符，核心業績資訊可信度存疑。
  3008.tw      market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/3008.tw/market_news_2026-12-08_gemini.md
      → 報告稱「本期（最近 14 天）無與 3008.TW 相關的可用新聞」，但未提供任何新聞事件分析或市場影響判讀，核心內容近乎空白。
  amzn         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/amzn/market_news_2026-12-08_gemini.md
      → 報告多次稱亞馬遜將以「20 億美元」建造「5,000 顆衛星」，但此金額與衛星建造及部署規模明顯不相稱，屬重大數據可信度疑慮。
  ant          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/ant/market_news_2026-12-08_gemini.md
      → 報告將 Anthropic 描述為「NASDAQ: ANT」，並以「115.68 美元」收盤價及「17 位分析師」共識目標價分析；Anthropic 並非公開上市公司，這些上市與股價資料使核心市場分析失去可信基礎。
  meta         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/meta/market_news_2026-12-07_gemini.md
      → 澳洲青少年帳號移除數字前後矛盾：摘要及深度分析稱「150 萬」，但風險分析稱「1.5 萬名」，相差 100 倍。
  meta         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/meta/market_news_2026-12-08_gemini.md
      → 澳洲青少年帳號數字前後矛盾：摘要稱「移除 150 萬個」，深度分析卻寫「1.5 億（1.5M）」，其中「1.5 億」與括號內的 1.5M 也互不相符。
  mrvl         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mrvl/market_news_2026-12-08_gemini.md
      → 客製化 AI 市場規模在來源標題寫為「$15.7 Billion (2025)」，正文卻多次寫成「15.7 億美元」；單位差十倍，並把 2030 年「2,330 億美元」的預測增幅描述為約 148 倍，重大扭曲市場規模。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-08_gemini.md
      → 報告引用「上一季約 140 億美元的 NAND 營收」及其中「資料中心 SSD 貢獻約 100 億美元」，數字規模極不合理，卻被用來支持產品組合轉型的論點。
  rklb         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/rklb/market_news_2026-12-08_gemini.md
      → 報告將「擬併購 Iridium」及其「監管審查進展」當作實際交易情境反覆推演，但所列相關新聞標題僅稱 Neutron 與 Iridium 帶來 2027 年拐點，未能支持交易已提出的敘述。
  robo         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/robo/market_news_2026-12-07_gemini.md
      → 新聞標題寫「USD 17.55 Bn」，正文卻多次寫「17.55 億美元」；兩者相差十倍，造成市場規模數據重大錯誤。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-07_gemini.md
      → 公司概覽稱 SK 海力士「最早成立於 1949 年」，此成立年份錯誤，屬於公司基本資料的明確事實錯誤。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-08_gemini.md
      → 報告將「Solidigm 撤回了原定在美國紐約州高達 450 億美元的半導體製造工廠投資計畫」當作核心事實反覆分析；此投資規模與項目歸屬高度可疑，可能混淆其他公司的建廠計畫，足以影響主要結論。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-07_gemini.md
      → 報告多次稱 Hyperscaler 合約支撐「80% 的毛利率」，並以此作為核心利多；對 NAND／SSD 廠商而言此數值極不尋常，可能嚴重高估獲利水準。
  sofi         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sofi/market_news_2026-12-07_gemini.md
      → 公司概覽稱 SoFi 業務涵蓋「拉丁美洲、加拿大及香港」，對其營運地域的描述不準確。
  spcx         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/spcx/market_news_2026-12-07_gemini.md
      → 將「華盛頓監管機構批准在太空建立 100 萬個 AI 資料中心」當成已核准事實，並據此推導商業機會，這項極不尋常的重大數字與事件缺乏合理辨析。

CSV written → qa/llm_review_2026-12-08.csv (83 row(s))
```

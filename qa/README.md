# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-12-10 |
| Bad reports, last 2 days | 51  (41.1%) |
| Bad reports, all scanned | 283 |
| CSV | [bad_reports_2026-12-10.csv](bad_reports_2026-12-10.csv) |
| Full summary | [summary_2026-12-10.txt](summary_2026-12-10.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-12-09, 2026-12-10)
Total scanned : 124
Bad reports   : 51  (41.1%)

Issue breakdown:
  STORE_MISMATCH          41  the close the report was given is not the committed price store's close for that date
  DCF_GAP                 14  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  RR_TOO_LOW               1  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price

------------------------------------------------------------

All scanned reports
Total scanned : 2964
Bad reports   : 283  (9.5%)

Issue breakdown:
  DCF_GAP                138  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE               98  same ticker+type+date with a -2 / -3 suffix
  STORE_MISMATCH          42  the close the report was given is not the committed price store's close for that date
  STALE_PRICE             19  a newer completed session existed before the report date
  ARITHMETIC               5  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  RR_MISMATCH              5  a stated R/R matches neither target from its own entry/stop
  RR_TOO_LOW               5  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price
  VALUATION_OVERRIDE       4  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)
  DERIVATION               2  a step of a $$ … $$ or $ … $ equation chain does not recompute (a = b that is false)

Top 10 tickers by bad-report count:
  ktos           18 / 82   bad
  amd            17 / 74   bad
  vst            17 / 88   bad
  pltr           16 / 82   bad
  tsla           16 / 74   bad
  amzn           15 / 83   bad
  mrvl           15 / 42   bad
  sndk           15 / 27   bad
  grab           14 / 86   bad
  skhy           14 / 45   bad

CSV written → qa/bad_reports_2026-12-10.csv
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
| CSV | [llm_review_2026-12-10.csv](llm_review_2026-12-10.csv) |
| Full summary | [llm_review_2026-12-10.txt](llm_review_2026-12-10.txt) |

```

============================================================
Reports reviewed : 208
Mean score       : 3.99 / 5

Verdict breakdown (208 grounded):
  pass             119
  warn              65
  fail              24

Mean score by dimension:
  data_integrity   4.11
  completeness     4.52
  depth            4.00
  consistency      4.11
  language         4.62

Failed review (24):
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-09_openai.md
      → 報告列出極端虛假且不合理的財務數據，如「TTM 營收 $133.19B、年增 256.3%」與「TTM 營業利益率 74.6%」，完全背離 Micron 真實經營規模與半導體產業常態。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-10_openai.md
      → 報告第 3.3 節與第 11.5 節列示「毛利率 80.7%」與「營業利益率 74.6%（最新季度 80.7%）」，記憶體製造商獲利率達此水準嚴重脫離產業現實與數據合理性。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-09_openai.md
      → 報告第 1.0、3.2 與 3.3 節引述最新一季營業利益率高達「74.5%」且淨利在 2026 Q2 暴增至「KRW 93.82T」，嚴重脫離記憶體硬體製造業的合理盈利上限與規模常理。
  sndk         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/sndk/fundamental_analysis_2026-12-09_openai.md
      → 報告引用「最新一季營業利益率 79.6%」與「TTM 毛利率 80.0%」，在高度商品化與週期性的 NAND 記憶體製造業中屬於脫離常理的極端不合理數值。
  spcx         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/spcx/fundamental_analysis_2026-12-09_openai.md
      → 報告第 2.1 節將標的 SPCX 描述為擁有「Falcon 9 與 Falcon Heavy 發射服務」且市值達「$1.84T」的企業，顯係將代碼 SPCX 與未上市太空公司混淆之嚴重實體錯置。
  2330.tw      market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/2330.tw/market_news_2026-12-09_gemini.md
      → 報告將「2026 財年第一季法說會」列為近期消息，並引用「2026-12-07」逐字稿日期；把已結束多月的 Q1 業績描述為近期揭露，時間脈絡重大失真。
  2330.tw      market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/2330.tw/market_news_2026-12-10_gemini.md
      → 報告將「Q1 FY2026 earnings call transcript」標為「2026-12-01」，卻稱其披露第一季財報並據此上調全年指引；第一季財報電話會議不應在同年 12 月才舉行，核心新聞的日期與季度時序明
  amzn         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/amzn/market_news_2026-12-09_gemini.md
      → 報告稱「FCC 依然批准了 SpaceX 的計畫」，並多次描述批准部署「100 萬顆 AI 衛星」；把申請或提案表述為已獲批准，屬重大事實錯誤。
  amzn         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/amzn/market_news_2026-12-10_gemini.md
      → 報告稱亞馬遜將「自 2029 年起投入 20 億美元打造 5,000 顆衛星的網路」，投資規模與衛星數量明顯不相稱，數字可信度存疑。
  ant          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/ant/market_news_2026-12-09_gemini.md
      → 報告將「Anthropic（NASDAQ: ANT）」描述為已上市公司，並稱「首次公開發行（IPO）成功募資達 810 億美元」及市值「逼近 9,050 億美元」；這些核心數據規模極端，報告未提供足以支持其可信度的計算或
  goog         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/goog/market_news_2026-12-09_gemini.md
      → OCR 市場規模數字換算錯誤：新聞標題列「$16.8 Billion」及「$56.8 Billion」，正文卻寫成「16.8 億美元」及「56.8 億美元」，各低報十倍。
  grab         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/grab/market_news_2026-12-10_gemini.md
      → 公司概覽稱 Grab 業務覆蓋「緬甸」，但 Grab 已於 2021 年退出緬甸市場，這是過時的營運版圖資訊。
  mrvl         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mrvl/market_news_2026-12-10_gemini.md
      → Lumentum 交易金額前後矛盾：新聞標題稱「$11 Billion」，正文卻寫「110 億至 1,150 億美元」，相差逾十倍，且未釐清正確規模。
  msft         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/msft/market_news_2026-12-09_gemini.md
      → 報告多次稱「OpenAI 在上一季度約佔微軟營收的 11%」，這一重大營收占比數字極不尋常，且未交代其計算口徑，疑似混淆微軟對 OpenAI 的營收曝險與 OpenAI 本身的營收。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-09_gemini.md
      → 報告多處把「上看 15% 的庫藏股力道」寫成即將啟動的實質回購及股價支撐，但未說明 15% 的計算口徑，這項重大量化主張容易造成誤導。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-10_gemini.md
      → 報告稱 12 月 9 日盤中觸及「734.77 美元」，但同日收盤價列為「739.08」，收盤價高於所述盤中高點，數字互相矛盾。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-09_gemini.md
      → 公司概覽稱 SK hynix「成立於 1949 年」，公司成立年份錯誤，削弱基本資料可信度。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-10_gemini.md
      → 公司概覽稱「成立於 1949 年」，但 SK hynix 成立於 1983 年，基本公司資料有明確錯誤。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-10_gemini.md
      → 「資料中心約 60%」被反覆表述為公司營收佔比、甚至「市場份額」，但報告未能一致界定這個數字所指的口徑，並據此推導業務轉型與獲利結構，屬重大數字解讀風險。
  spcx         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/spcx/market_news_2026-12-09_gemini.md
      → 報告將「FCC…核准…100 萬顆 AI 衛星」寫成已確定的監管結果，並據此推演獨佔優勢；此規模的核准主張極不尋常，足以動搖核心數據可信度。

CSV written → qa/llm_review_2026-12-10.csv (89 row(s))
```

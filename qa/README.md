# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-12-19 |
| Bad reports, last 2 days | 14  (14.1%) |
| Bad reports, all scanned | 367 |
| CSV | [bad_reports_2026-12-19.csv](bad_reports_2026-12-19.csv) |
| Full summary | [summary_2026-12-19.txt](summary_2026-12-19.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-12-18, 2026-12-19)
Total scanned : 99
Bad reports   : 14  (14.1%)

Issue breakdown:
  DCF_GAP                 13  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  VALUATION_OVERRIDE       1  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)

------------------------------------------------------------

All scanned reports
Total scanned : 3566
Bad reports   : 367  (10.3%)

Issue breakdown:
  DCF_GAP                224  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE              122  same ticker+type+date with a -2 / -3 suffix
  STALE_PRICE             19  a newer completed session existed before the report date
  ARITHMETIC               9  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  RR_MISMATCH              9  a stated R/R matches neither target from its own entry/stop
  STORE_MISMATCH           8  the close the report was given is not the committed price store's close for that date
  VALUATION_OVERRIDE       7  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)
  RR_TOO_LOW               5  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price
  DERIVATION               2  a step of a $$ … $$ or $ … $ equation chain does not recompute (a = b that is false)

Top 10 tickers by bad-report count:
  ktos           26 / 100  bad
  amd            25 / 92   bad
  pltr           25 / 100  bad
  vst            25 / 106  bad
  amzn           24 / 101  bad
  mrvl           24 / 51   bad
  sndk           24 / 36   bad
  tsla           24 / 92   bad
  skhy           15 / 54   bad
  grab           14 / 104  bad

CSV written → qa/bad_reports_2026-12-19.csv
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
| CSV | [llm_review_2026-12-19.csv](llm_review_2026-12-19.csv) |
| Full summary | [llm_review_2026-12-19.txt](llm_review_2026-12-19.txt) |

```

============================================================
Reports reviewed : 158
Mean score       : 4.04 / 5

Verdict breakdown (158 grounded):
  pass              93
  warn              48
  fail              17

Mean score by dimension:
  data_integrity   4.13
  completeness     4.56
  depth            4.06
  consistency      4.18
  language         4.65

Failed review (17):
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-18_openai.md
      → 報告引用美光 TTM 營收高達 $133.19B（年增 256.3%）、TTM 營業利益率達 74.6% 且單季營業利益率達 80.7%，屬於極端不合理的數據扭曲。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-19_openai.md
      → 報告出現記憶體製造商不切實際的獲利數據，如「毛利率（TTM）80.7%」與「營業利益率 79.7%」，嚴重違背半導體記憶體產業常態。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-19_openai.md
      → 報告引用 TTM 營業利益率 74.5% 與淨利率 70.1%（§3.3），對重資產記憶體製造商而言數值顯著失真且脫離產業現實。
  sndk         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/sndk/fundamental_analysis_2026-12-18_openai.md
      → 第 3.3 節與第 1.1 節稱 NAND 儲存製造商「TTM 營業利益率 72.5%」且「最新季度營業利益率 79.6%」，嚴重背離記憶體硬體產業真實常態與商業常理。
  2330.tw      market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/2330.tw/market_news_2026-12-18_gemini.md
      → 報告稱「2026 年 12 月 17 日發布」台積電「Q1 FY2026 earnings call transcript」，並將其當作最新季度業績，季度時序明顯錯置，核心財務新聞可信度存疑。
  goog         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/goog/market_news_2026-12-18_gemini.md
      → 報告稱股價「觸及 52 週低點」約 267 美元，但新聞列表中的 2026-12-16 貼文寫明「52-week low: $255」，兩者對同一週低點的數字互相矛盾。
  msft         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/msft/market_news_2026-12-18_gemini.md
      → 報告稱股價由「555.80 美元」跌至「452.15 美元」回檔逾 21% 至 24.5%，但按這兩個數字計算跌幅約為 18.65%；文中多處再稱「回檔 24%」，屬重大數據錯誤。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-18_gemini.md
      → Q1 FY27 營收「636 億美元」對美光單季業務規模極不合理，足以構成重大數據誠信疑慮。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-19_gemini.md
      → 報告稱 Q1’27「Revenue: $63.61B」「Adj. EPS: $39.93」及「Adj. Gross Margin: 87.0%」；這些數字對美光而言極不合理，構成重大數據誠信疑慮。
  nbis         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/nbis/market_news_2026-12-18_gemini.md
      → 報告稱 ClickHouse 是「Nebius 於 2021 年分拆」的公司，但同文指出 Nebius 於 2024 年才完成重組並更名；將 2021 年的分拆歸於當時尚未以 Nebius 名義存在的公司，且據此暗示其具
  nvda         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/nvda/market_news_2026-12-18_gemini.md
      → 報告將「Anthropic 市值已突破 2 兆美元大關」作為市場現況，並在關注重點重複使用；這是極端異常的估值數字，卻未作任何異常性說明，重大數據可信度不足。
  rklb         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/rklb/market_news_2026-12-18_gemini.md
      → 新聞清單稱「Rocket Lab closes Iridium deal」，正文卻只稱 FCC 核准，並表示融資結構尚待公布，交易是否已完成的描述互相矛盾。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-18_gemini.md
      → 公司概覽稱 SK hynix「最早成立於 1949 年」，成立年份明顯錯誤，損及基本公司資料可信度。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-19_gemini.md
      → 公司概覽稱「SK hynix Inc.（代碼：SKHY）成立於 1949 年」，公司成立年份錯誤，屬明確事實性錯誤。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-19_gemini.md
      → 報告稱 NAND 營業利益率將「從 74% 降至 60%」；對 NAND 業務而言，這組營業利益率數字異常偏高，且被當作核心獲利防線，應先確認指標口徑與數值正確性。
  spcx         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/spcx/market_news_2026-12-19_gemini.md
      → 新聞清單列出「SpaceX 年毛利 46 兆美元 by 2036」；此數字在經濟規模上極不合理，報告未對該主張作任何辨別或警示。
  wdc          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/wdc/market_news_2026-12-19_gemini.md
      → 蘋果 LPDDR5X 承諾金額前後相差十倍：摘要稱「85 億美元」，市場情緒正面因素卻寫「8.5 億美元」，屬重大數字不一致。

CSV written → qa/llm_review_2026-12-19.csv (65 row(s))
```

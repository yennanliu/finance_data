# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-12-31 |
| Bad reports, last 2 days | 19  (17.1%) |
| Bad reports, all scanned | 485 |
| CSV | [bad_reports_2026-12-31.csv](bad_reports_2026-12-31.csv) |
| Full summary | [summary_2026-12-31.txt](summary_2026-12-31.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-12-30, 2026-12-31)
Total scanned : 111
Bad reports   : 19  (17.1%)

Issue breakdown:
  DCF_GAP                 17  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  ARITHMETIC               1  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  DERIVATION               1  a step of a $$ … $$ or $ … $ equation chain does not recompute (a = b that is false)
  RR_TOO_LOW               1  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price

------------------------------------------------------------

All scanned reports
Total scanned : 2113
Bad reports   : 485  (23.0%)

Issue breakdown:
  DCF_GAP                318  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE              146  same ticker+type+date with a -2 / -3 suffix
  RR_MISMATCH             13  a stated R/R matches neither target from its own entry/stop
  STALE_PRICE             11  a newer completed session existed before the report date
  ARITHMETIC              11  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  RR_TOO_LOW               9  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price
  STORE_MISMATCH           8  the close the report was given is not the committed price store's close for that date
  VALUATION_OVERRIDE       6  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)
  DERIVATION               1  a step of a $$ … $$ or $ … $ equation chain does not recompute (a = b that is false)

Top 10 tickers by bad-report count:
  ktos           34 / 64   bad
  tsla           34 / 63   bad
  amd            33 / 63   bad
  pltr           33 / 63   bad
  vst            33 / 63   bad
  amzn           32 / 63   bad
  mrvl           31 / 31   bad
  sndk           31 / 31   bad
  grab           26 / 63   bad
  mu             15 / 32   bad

CSV written → qa/bad_reports_2026-12-31.csv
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
| CSV | [llm_review_2026-12-31.csv](llm_review_2026-12-31.csv) |
| Full summary | [llm_review_2026-12-31.txt](llm_review_2026-12-31.txt) |

```

============================================================
Reports reviewed : 183
Mean score       : 4.07 / 5

Verdict breakdown (183 grounded):
  pass             108
  warn              57
  fail              18

Mean score by dimension:
  data_integrity   4.16
  completeness     4.55
  depth            4.05
  consistency      4.19
  language         4.63

Failed review (18):
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-30_openai.md
      → 報告列示之「TTM 營業利益率 79.7%」與「毛利率 84.6%」對記憶體製造業而言顯著脫離合理產業常態，屬嚴重失真數據。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-31_openai.md
      → 報告出現極端虛構的財務數據：TTM 營收達 $183.16B、年增 332.9%，且最新季度年增 366.3%，嚴重背離 Micron 實際經營體量與產業現實。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-31_openai.md
      → 第 3.5 節指出「淨利在 2026 Q2 為 KRW 93.82T」，然而第 3.2 節該季營收僅為「79.32T」，單季淨利顯著大於營收，違反基本會計勾稽關係。
  grab         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/grab/market_news_2026-12-30_gemini.md
      → 報告稱 12 個月低點為「2.61 美元」，卻又稱盤中觸及「2.64 美元的 52 週新低」；若收盤為 2.61 美元，當日低點不可能是 2.64 美元。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-30_gemini.md
      → 報告稱 UBS 預期美光至 2028 財年回購約「3,000 億美元」，雖標註未經證實，仍將其當作資本回報利多；以公司營收規模衡量，此金額極不合理，屬重大數據可信度疑慮。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-31_gemini.md
      → 報告多處稱美光「單季賺進 470 億美元」或「單季錄得 470 億美元的獲利」，數額作為單季利潤明顯不合理，屬重大數據誠信問題。
  orcl         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/orcl/market_news_2026-12-31_gemini.md
      → 報告把標題所稱的股票「losing quarters」譯成「連續季度虧損紀錄」，並多次寫成甲骨文「虧損」，容易誤報為公司會計虧損，而非股價連續下跌的季度。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-30_gemini.md
      → 報告稱 Anthropic 為「NASDAQ: ANT」、股價「160 美元」且估值「2.1 兆美元」，並稱 QQQ 投資人「均直接受惠」；這些關鍵數據與其對 QQQ 的持倉影響都極不可信，構成重大數據誠信問題。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-31_gemini.md
      → 報告稱 Anthropic（ANT）股價為 160 美元、市值突破 2.1 兆美元，並稱其支撐 QQQ；Anthropic 並非公開上市公司或 QQQ 成分股，這些股價、市值及指數影響敘述不可信。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-30_gemini.md
      → 將「營運利潤率高達 80%」描述為公司季度表現，對記憶體製造商而言極不合理，疑似混淆利潤率指標或誤植，且在摘要與深度分析中重複作為核心依據。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-31_gemini.md
      → 公司概覽稱 SK hynix「成立於 1949 年」，此公司沿革資訊明顯錯誤。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-30_gemini.md
      → 報告多次將「889 億美元的長期合約」描述為 Sandisk 的訂單儲備及營收防線；相對公司營運規模，該金額極不尋常，且未交代合約期限或金額口徑，數據可信度不足。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-31_gemini.md
      → 報告多次稱 Sandisk 擁有「889 億美元」長期合約，並將其描述為營收與現金流保障；此金額相對公司規模極不尋常，屬重大數據可信度疑慮。
  spcx         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/spcx/market_news_2026-12-31_gemini.md
      → 「曼菲斯…Blackwell GPU 已超過 120 萬顆」是極端龐大的硬體規模，報告又以此作為已實現營運事實及分析基礎，數字可信度不足。
  vst          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/vst/market_news_2026-12-30_gemini.md
      → 核心催化劑把「960 MW 賓州核電項目」描述為 Vistra、Amazon 與 X-energy 的合作，並進一步稱已簽長期合約、可鎖定數十年現金流；但報告自身對事件的描述是「規劃」項目，未提供已簽承購合約或資金承諾的
  wdc          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/wdc/market_news_2026-12-30_gemini.md
      → 公司概覽稱 WDC「與 Open Quantum Design 展開合作，共同研發量子糾錯技術」，這項重大公司資訊高度可疑，報告未提供可信的內文佐證。
  wdc          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/wdc/market_news_2026-12-31_gemini.md
      → 報告將 TrendForce 的 NAND 價格下跌直接連結至 WDC 的 ASP 與毛利壓力；WDC 已於 2025 年分拆 SanDisk，NAND 業務不再是 WDC 的直接營運業務，這是重大業務歸屬錯誤。
  wqtm         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/wqtm/market_news_2026-12-31_gemini.md
      → 同業規模數字有十倍換算錯誤：報告多處稱 QTUM 管理規模為「4.6 億美元」，但所列 X 貼文標題寫的是「$4.6B」，即 46 億美元。

CSV written → qa/llm_review_2026-12-31.csv (75 row(s))
```

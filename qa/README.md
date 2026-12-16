# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-12-16 |
| Bad reports, last 2 days | 20  (16.1%) |
| Bad reports, all scanned | 317 |
| CSV | [bad_reports_2026-12-16.csv](bad_reports_2026-12-16.csv) |
| Full summary | [summary_2026-12-16.txt](summary_2026-12-16.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-12-15, 2026-12-16)
Total scanned : 124
Bad reports   : 20  (16.1%)

Issue breakdown:
  DCF_GAP                 18  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  ARITHMETIC               2  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  VALUATION_OVERRIDE       1  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)

------------------------------------------------------------

All scanned reports
Total scanned : 3366
Bad reports   : 317  (9.4%)

Issue breakdown:
  DCF_GAP                194  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE               98  same ticker+type+date with a -2 / -3 suffix
  STALE_PRICE             19  a newer completed session existed before the report date
  RR_MISMATCH              9  a stated R/R matches neither target from its own entry/stop
  ARITHMETIC               8  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  STORE_MISMATCH           7  the close the report was given is not the committed price store's close for that date
  VALUATION_OVERRIDE       6  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)
  RR_TOO_LOW               5  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price
  DERIVATION               2  a step of a $$ … $$ or $ … $ equation chain does not recompute (a = b that is false)

Top 10 tickers by bad-report count:
  ktos           23 / 94   bad
  amd            22 / 86   bad
  pltr           22 / 94   bad
  vst            22 / 100  bad
  amzn           21 / 95   bad
  mrvl           21 / 48   bad
  sndk           21 / 33   bad
  tsla           21 / 86   bad
  skhy           13 / 51   bad
  grab           12 / 98   bad

CSV written → qa/bad_reports_2026-12-16.csv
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
| CSV | [llm_review_2026-12-16.csv](llm_review_2026-12-16.csv) |
| Full summary | [llm_review_2026-12-16.txt](llm_review_2026-12-16.txt) |

```

============================================================
Reports reviewed : 208
Mean score       : 4.01 / 5

Verdict breakdown (208 grounded):
  pass             120
  warn              67
  fail              21

Mean score by dimension:
  data_integrity   4.12
  completeness     4.50
  depth            3.98
  consistency      4.16
  language         4.61

Failed review (21):
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-15_openai.md
      → 報告引用極端不合理的獲利數據，如 TTM 毛利率 80.7%、TTM 營業利益率 74.6% 及最新季度營業利益率 80.7%，完全脫離記憶體製造業常態。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-16_openai.md
      → 報告列出 MU 的 TTM 營收達 $133.19B 且毛利率達 80.7%、營業利益率達 74.6%，嚴重脫離記憶體半導體製造業的合理財務現實。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-16_openai.md
      → 報告列出記憶體製造商單季營收 KRW 104.62T、營業利益 KRW 83.33T 及營業利益率 74.5%（換算達 79.7%），屬極度不合理且失真的營運數據。
  sndk         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/sndk/fundamental_analysis_2026-12-15_openai.md
      → 報告列示記憶體製造商 TTM 毛利率 80.0%、營業利益率 72.5%（最新季度達 79.6%）與 ROIC 141.2%，嚴重背離半導體與 NAND 產業真實營運規律，屬明顯不合理數據。
  6643.tw      market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/6643.tw/market_news_2026-12-15_gemini.md
      → 「專注於其既有核心業務之經營與推進」未提供任何公司業務資訊，無法形成具體的標的背景。
  ant          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/ant/market_news_2026-12-15_gemini.md
      → 資料中心租約金額前後差十倍：報告寫「1.9 億美元（1.9 Billion USD）」；1.9 Billion USD 應為 19 億美元，並非 1.9 億美元。
  crwv         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/crwv/market_news_2026-12-15_gemini.md
      → 報告將「Anthropic…加入該指數」及「由 Anthropic…替換」陳述為已確定事件，社群貼文另列「$ANT」；但未交代其上市或可交易證券，這項核心指數調整消息的可信性存疑。
  crwv         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/crwv/market_news_2026-12-16_gemini.md
      → 報告稱「通用汽車（GM）及希爾頓（HLT）等被納入那斯達克 100 指數」；兩家公司在 NYSE 上市，不符合 Nasdaq-100 的 Nasdaq 上市資格，這使核心指數調整事件高度不可信。
  goog         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/goog/market_news_2026-12-15_gemini.md
      → 報告稱 Nomura 預測加速器出貨量「在 2027 年」由 44.7 GW 升至 68 GW，年份相同，數字敘述互相矛盾。
  grab         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/grab/market_news_2026-12-15_gemini.md
      → 公司概覽稱 Grab 營運涵蓋「柬埔寨、印尼、馬來西亞、緬甸、菲律賓、新加坡、泰國及越南等八個國家」；柬埔寨與緬甸已非 Grab 營運市場，市場版圖資訊錯誤。
  meta         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/meta/market_news_2026-12-15_gemini.md
      → 報告稱 META 於 2026-12-14「下跌 3.79% 至 660.80 美元」，但流水線提供的當日收盤價為 659.1400146484375；報告另以 659.14 美元作同日收盤價比較，數字互相矛盾。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-15_gemini.md
      → 報告多次稱單季 EPS 共識為「38.24 美元」；以美光的營運規模衡量，這代表極不合理的單季獲利量級，卻被當作核心市場預期使用。
  nbis         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/nbis/market_news_2026-12-16_gemini.md
      → 同一報告對近一個月跌幅給出「近 30 天跌幅達 43%」，但新聞標題稱「down 24% in a month」，兩者明顯不一致。
  nvda         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/nvda/market_news_2026-12-16_gemini.md
      → 報告將 X 貼文所稱的「$15.7 billion」寫成「15.7 億美元」，相差十倍，且在多處重複此數字。
  orcl         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/orcl/market_news_2026-12-15_gemini.md
      → Tepper 持股數量前後相差 100 倍：關鍵洞察稱「買進 1.25 萬股」，但新聞標題列為「1.25 Million Oracle Shares」。
  orcl         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/orcl/market_news_2026-12-16_gemini.md
      → 將「Oracle 新增揭露了高達 2,630 億美元的未來租賃承諾」當作重大財務事實分析，卻未釐清其與「既有的 530 億美元負債」的口徑差異，可能造成對負債規模的誤讀。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-15_gemini.md
      → 報告稱「人工智慧獨角獸 Anthropic」將於「12 月 21 日」納入 QQQ，卻未說明其符合 Nasdaq-100 的公開上市資格；這項核心成分變更存在重大事實風險。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-15_gemini.md
      → 報告稱「美國銀行（BofA）更預期整體記憶體市場將達 2 兆美元規模」，作為整體記憶體市場規模明顯可疑，可能混淆市場規模口徑。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-16_gemini.md
      → 報告稱 SK hynix「成立於 1949 年」，公司沿革資訊錯誤。
  soxq         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/soxq/market_news_2026-12-16_gemini.md
      → 報告稱 2027 年 7 月到期的賣權是「長達一年半以上」的遠期合約；以報告日期 2026-12-16 計，距到期約 7 個月，時間跨度錯誤且被用來強調長線避險。

CSV written → qa/llm_review_2026-12-16.csv (88 row(s))
```

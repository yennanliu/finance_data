# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-12-04 |
| Bad reports, last 2 days | 15  (22.1%) |
| Bad reports, all scanned | 186 |
| CSV | [bad_reports_2026-12-04.csv](bad_reports_2026-12-04.csv) |
| Full summary | [summary_2026-12-04.txt](summary_2026-12-04.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-12-03, 2026-12-04)
Total scanned : 68
Bad reports   : 15  (22.1%)

Issue breakdown:
  DCF_GAP                 11  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  STORE_MISMATCH           2  the close the report was given is not the committed price store's close for that date
  ARITHMETIC               1  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  STALE_PRICE              1  a newer completed session existed before the report date

------------------------------------------------------------

All scanned reports
Total scanned : 2542
Bad reports   : 186  (7.3%)

Issue breakdown:
  DUPLICATE               94  same ticker+type+date with a -2 / -3 suffix
  DCF_GAP                 84  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  STALE_PRICE             19  a newer completed session existed before the report date
  ARITHMETIC               4  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  VALUATION_OVERRIDE       3  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)
  STORE_MISMATCH           2  the close the report was given is not the committed price store's close for that date
  DERIVATION               2  a step of a $$ … $$ or $ … $ equation chain does not recompute (a = b that is false)
  RR_MISMATCH              2  a stated R/R matches neither target from its own entry/stop
  RR_TOO_LOW               2  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price

Top 10 tickers by bad-report count:
  amd            10 / 62   bad
  ktos           10 / 69   bad
  skhy           10 / 39   bad
  vst            10 / 76   bad
  amzn            9 / 70   bad
  grab            9 / 73   bad
  mrvl            9 / 36   bad
  pltr            9 / 69   bad
  sndk            9 / 21   bad
  tsla            9 / 61   bad

CSV written → qa/bad_reports_2026-12-04.csv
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
| CSV | [llm_review_2026-12-04.csv](llm_review_2026-12-04.csv) |
| Full summary | [llm_review_2026-12-04.txt](llm_review_2026-12-04.txt) |

```

============================================================
Reports reviewed : 110
Mean score       : 4.02 / 5

Verdict breakdown (110 grounded):
  pass              64
  warn              30
  fail              16

Mean score by dimension:
  data_integrity   4.06
  completeness     4.56
  depth            4.02
  consistency      4.14
  language         4.65

Failed review (16):
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-04_openai.md
      → 報告宣稱美光 TTM 營業利益率達 74.6%（最新單季達 80.7%）、毛利率 80.7% 且營收暴增至 $133.19B（年增 256.3%），嚴重偏離記憶體製造業常態與真實財務體質，屬極端不合理的數據異常。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-03_openai.md
      → 報告引用極端不合理的財務數據，如「TTM 營業利益率 74.5%」及最新一季營收「YoY +327.9%」，脫離記憶體半導體產業現實常軌。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-04_openai.md
      → 報告列出 TTM 營業利益率達 74.5%、淨利率 70.1% 及最新一季年增 327.9%，數值在半導體製造業嚴重悖離常理且缺乏合理口徑說明。
  sndk         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/sndk/fundamental_analysis_2026-12-03_openai.md
      → 第 3.3 節指出最新季度營業利益率達 79.6%、TTM 營業利益率 72.5% 及毛利率 80.0%，對 NAND 快閃記憶體製造商而言屬極度不合理的異常數字。
  3008.tw      market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/3008.tw/market_news_2026-12-03_gemini.md
      → 公司概覽稱公司拓展至「睡眠健康監測、光纖雷射、太空通訊產品及光學儀器等多元領域」，其中多項與大立光核心業務明顯不符，疑為錯誤陳述。
  goog         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/goog/market_news_2026-12-03_gemini.md
      → 報告前段列出 2026-12-02 收盤價為 288.489990234375 美元，但市場情緒段稱週三收盤在「285 美元左右」，與流水線提供的收盤價不符。
  grab         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/grab/market_news_2026-12-03_gemini.md
      → 公司概覽稱 Grab 業務橫跨「柬埔寨」及「緬甸」等八國，這是沿用已退出市場的過時營運版圖，構成重要事實錯誤。
  meta         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/meta/market_news_2026-12-03_gemini.md
      → 晶片貸款金額前後不一致：摘要與深度分析寫「4.3 億美元」，但新聞標題寫「$4.3 Billion」，相差十倍，屬重大數據誠信問題。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-03_gemini.md
      → 報告稱股價為「761.10 美元」且估值「低於市場共識獲利預期的 4 倍本益比」，隱含每股年獲利須超過約 190 美元，對美光而言極不合理，重大削弱數據可信度。
  orcl         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/orcl/market_news_2026-12-03_gemini.md
      → 臨床數據分析市場規模寫成「3.25 億美元」，但同篇引用的新聞標題為「$3.25 Billion」，兩者相差十倍。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-03_gemini.md
      → 報告多處稱「Anthropic 預期將被納入那斯達克 100 指數」，並稱納入後可讓 QQQ 投資人直接取得其曝險；Anthropic 尚未公開上市，不能以此方式成為指數成分股，屬重大事實錯誤。
  rklb         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/rklb/market_news_2026-12-03_gemini.md
      → 報告稱「Cantor 預期 Rocket Lab 收購 Iridium 的交易將於 2027 年上半年完成」，並將其作為既有交易討論審批與整合風險；但正文呈現的依據只是社群 X 貼文所稱的潛在 EBITDA，將傳聞描述成
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-03_gemini.md
      → 公司概覽稱 SK hynix「成立於 1949 年」，這是錯誤的公司沿革資訊。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-03_gemini.md
      → 報告多次將「155 億美元的庫藏股計畫」當作可能的資本配置與 EPS 推升依據，但未釐清其是否為已核准計畫或假設；以約 100 美元股價的公司而言，這是極端且高度可疑的重大數字。
  tsm          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/tsm/market_news_2026-12-03_gemini.md
      → 報告稱最近交易日收盤為「371.45 美元」，但可信流水線紀錄給出的 2026-12-02 收盤價是 370.6099853515625，構成股價數據不符。
  uber         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/uber/market_news_2026-12-03_gemini.md
      → 報告標示收盤價為「65.34」，但正文稱股價「under $64」及「現價已落入65美元下方」，與可信收盤價矛盾，影響核心市場數據可信度及內部一致性。

CSV written → qa/llm_review_2026-12-04.csv (46 row(s))
```

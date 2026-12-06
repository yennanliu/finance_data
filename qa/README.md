# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-12-06 |
| Bad reports, last 2 days | 20  (16.7%) |
| Bad reports, all scanned | 208 |
| CSV | [bad_reports_2026-12-06.csv](bad_reports_2026-12-06.csv) |
| Full summary | [summary_2026-12-06.txt](summary_2026-12-06.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-12-05, 2026-12-06)
Total scanned : 120
Bad reports   : 20  (16.7%)

Issue breakdown:
  DCF_GAP                 17  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE                4  same ticker+type+date with a -2 / -3 suffix
  RR_MISMATCH              1  a stated R/R matches neither target from its own entry/stop
  RR_TOO_LOW               1  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price

------------------------------------------------------------

All scanned reports
Total scanned : 2696
Bad reports   : 208  (7.7%)

Issue breakdown:
  DCF_GAP                104  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE               98  same ticker+type+date with a -2 / -3 suffix
  STALE_PRICE             19  a newer completed session existed before the report date
  VALUATION_OVERRIDE       4  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)
  ARITHMETIC               4  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  RR_MISMATCH              3  a stated R/R matches neither target from its own entry/stop
  RR_TOO_LOW               3  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price
  DERIVATION               2  a step of a $$ … $$ or $ … $ equation chain does not recompute (a = b that is false)

Top 10 tickers by bad-report count:
  ktos           13 / 74   bad
  amd            12 / 66   bad
  skhy           12 / 41   bad
  vst            12 / 80   bad
  amzn           11 / 75   bad
  grab           11 / 78   bad
  mrvl           11 / 38   bad
  pltr           11 / 74   bad
  sndk           11 / 23   bad
  tsla           11 / 66   bad

CSV written → qa/bad_reports_2026-12-06.csv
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
| CSV | [llm_review_2026-12-06.csv](llm_review_2026-12-06.csv) |
| Full summary | [llm_review_2026-12-06.txt](llm_review_2026-12-06.txt) |

```

============================================================
Reports reviewed : 197
Mean score       : 4.09 / 5

Verdict breakdown (197 grounded):
  pass             116
  warn              62
  fail              19

Mean score by dimension:
  data_integrity   4.17
  completeness     4.54
  depth            4.07
  consistency      4.19
  language         4.62

Failed review (19):
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-05_openai.md
      → 報告引用極不合理的獲利數據，如第 3.3 節「營業利益率 74.6%」與第 11.5 節「最新季度資料另列 80.7%」，記憶體製造商不可能達到此等營業利益率水準。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-06_openai.md
      → 報告引用之財務數據嚴重悖離記憶體產業現實，宣稱 FY2026「TTM 營收 $133.19B」、「毛利率 80.7%」與「營業利益率 74.6%」，屬明顯虛構或異常失真數據。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-05_openai.md
      → 報告出現不合理數據：TTM 營業利益率高達 74.5%（第 3.3 節）且淨利率達 70.1%，對於記憶體製造業屬極端異常之財務數據。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-06_openai.md
      → 報告第 3.3 節記載 SK hynix 的「TTM 營業利益率 74.5%」與「淨利率 70.1%」，對記憶體硬體製造商而言屬於明顯不合理之極端異常數值。
  sndk         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/sndk/fundamental_analysis_2026-12-05_openai.md
      → 報告引用 NAND 記憶體製造商毛利率達 80.0% 及單季營業利益率達 79.6%（TTM 72.5%），極度偏離儲存硬體產業之真實獲利常態。
  0050         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/0050/market_news_2026-12-05_gemini.md
      → 報告稱成分股「任何剔除或納入」都會引發「數百億至上千億元」被動交易，將約3兆元追蹤資產規模直接等同換股交易額，金額推論明顯誇大。
  amzn         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/amzn/market_news_2026-12-05_gemini.md
      → 報告稱「股價當日收報 252.76 美元」，但可信流水線紀錄的 2026-12-04 收盤價為 254.52，且報告標頭也列 254.52，收盤數據互相矛盾。
  ant          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/ant/market_news_2026-12-06_gemini.md
      → 「高階 AI 推理結合量子演算法已對現行公鑰加密架構產生潛在破壞力」混淆 AI 與量子運算對加密的威脅，屬重大技術性錯誤。
  avav         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/avav/market_news_2026-12-05_gemini.md
      → 新聞摘要列出 AVAV 股價「$105.68」，與可信流水線提供的 2026-12-04 收盤價「104.06」不符，構成數據誠信問題。
  ktos         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/ktos/market_news_2026-12-06_gemini.md
      → 報告在深度分析中稱 KTOS 於 2026-12-04 收於 30.84 美元，與流水線提供的收盤價 30.89 美元不符。
  mrvl         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mrvl/market_news_2026-12-06_gemini.md
      → 新聞摘要稱資料中心營收為「2.65 億美元」，但其他段落寫為「26.5 億美元」；兩者相差 10 倍，造成核心財務數字重大矛盾。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-05_gemini.md
      → Anthropic IPO 金額換算前後矛盾：新聞標題寫「$93.5 Billion IPO」，正文卻多次寫「93.5 億美元」；前者應換算為 935 億美元，差距達十倍。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-06_gemini.md
      → 報告多次稱 Anthropic 完成「935 億美元首次公開發行」或「巨額 IPO」，將 935 億美元直接描述為 IPO 規模，屬重大且高度不合理的數字表述，未清楚區分募資額與公司估值。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-05_gemini.md
      → 公司概覽稱 SK hynix「成立於 1949 年」，但公司前身 Hyundai Electronics 成立於 1983 年，這是明確的基本公司資料錯誤。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-06_gemini.md
      → 公司概覽稱 SK hynix「成立於 1949 年」，但其前身 Hyundai Electronics 成立於 1983 年，這是明確的公司基本資料錯誤。
  spcx         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/spcx/market_news_2026-12-05_gemini.md
      → 報告多次稱 Bernstein 預測 2031 年營收達「7,920 億美元」，這對文中描述的業務規模是極端且缺乏合理性檢核的數字，足以動搖核心長線論點。
  spcx         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/spcx/market_news_2026-12-06_gemini.md
      → 報告稱 Bernstein 預估 SPCX「2031 年營收可達 7,920 億美元」，並以此支撐長期估值，但此預測規模極端且缺乏可檢驗的推導，數字可信度存疑。
  vst          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/vst/market_news_2026-12-05_gemini.md
      → 專案金額前後矛盾：新聞標題及摘要稱「$2.3B」或「23 億美元」，但多處內文稱「2.3 億美元」，相差十倍，影響核心事件判讀。
  vti          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/vti/market_news_2026-12-06_gemini.md
      → 基金名稱寫成「Vanguard Morningstar Total Stock Market ETF」，與 VTI 的正式名稱不符，屬基本標的資料錯誤。

CSV written → qa/llm_review_2026-12-06.csv (81 row(s))
```

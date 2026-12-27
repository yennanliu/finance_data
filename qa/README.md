# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-12-27 |
| Bad reports, last 2 days | 19  (18.3%) |
| Bad reports, all scanned | 426 |
| CSV | [bad_reports_2026-12-27.csv](bad_reports_2026-12-27.csv) |
| Full summary | [summary_2026-12-27.txt](summary_2026-12-27.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-12-26, 2026-12-27)
Total scanned : 104
Bad reports   : 19  (18.3%)

Issue breakdown:
  DCF_GAP                 12  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE                3  same ticker+type+date with a -2 / -3 suffix
  RR_MISMATCH              2  a stated R/R matches neither target from its own entry/stop
  RR_TOO_LOW               2  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price

------------------------------------------------------------

All scanned reports
Total scanned : 1845
Bad reports   : 426  (23.1%)

Issue breakdown:
  DCF_GAP                270  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE              133  same ticker+type+date with a -2 / -3 suffix
  RR_MISMATCH             13  a stated R/R matches neither target from its own entry/stop
  STALE_PRICE             11  a newer completed session existed before the report date
  ARITHMETIC               9  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  STORE_MISMATCH           8  the close the report was given is not the committed price store's close for that date
  RR_TOO_LOW               7  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price
  VALUATION_OVERRIDE       5  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)

Top 10 tickers by bad-report count:
  ktos           30 / 56   bad
  amd            29 / 55   bad
  pltr           29 / 55   bad
  tsla           29 / 55   bad
  vst            29 / 55   bad
  amzn           28 / 55   bad
  mrvl           27 / 27   bad
  sndk           27 / 27   bad
  grab           21 / 55   bad
  nvda           13 / 55   bad

CSV written → qa/bad_reports_2026-12-27.csv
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
| CSV | [llm_review_2026-12-27.csv](llm_review_2026-12-27.csv) |
| Full summary | [llm_review_2026-12-27.txt](llm_review_2026-12-27.txt) |

```

============================================================
Reports reviewed : 166
Mean score       : 4.04 / 5

Verdict breakdown (166 grounded):
  pass             100
  warn              43
  fail              23

Mean score by dimension:
  data_integrity   4.11
  completeness     4.56
  depth            4.07
  consistency      4.22
  language         4.64

Failed review (23):
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-26_openai.md
      → 報告引用美光 TTM 營業利益率達「79.7%」與毛利率「84.6%」，對記憶體製造商而言屬於極端不合理且失真的財務數據。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-27_openai.md
      → 報告引用明顯不合理的極端財務數據，記憶體製造商 TTM 營業利益率達 79.7%（最新一季 82.9%）及毛利率 84.6%，嚴重背離半導體硬體製造實務。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-26_openai.md
      → 報告指出 2026 Q3 營業利益率達 79.7% 且 TTM 營業利益率達 74.5%，對記憶體製造商而言數值明顯失真且不合理。
  sndk         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/sndk/fundamental_analysis_2026-12-26_openai.md
      → 第 3.3 節將記憶體製造商之「TTM 毛利率 80.0%」與「最新季營業利益率 79.6%」列為實際數據，明顯脫離儲存硬體產業的合理財務現實。
  2330.tw      market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/2330.tw/market_news_2026-12-26_gemini.md
      → 報告將「2026-12-23」列為「Q1 FY2026 earnings call transcript」新聞日期，並稱第一季財報為近期資訊；第一季財報時點與此日期明顯不合，核心數據的時序可信度存疑。
  ant          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/ant/market_news_2026-12-26_gemini.md
      → 報告將 Anthropic 描述為「NASDAQ: ANT」，並稱其「正式被納入 Nasdaq-100」；這些關鍵上市與指數身分主張可信度極低，卻被當作已確認事實反覆分析。
  goog         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/goog/market_news_2026-12-26_gemini.md
      → 報告稱「蘋果產生的自由現金流甚至達到微軟、Meta、Alphabet 與亞馬遜總和的兩倍」，這一財務比較明顯不合理，足以動搖數據可信度。
  grab         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/grab/market_news_2026-12-26_gemini.md
      → 公司概覽稱 Grab 業務涵蓋「柬埔寨、印尼、馬來西亞、緬甸、菲律賓、新加坡、泰國及越南等八個國家」，其中柬埔寨與緬甸業務資訊已過時，造成公司營運版圖的重大事實錯誤。
  ktos         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/ktos/market_news_2026-12-26_gemini.md
      → 報告稱 Ondas「獲得美國陸軍價值最高達 5 億美元」合約，但所列新聞標題指出陸軍選定的是 DZYNE，將合約錯誤歸給 Ondas。
  mrvl         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mrvl/market_news_2026-12-26_gemini.md
      → 報告多次稱 Marvell 與 Lumentum 有「1,150 億美元」交易，金額極不尋常，卻未提供交易結構或估值脈絡，屬重大數據可信度疑慮。
  mrvl         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mrvl/market_news_2026-12-27_gemini.md
      → 報告多處將「Lumentum 與 Marvell 規模達 1,150 億美元的交易案」當作待北京核准的重大交易，金額與交易敘述極不可信，並據此推演監管及股價影響。
  msft         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/msft/market_news_2026-12-26_gemini.md
      → 「美國超大規模廠商 2027 年的支出規模將達到約 1.7 兆美元」作為單一年度支出數字極不合理，且報告未說明它是其他期間或口徑的數字。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-26_gemini.md
      → 公司概覽稱美光採「四大營運部門」並列出雲端記憶體、核心資料中心等部門，與美光實際對外揭露的業務分部不符。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-27_gemini.md
      → 報告稱美光「承諾提撥 30 億美元確保稀土供應穩定」，並將其描述為供應鏈投資與資本承諾，但未交代這項異常龐大的安排如何落實，數字可信度存疑。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-26_gemini.md
      → 報告稱「Anthropic（NASDAQ:ANT）」股價達「160 美元」、估值「2.1 兆美元」，並稱其在 QQQ 中有顯著權重；這些關鍵數字與其作為 QQQ 成分股的說法極不可信，且支撐了多處分析結論。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-27_gemini.md
      → 報告稱「Anthropic（NASDAQ: ANT）」並稱其股價達「160 美元」、市值「2.1 兆美元」，但把 Anthropic 當作上市公司及 QQQ 成分股的核心敘述明顯不可信。
  rklb         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/rklb/market_news_2026-12-26_gemini.md
      → 報告多處將「正式完成了對 Iridium Communications 高達 80 億美元的收購」寫成既成事實，並據此推導營收、現金流與競爭地位轉變；這項重大交易主張高度可疑，足以使核心分析失真。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-26_gemini.md
      → 公司概覽稱 SK hynix「成立於 1949 年」，此公司成立年份有誤。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-26_gemini.md
      → 核心合約金額出現十倍單位矛盾：文中寫「88.9 億美元（$88.9 Billion）」；88.9 億美元等於 $8.89 billion，而非 $88.9 billion。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-27_gemini.md
      → 合約金額前後不一：多處寫「889 億美元（$88.9 Billion）」，但「關鍵洞察」寫成「88.9 億美元」，相差十倍。

CSV written → qa/llm_review_2026-12-27.csv (66 row(s))
```

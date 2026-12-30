# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-12-30 |
| Bad reports, last 2 days | 30  (24.2%) |
| Bad reports, all scanned | 471 |
| CSV | [bad_reports_2026-12-30.csv](bad_reports_2026-12-30.csv) |
| Full summary | [summary_2026-12-30.txt](summary_2026-12-30.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-12-29, 2026-12-30)
Total scanned : 124
Bad reports   : 30  (24.2%)

Issue breakdown:
  DCF_GAP                 22  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE               13  same ticker+type+date with a -2 / -3 suffix
  ARITHMETIC               1  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  VALUATION_OVERRIDE       1  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)

------------------------------------------------------------

All scanned reports
Total scanned : 2046
Bad reports   : 471  (23.0%)

Issue breakdown:
  DCF_GAP                306  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE              146  same ticker+type+date with a -2 / -3 suffix
  RR_MISMATCH             13  a stated R/R matches neither target from its own entry/stop
  STALE_PRICE             11  a newer completed session existed before the report date
  ARITHMETIC              10  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  STORE_MISMATCH           8  the close the report was given is not the committed price store's close for that date
  RR_TOO_LOW               8  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price
  VALUATION_OVERRIDE       6  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)

Top 10 tickers by bad-report count:
  ktos           33 / 62   bad
  amd            32 / 61   bad
  pltr           32 / 61   bad
  tsla           32 / 61   bad
  vst            32 / 61   bad
  amzn           31 / 61   bad
  mrvl           30 / 30   bad
  sndk           30 / 30   bad
  grab           25 / 61   bad
  mu             14 / 31   bad

CSV written → qa/bad_reports_2026-12-30.csv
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
| CSV | [llm_review_2026-12-30.csv](llm_review_2026-12-30.csv) |
| Full summary | [llm_review_2026-12-30.txt](llm_review_2026-12-30.txt) |

```

============================================================
Reports reviewed : 196
Mean score       : 4.13 / 5

Verdict breakdown (196 grounded):
  pass             121
  warn              58
  fail              17

Mean score by dimension:
  data_integrity   4.21
  completeness     4.56
  depth            4.11
  consistency      4.24
  language         4.66

Failed review (17):
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-29_openai.md
      → 報告列出 MU『TTM 營業利益率 79.7%』及『最新一季 82.9%』，對記憶體製造商而言嚴重背離產業現實，屬明顯不合理的數據捏造。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-30_openai.md
      → 報告宣稱記憶體製造商 MU 之「TTM 營業利益率 79.7%」與「TTM 毛利率 84.6%」，數據極度脫離產業現實與商業常理。
  tsm          fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/tsm/fundamental_analysis_2026-12-29_openai-2.md
      → 報告中財務數據幣別與單位嚴重錯亂，如「TTM 營收 4.94T、TTM FCF 1.46T、市值 $1.78T、TTM 現金及短期投資另列 4,016,968」，將新台幣與美元直接混用導致 FCF Yield 算成荒謬的
  meta         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/meta/market_news_2026-12-29_gemini.md
      → TikTok 罰款在摘要寫作「1.91 億歐元（約 €1.91 billion）」，兩種金額相差 10 倍；後文則多次寫「1.91 億歐元」，造成重大數字矛盾。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-29_gemini.md
      → 報告稱美光有「雲端記憶體事業部、核心資料中心事業部、行動與客戶端事業部，以及車用與嵌入式事業部」等四大營運部門，並稱公司拓展「用於先進封裝的碳化矽（SiC）解決方案」，公司概覽存在重大業務資訊錯誤。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-12-30_gemini.md
      → 報告將「至 2028 財年將進行約 3,000 億美元的庫藏股回購」列為潛在下檔支撐；此規模對美光而言極不合理，雖標示未經證實，仍在洞察與情緒評估中反覆作為利多依據。
  nbis         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/nbis/market_news_2026-12-29_gemini.md
      → 報告以「95.17 美元」描述 NBIS 股價，與流水線提供的 2026-12-28 收盤價「93.86」不符，構成股價數據誠信問題。
  orcl         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/orcl/market_news_2026-12-29_gemini.md
      → 報告把「6,380 億美元」積壓訂單中「未來 12 個月約 15%」直接表述為現金轉換率，並據此推論現金流；未區分訂單認列與實際收款，屬關鍵財務口徑混用。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-29_gemini.md
      → 報告稱 Anthropic「股價創下 160 美元歷史新高」並「估值衝上 2.1 兆美元」，將未上市公司描述為有公開股價，且數字極不合理，屬重大數據誠信問題。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-30_gemini.md
      → 報告稱 Anthropic 為「NASDAQ: ANT」、股價「160 美元」、估值「2.1 兆美元」，並稱 QQQ 投資人「直接受惠」；但未證明該公司是 QQQ 成分股，將其漲幅描述為 QQQ 的直接支撐，構成重大數據
  rklb         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/rklb/market_news_2026-12-29_gemini.md
      → 報告將「80 億美元的 Iridium 交易」描述為已獲 FCC 批准並完成交割，並據此推演 Rocket Lab 的業務與財務影響；這是重大且高度可疑的交易事實，足以使核心分析失去可信度。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-29_gemini.md
      → 公司概覽稱 SK 海力士「成立於 1949 年」，與公司於 1983 年成立的事實不符，屬明確的公司基本資料錯誤。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-30_gemini.md
      → 公司概覽稱 SK hynix「成立於 1949 年」，公司沿革資料有明顯錯誤。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2026-12-30_gemini.md
      → 報告將「889 億美元的長期合約」當作巨大訂單儲備與防禦緩衝，卻未區分合約期限、約束力或可認列金額；相對文中列出的約 990 億美元市值，這一數字的可信度高度可疑。
  soxq         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/soxq/market_news_2026-12-29_gemini.md
      → 報告將「當前價格」列為 77.36 美元，與可信流水線提供的 2026-12-28 收盤價 77.31 美元不符。
  spcx         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/spcx/market_news_2026-12-30_gemini.md
      → 報告將「2027 年新增 10 GW 的 AI 算力產能」作為核心成長論據，數量級極端，卻未清楚區分分析師推測與已確認的公司計畫。
  vst          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/vst/market_news_2026-12-29_gemini.md
      → 報告將「Vistra、Amazon 及 X-energy」描述為在賓州共同推進「960 MW」及「12 座」SMR 專案，並稱 Amazon 與 Vistra 簽訂「20 年」核電協議；這把不同合作／專案拼接成 Vist

CSV written → qa/llm_review_2026-12-30.csv (75 row(s))
```

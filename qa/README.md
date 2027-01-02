# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2027-01-02 |
| Bad reports, last 2 days | 18  (16.2%) |
| Bad reports, all scanned | 512 |
| CSV | [bad_reports_2027-01-02.csv](bad_reports_2027-01-02.csv) |
| Full summary | [summary_2027-01-02.txt](summary_2027-01-02.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2027-01-01, 2027-01-02)
Total scanned : 111
Bad reports   : 18  (16.2%)

Issue breakdown:
  DCF_GAP                 17  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  ARITHMETIC               1  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures

------------------------------------------------------------

All scanned reports
Total scanned : 2247
Bad reports   : 512  (22.8%)

Issue breakdown:
  DCF_GAP                342  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE              148  same ticker+type+date with a -2 / -3 suffix
  RR_MISMATCH             13  a stated R/R matches neither target from its own entry/stop
  ARITHMETIC              12  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  STALE_PRICE             11  a newer completed session existed before the report date
  RR_TOO_LOW               9  a recommended strategy's reward/risk to T1 is below 1 : 1.5, or its T1 is the current price
  STORE_MISMATCH           8  the close the report was given is not the committed price store's close for that date
  VALUATION_OVERRIDE       6  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)
  DERIVATION               1  a step of a $$ … $$ or $ … $ equation chain does not recompute (a = b that is false)

Top 10 tickers by bad-report count:
  ktos           36 / 68   bad
  tsla           36 / 67   bad
  amd            35 / 67   bad
  pltr           35 / 67   bad
  vst            35 / 67   bad
  amzn           34 / 67   bad
  mrvl           33 / 33   bad
  sndk           33 / 33   bad
  grab           28 / 67   bad
  mu             17 / 34   bad

CSV written → qa/bad_reports_2027-01-02.csv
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
| CSV | [llm_review_2027-01-02.csv](llm_review_2027-01-02.csv) |
| Full summary | [llm_review_2027-01-02.txt](llm_review_2027-01-02.txt) |

```

============================================================
Reports reviewed : 182
Mean score       : 4.05 / 5

Verdict breakdown (182 grounded):
  pass             108
  warn              50
  fail              24

Mean score by dimension:
  data_integrity   4.13
  completeness     4.52
  depth            4.08
  consistency      4.17
  language         4.64

Failed review (24):
  ant          fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/ant/fundamental_analysis_2027-01-01_openai.md
      → 數據存在極端荒謬與幻覺，如第 3.3 節出現「TTM 淨利資料為 -$120.897B」及第 4.3 節「總債務 $134.99B」，並將 ANT 錯誤指認為未上市的 Anthropic。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2027-01-01_openai.md
      → 報告中 MU 的 TTM 營收達 $183.16B、毛利率 84.6%、營業利益率 79.7%，顯著背離記憶體製造業的合理營運常理與實際規模。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2027-01-02_openai.md
      → 報告引用「TTM 營業利益率 79.7%」及「最新季度 82.9%」，對記憶體製造商而言嚴重脫離產業現實與合理獲利結構。
  2317.tw      market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/2317.tw/market_news_2027-01-02_gemini.md
      → 「本期（最近 14 天）無與 2317.TW 相關的可用新聞」後未提供任何新聞內容或影響分析，市場新聞報告的核心資訊缺席。
  amd          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/amd/market_news_2027-01-02_gemini.md
      → OpenAI／博通新聞標題寫「$15.7 Billion」，正文卻稱「15.7 億美元」；15.7 billion 應為 157 億美元，金額少報十倍。
  ant          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/ant/market_news_2027-01-02_gemini.md
      → 報告把 Anthropic, PBC 描述為可公開交易的「ANT」，並稱「收盤報 144.70 美元」及「單日蒸發超過 1,100 億美元」；Anthropic 並非上市公司，這些股價與市值敘述建立在不存在的公開股票交易
  grab         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/grab/market_news_2027-01-01_gemini.md
      → 公司概覽稱 Grab 營運於「柬埔寨、印尼、馬來西亞、緬甸、菲律賓、新加坡、泰國及越南等八個國家」，其中市場版圖與國家數量有明顯錯誤。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2027-01-01_gemini.md
      → 公司概覽稱美光「積極研發用於先進封裝的碳化矽（SiC）解決方案」，將非美光記憶體產品業務的內容當成公司產品描述，屬重大事實錯誤。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2027-01-02_gemini.md
      → 公司概覽將營運部門列為「雲端記憶體事業部」與「核心資料中心事業部」等，並稱投入「先進封裝所需的碳化矽（SiC）解決方案研發」，對美光業務與產品的描述明顯失真。
  nvda         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/nvda/market_news_2027-01-01_gemini.md
      → 2026 年跌幅在正文分別寫為「28%」與「27%」，且引用的 12 月 29 日標題稱「24%」；報告未交代統計時點或口徑差異，數字互相衝突。
  nvda         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/nvda/market_news_2027-01-02_gemini.md
      → 三星電機投資金額前後不一：正文稱「6.75 億美元」，新聞清單卻稱「$6.75 billion」，相差十倍。
  orcl         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/orcl/market_news_2027-01-02_gemini.md
      → 核心融資金額多處寫「15.7 億美元」，但新聞標題為「$15.7 billion」，即 157 億美元；報告另寫「約 160 億美元」，同一交易金額相差十倍。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2027-01-01_gemini.md
      → 報告稱「Anthropic（NASDAQ: ANT）」股價反彈 119%、市值達「2.1 兆美元」，並稱其挹注 QQQ 的 NAV；Anthropic 並非公開上市公司，該股票與市值說法不成立。
  rklb         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/rklb/market_news_2027-01-02_gemini.md
      → 報告多處把「80 億美元 Iridium 併購交易已獲 FCC 核准」當成既成事實，並據此推演融資、稀釋與股價反應；但所列的 Seeking Alpha 標題是「The Neutron-Iridium Combinati
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2027-01-01_gemini.md
      → 公司概覽稱 SK hynix「成立於 1949 年」，此公司沿革資訊錯誤。
  sndk         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sndk/market_news_2027-01-01_gemini.md
      → 長期合約金額前後相差十倍：摘要寫「889 億美元」，但多處寫「88.9 億美元」；後者不等於報導標題所示的 88.9 billion 美元。
  sofi         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/sofi/market_news_2027-01-01_gemini.md
      → 報告將「2026 年全年營收強勁增長約 44%」及「2026 年營收增長 44%」寫成已確認結果，但同時稱「預計於 2027 年 1 月公布」財報；在年報尚未公布時，不能把全年數字當作已實現事實。
  soxq         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/soxq/market_news_2027-01-02_gemini.md
      → 報告稱 2027 年 7 月到期選擇權是「長達一年半以上」；以報告日期 2027-01-02 計算，距到期僅約六個半月，時間描述明顯錯誤。
  spcx         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/spcx/market_news_2027-01-01_gemini.md
      → 報告將 SpaceX 描述為「SPCX」股票，並稱「市場上 40 位分析師」給出目標價 251.71 USD；SpaceX 的上市身分及此分析師共識是核心市場數據，報告未能建立其可信性。
  spcx         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/spcx/market_news_2027-01-02_gemini.md
      → 報告稱 UBS 目標價建立在「2031 年年發射 1,500 次」之上；相較文中「2026 年完成 5 次」，此規模躍升極不合理，卻被當作估值前提反覆陳述。

CSV written → qa/llm_review_2027-01-02.csv (74 row(s))
```

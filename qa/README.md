# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-11-30 |
| Bad reports, last 2 days | 16  (14.2%) |
| Bad reports, all scanned | 60 |
| CSV | [bad_reports_2026-11-30.csv](bad_reports_2026-11-30.csv) |
| Full summary | [summary_2026-11-30.txt](summary_2026-11-30.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-11-29, 2026-11-30)
Total scanned : 113
Bad reports   : 16  (14.2%)

Issue breakdown:
  DCF_GAP                 14  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DERIVATION               1  a step of a $$ … $$ or $ … $ equation chain does not recompute (a = b that is false)
  ARITHMETIC               1  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  VALUATION_OVERRIDE       1  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)

------------------------------------------------------------

All scanned reports
Total scanned : 2247
Bad reports   : 60  (2.7%)

Issue breakdown:
  DCF_GAP                 41  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  STALE_PRICE             13  a newer completed session existed before the report date
  DUPLICATE               11  same ticker+type+date with a -2 / -3 suffix
  DERIVATION               2  a step of a $$ … $$ or $ … $ equation chain does not recompute (a = b that is false)
  ARITHMETIC               1  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  VALUATION_OVERRIDE       1  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)

Top 10 tickers by bad-report count:
  skhy            5 / 34   bad
  amd             4 / 53   bad
  amzn            4 / 62   bad
  grab            4 / 65   bad
  ktos            4 / 60   bad
  mrvl            4 / 31   bad
  pltr            4 / 61   bad
  sndk            4 / 16   bad
  tsla            4 / 53   bad
  vst             4 / 67   bad

CSV written → qa/bad_reports_2026-11-30.csv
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
| CSV | [llm_review_2026-11-30.csv](llm_review_2026-11-30.csv) |
| Full summary | [llm_review_2026-11-30.txt](llm_review_2026-11-30.txt) |

```

============================================================
Reports reviewed : 186
Mean score       : 3.96 / 5

Verdict breakdown (186 grounded):
  pass             104
  warn              54
  fail              28

Mean score by dimension:
  data_integrity   4.03
  completeness     4.51
  depth            3.98
  consistency      4.12
  language         4.59

Failed review (28):
  ant          fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/ant/fundamental_analysis_2026-11-30_openai.md
      → 報告開頭 Frontmatter 標註「rating: 買入」，但第 1.0 節與第 11.1 節均明確定調為「觀望（非 MOS 規則評級）」，前後核心評級直接矛盾。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-11-29_openai.md
      → 記憶體製造商 MU 的 TTM 毛利率達 80.7%、TTM 營業利益率達 74.6%（第 11.5 節更標示最新季度達 80.7%），嚴重脫離記憶體硬體製造業的合理獲利率水準。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-11-30_openai.md
      → 第 1 章與第 3.3 節宣稱美光「TTM 營收 $133.19B」及「TTM 營業利益率 74.6%（最新一季 80.7%）」，屬於嚴重脫離記憶體產業現實的捏造數字。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-11-29_openai.md
      → 數據存在極端荒謬的捏造：報告第 3 章稱 SK hynix『TTM 營業利益率 74.5%』及『TTM 淨利率 70.1%』，嚴重偏離半導體與記憶體製造業的合理獲利結構。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-11-30_openai.md
      → 報告第 3.3 節聲稱 TTM 營業利益率為 74.5%、淨利率達 70.1%，對於半導體記憶體製造業而言嚴重偏離合理商業常態，存在明顯數據失真與幻覺。
  sndk         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/sndk/fundamental_analysis_2026-11-29_openai.md
      → 報告稱 NAND 儲存製造商 SNDK 之「TTM 營業利益率 72.5%」、「最新季度營業利益率 79.6%」及「毛利率 TTM 80.0%」，嚴重悖離半導體記憶體硬體製造業的合理利潤水準。
  0050         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/0050/market_news_2026-11-29_gemini.md
      → 報告稱 0050「盤中零股成交量激增至 7,000 萬股」，數量極端龐大，足以重大影響判讀，應確認數字與交易口徑。
  6643.tw      market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/6643.tw/market_news_2026-11-30_gemini.md
      → 報告稱「本期（最近 14 天）無與 6643.TW 相關的可用新聞」，但沒有進一步整理事件脈絡或說明對公司的影響，市場新聞分析內容不足。
  amzn         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/amzn/market_news_2026-11-30_gemini.md
      → Lone Pine 持股金額前文寫「13.9 億美元」，市場情緒表卻寫「$13.9B」，相差十倍，且該金額是重要投資論據。
  avav         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/avav/market_news_2026-11-29_gemini.md
      → 報告同時稱股價「自高點累計下跌了 66%」，又稱「相較 52 週高點回檔幅度甚至接近 80%」，兩者均以高點為基準，且未交代不同計算口徑，數字互相衝突。
  crwv         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/crwv/market_news_2026-11-30_gemini.md
      → 關鍵融資金額前後相差十倍：摘要與多處寫「45 億美元」／「4.5 billion」，但深度分析及關鍵洞察寫「4.5 億美元」，兩者分別為 45 億與 4.5 億。
  goog         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/goog/market_news_2026-11-29_gemini.md
      → 報告將「FCC 核准 SpaceX 部署軌道衛星資料中心」及「最多 1 million satellites」當作已核准事實，可能把申請或提案誤述為正式授權，屬重大新聞事實風險。
  grab         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/grab/market_news_2026-11-29_gemini.md
      → 公司概覽稱 Grab「營運遍及東南亞八大市場」，並將「緬甸」列為營運地；Grab 已於 2022 年退出緬甸，市場數量與營運範圍因此不準確。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-11-30_gemini.md
      → 報告稱美光與 SK 海力士「高達 80% 的利潤率」，並進一步明確寫成「80% 的毛利率」；此公司整體利潤率數字極不合理，且被用來支撐核心分析。
  nvda         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/nvda/market_news_2026-11-30_gemini.md
      → 報告將 Anthropic 標為「$ANT」，並稱散戶買入其股票；這個上市代號及可交易股票的說法存在重大數據誠信疑慮。
  pltr         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/pltr/market_news_2026-11-30_gemini.md
      → 同一波蘭 Maven 協議的金額前後不一：正文稱「5 年、總金額達 3 億美元」，來源索引第 15 項卻稱「~$100M Maven agreement」，未解釋兩者差異。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-11-29_gemini.md
      → 報告多次稱「通用汽車（GM）將納入」那斯達克 100；GM 在紐約證券交易所上市，這與該指數的納入資格不符，是核心新聞事實錯誤。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-11-30_gemini.md
      → 報告將「Stock Market Today: Nasdaq (QQQ) Plunges 4.5%」列為 2026-11-26 的行情；該日為感恩節，美股休市，所述當日跌幅不可能發生。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-11-29_gemini.md
      → 報告多次稱 SK hynix 營業利益率達「80%」，這對記憶體製造商而言明顯不合理，並被用作估值分析的重要依據。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-11-30_gemini.md
      → 報告多處將「80% 營業利益率」當作 SK hynix 與美光的實際表現；對記憶體製造商而言，此數值極不合理，足以動搖核心分析。

CSV written → qa/llm_review_2026-11-30.csv (82 row(s))
```

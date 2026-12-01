# Report Quality Audit

Two stages, in order. Stage 1 is deterministic and free; stage 2 asks
an LLM to judge what regex cannot see.

## Stage 1 — rule-based scan (`scripts/check_report_quality.py`)

| Field | Value |
|-------|-------|
| Last run | 2026-12-01 |
| Bad reports, last 2 days | 38  (26.2%) |
| Bad reports, all scanned | 91 |
| CSV | [bad_reports_2026-12-01.csv](bad_reports_2026-12-01.csv) |
| Full summary | [summary_2026-12-01.txt](summary_2026-12-01.txt) |
| Retention | 10 most recent runs (older files pruned by `scripts/prune_qa.py`) |

## Latest Summary

```

============================================================

Recent — last 2 UTC days (2026-11-30, 2026-12-01)
Total scanned : 145
Bad reports   : 38  (26.2%)

Issue breakdown:
  DCF_GAP                 19  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE               18  same ticker+type+date with a -2 / -3 suffix
  DERIVATION               1  a step of a $$ … $$ or $ … $ equation chain does not recompute (a = b that is false)
  ARITHMETIC               1  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  STORE_BEHIND             1  the committed price store ends days before the close the report was given: the nightly store update is stuck

------------------------------------------------------------

All scanned reports
Total scanned : 2342
Bad reports   : 91  (3.9%)

Issue breakdown:
  DCF_GAP                 54  the computed DCF value is more than 50% away from the price: a reading to review, not an arithmetic error
  DUPLICATE               29  same ticker+type+date with a -2 / -3 suffix
  STALE_PRICE             13  a newer completed session existed before the report date
  DERIVATION               2  a step of a $$ … $$ or $ … $ equation chain does not recompute (a = b that is false)
  ARITHMETIC               2  a derived valuation (§8.8 total, MOS, DCF premium) does not recompute from the report's own figures
  STORE_BEHIND             1  the committed price store ends days before the close the report was given: the nightly store update is stuck
  VALUATION_OVERRIDE       1  the §8.8 table is not the methods and weights the pipeline computed (front matter `valuation`)

Top 10 tickers by bad-report count:
  skhy            7 / 36   bad
  amd             6 / 56   bad
  ktos            6 / 63   bad
  mrvl            6 / 33   bad
  sndk            6 / 18   bad
  vst             6 / 70   bad
  amzn            5 / 64   bad
  grab            5 / 67   bad
  pltr            5 / 63   bad
  tsla            5 / 55   bad

CSV written → qa/bad_reports_2026-12-01.csv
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
| CSV | [llm_review_2026-12-01.csv](llm_review_2026-12-01.csv) |
| Full summary | [llm_review_2026-12-01.txt](llm_review_2026-12-01.txt) |

```

============================================================
Reports reviewed : 222
Mean score       : 4.07 / 5

Verdict breakdown (222 grounded):
  pass             133
  warn              62
  fail              26
  PARSE_ERROR        1

Mean score by dimension:
  data_integrity   4.13
  completeness     4.57
  depth            4.08
  consistency      4.18
  language         4.64

Failed review (26):
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-11-30_openai.md
      → 報告第 3.3 節與第 11.5 節指出 MU 最新一季營業利益率達 80.7%、TTM 營業利益率達 74.6%，毛利率達 80.7%，對記憶體製造商而言明顯不合理且失真。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-01_openai-2.md
      → 報告宣稱 Micron「毛利率（TTM） 80.7%」與「營業利益率 74.6%」，完全脫離記憶體製造業的物理與產業常態，屬明顯數據失真。
  mu           fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/mu/fundamental_analysis_2026-12-01_openai.md
      → 報告宣稱 MU「TTM 營業利益率 74.6%」及「毛利率 80.7%」，記憶體製造商出現此等極端利潤率屬嚴重不合理且不可信之數據。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-11-30_openai.md
      → 報告引用記憶體製造商 TTM 營業利益率達 74.5% 及淨利率 70.1%，嚴重偏離半導體硬體製造業常態與合理盈利水準。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-01_openai-2.md
      → 第 3.3 節與 5.1 節引用的「TTM 營業利益率 74.5%」及淨利「KRW 188.90T」對記憶體製造商而言嚴重偏離產業常理，隱含近 70% 的淨利率，數據顯著失真。
  skhy         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/skhy/fundamental_analysis_2026-12-01_openai.md
      → 第 3.3 節宣稱 TTM 營業利益率達 74.5%、淨利率達 70.1%，第 1.2 節單季營業利益 KRW 83.33T 換算利益率達 79.65%，違反半導體記憶體製造業的合理獲利常理。
  sndk         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/sndk/fundamental_analysis_2026-12-01_openai.md
      → 數據嚴重虛構不合理：記憶體製造商 SNDK 出現 TTM 營業利益率 72.5%、最新單季 79.6% 及 TTM 毛利率 80.0% 的極端荒謬數據。
  spcx         fundamental_analysis         /home/runner/work/finance_data/finance_data/ai_gen_report/fundamental/spcx/fundamental_analysis_2026-12-01_openai.md
      → 報告嚴重混淆標的實體，將代號 SPCX 誤認為「Space Exploration Technologies Corp.（SpaceX）」，並憑空套用火箭發射與衛星寬頻業務。
  amzn         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/amzn/market_news_2026-11-30_gemini.md
      → Lone Pine 持股金額前文寫「13.9 億美元」及新聞標題寫「$1.39 Billion」，但市場情緒表格寫「投入 $13.9B 重倉」，金額相差十倍。
  amzn         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/amzn/market_news_2026-12-01_gemini.md
      → 報告稱 Quick 套件消息帶動 AMZN「股價單日上漲 4%」，相關新聞日期列為 2026-11-29（星期日），美股當日休市，這項價格變動的時間表述有明顯疑點。
  ant          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/ant/market_news_2026-11-30_gemini.md
      → 報告稱首日股價接近「115 美元」時估值達「1.8 兆美元」，又稱股價約 91 美元時市值為「1.23 兆美元」；若股數不變，兩組估值與股價變化比例不相符。
  ant          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/ant/market_news_2026-12-01_gemini.md
      → 報告反覆將 Anthropic 描述為已上市公司，並稱「ANT 股票」有「IPO 發行價格」、「12 月 15 日內部人解禁」及「MSCI 指數納入」；這些核心市場事件與上市身分高度可疑，足以使整份行情分析失去可信基礎。
  crwv         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/crwv/market_news_2026-11-30_gemini.md
      → Meta 抵押貸款金額前後相差十倍：摘要稱「45 億美元」，但「關鍵洞察」及深度分析稱「4.5 億美元」，使融資規模及相關影響判斷不可靠。
  mu           market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/mu/market_news_2026-11-30_gemini.md
      → 報告多次稱美光與 SK 海力士有「高達 80% 的利潤率」，並進一步稱美光「80% 的毛利率」；此數字對記憶體製造商極不合理，且未界定指標口徑，構成重大數據可信度問題。
  pltr         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/pltr/market_news_2026-11-30_gemini.md
      → 同一波蘭 Maven 協議的金額口徑不一致：正文稱「5 年、總金額達 3 億美元」，新聞索引第 15 項卻稱「~$100M Maven agreement」，未說明兩者是不同合約或金額範圍。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-11-30_gemini.md
      → 報告稱「Anthropic 即將被納入那斯達克 100 指數」，但 Anthropic 是非上市公司，不能作為指數成分股，屬重大事實錯誤。
  qqq          market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/qqq/market_news_2026-12-01_gemini.md
      → 報告稱「Anthropic 正邁向納入那斯達克 100 指數」，並稱 QQQ 持有人將「直接持有這家 Claude 模型開發商的股權」；未說明其上市身份，而納入指數及由 QQQ 持有均以可交易上市證券為前提，這是重大事實
  rklb         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/rklb/market_news_2026-12-01_gemini.md
      → 報告稱 Neutron 已簽署「5.15 億美元發射訂單」，又稱公司「在手積壓訂單規模達到 3.57 億美元」；若後者是公司總 backlog，便低於報告所述的 Neutron 訂單，數字口徑明顯矛盾。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-11-30_gemini.md
      → 報告多處將 SK hynix 的營業利益率稱為「80%」，對記憶體製造商而言極不合理，且據此推論獲利與估值，屬重大數據可信度問題。
  skhy         market_news                  /home/runner/work/finance_data/finance_data/ai_gen_report/market_news/skhy/market_news_2026-12-01_gemini.md
      → 公司概覽稱 SK hynix「成立於 1949 年」，此成立年份有明顯錯誤。

CSV written → qa/llm_review_2026-12-01.csv (89 row(s))
```

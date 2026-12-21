# 修正計畫：估值與 front matter 問題 N1–N7

English version: [REPORT_FIX_PLAN.md](REPORT_FIX_PLAN.md)

針對 2026-12-21 複查（`REPORT_REVIEW.zh-TW.md` 第 0 節）的發現，列出要修什麼、修正順序，
以及每項修正在合併前後如何驗證。

| | |
|---|---|
| **撰寫日期** | 2026-12-21 |
| **範圍** | `REPORT_REVIEW.md` §0.2 的 N1–N7，以及 2330.TW 的 `unparsed` |
| **涉及程式** | `validate/scorecard.py`、`validate/arithmetic.py`、`pipeline.py`、`context/valuation.py`、`config/valuation.py`、`build_docs.py` |
| **不在範圍內** | prompt 修改、模型選擇、技術面報告（沒有待解決的問題） |

---

## 1. 這次工作的原則

1. **不要往市價調參數。** 目標不是讓 DCF 更接近市價。以下每個門檻都在量測效果**之前**
   寫進本計畫。結果看起來不對時，要以經過審查的 commit 修改計畫，而不是順手改門檻。
2. **所有假設都放在 `config/valuation.py`**，並附註原因（CLAUDE.md 的規定）。數字不進
   prompt。
3. **用凍結的輸入量測。** 價格與 Yahoo 欄位每天都在變，直接拿即時資料比較前後，會把程式
   修改和市場變動混在一起。步驟 0 先凍結一次輸入，之後重複播放。
4. **第 3 節每一列是一個 PR。** 每個 PR 附上自己的測試，並在說明中附上前後對照表。

---

## 2. 步驟 0：驗證工具

先做這個，之後每個步驟都會用到。

### 2.1 凍結輸入的估值快照

新增 `scripts/valuation_snapshot.py`，有兩個指令：

| 指令 | 做什麼 | 需要網路 |
|---|---|---|
| `freeze --out DIR` | 對 `scripts/.ticker_schedule.json` 中每檔公司標的，用 `pipeline.py` 的方式抓資料，把 `context.valuation.build()` 的參數（`key`、`info`、`stmt`、`wacc`、`peers`、`price`、`rate`）寫到 `DIR/<ticker>.json` | 是，只需一次 |
| `run --in DIR --csv OUT` | 對每個凍結檔呼叫 `valuation.build()`，每檔輸出一列：類型、DCF 值、DCF 落差、各方法的價值與權重、合理價值、MOS、評級，以及新增的旗標 | 否 |

凍結的資料不 commit，放在 `data/eval/valuation_inputs/<date>/` 或暫存目錄，每個用到
它的 PR 都要註明日期。

**基準線。** 凍結一次，在 `main` 上執行並保留 CSV。之後每個 PR 在自己的分支上跑同一份
凍結資料，再比對兩份 CSV。

### 2.2 離線測試

每項修正都以真實出錯的文字或數字新增 pytest 案例（見第 3 節）。`uv run pytest tests/ -v`
維持完全離線，跟現在一樣。

### 2.3 報告層級檢查

程式通過後，用正式流程重新產生受影響的標的一次，每檔一次 LLM 呼叫：

```bash
gh workflow run daily_analysis.yml -f ticker=<T> -f analysis_type=fundamental-analysis
uv run python scripts/check_report_quality.py --ticker <t> --verbose
```

確認 front matter（`rating`、`rating_computed`、`valuation`、`arithmetic_check`）與
§8.8 表格，都和快照中的那一列一致。

### 2.4 合併之後

每次合併後連續三天的每日執行，都跑 `check_report_quality.py --recent-days 1 --summary`，
把問題數量與評級分布和第 5 節的基準線比較。

---

## 3. 修正項目

依風險排序：先修單純的 bug，估值政策放最後。

### A. N4：「不給評級」被讀成評級（P0，bug）

**原因。** `scorecard.stated_rating()` 從第 1 章第一行含「評級」且只有一個評級詞的句子
取出評級。ANT 那一行是「…不能僅依最新季度高速成長或分析師共識給出買入評級」，所以回傳
買入。接著 `pipeline.verdict()` 優先採用內文評級，而計算出的評級是 None。

**修改。**
- `stated_rating()`：評級詞前面有否定詞（不能、不給、無法、暫不、不宜、不予、不作），或
  該行寫明評級為 `N/A` 時，跳過該行。
- `pipeline.verdict()`：`valuation.rating` 為 None 時，不從內文取評級。規則 20 允許模型
  把計算評級調整一級，沒有計算評級就沒有可調整的對象。
- 這種情況寫入 `rating: N/A`，網站顯示「無評級」而不是空白。

**測試。** ANT 的原句回傳 None。ANT 的第 1 章回傳 None。「評級：**買入**」仍回傳買入。
沒有計算評級的報告得到 `rating: N/A`。

**驗收。** 所有標的的最新報告中，沒有任何報告在缺少 `rating_computed` 時，`rating`
卻不是 `N/A`。

### B. N5 與 2330.TW：不是解析失敗的 `unparsed`（P0，bug）

**原因，N5。** `valuation.methods` 為空時（ANT、CRWV、SPCX），§8.8 沒有表格，
`arithmetic.check()` 回報 `unparsed`。

**原因，2330.TW。** 表格格式正確，但數值沒有貨幣符號（「2,886.09」）。`_VALUE_CELL`
需要 `$` 或結尾的 `TWD`／`元`，公式備援 `_TERM` 需要 `$`。兩者都找不到，結果就是
`unparsed`。接著 `valuation_overrides()` 回報「§8.8 table missing or unreadable」，
這就是最近三天唯一一筆 `VALUATION_OVERRIDE`。

**修改。**
- `pipeline.py`：估值沒有任何方法列時，寫入 `arithmetic_check: n/a`，不執行複算。
- `arithmetic.table_rows()`：從表頭（隱含每股價值或價值）找出數值欄，該欄接受不帶符號的
  數字。
- `check_report_quality.py`：`n/a` 不視為問題。

**測試。** 2330.TW 的 §8.8 解析出 4 項且為 `ok`。沒有數值表頭的無符號表格仍為
`unparsed`，避免讀錯欄位。估值為空的報告得到 `n/a`。

**驗收。** 最新報告的 `arithmetic_check` 只會是 `ok`、`corrected` 或 `n/a`，沒有任何
有估值的報告是 `unparsed`。2330.TW 不再觸發 `VALUATION_OVERRIDE`。

### C. 驗證工具（步驟 0，§2.1）

獨立的 PR，不改變任何行為。**驗收：** 在 `main` 上執行 `run`，每檔的 `valuation`
字串、合理價值與評級，都要與當天報告的 front matter 相同。只要有一列不同，就表示凍結
不忠實，在修好之前 D–F 的結果都不可信。

### D. N2：景氣循環股被正規化到週期高峰（P1，估值）

**原因。** `build_dcf()` 把利潤率從 TTM 收斂到最近 `FCFF_MARGIN_YEARS` = 5 個財年的
中位數。SNDK 是 2025 年分拆的公司，資料庫只有三個財年，剛好是一個谷底和一個高峰，中位數
落在 61.2%。資料庫本身就顯示完整週期的樣子：MU 自 FY2017 起的年度營業利益率從 −36.7%
到 80.7%。

**修改。**
- `config/valuation.py`：新增 `CYCLICAL_MARGIN_YEARS = 10` 與
  `CYCLICAL_MARGIN_MIN_YEARS = 7`。
- `kind == "cyclical"` 時，期末利潤率取最多 10 個財年的中位數。不足 7 年時，改用其他
  `CYCLICAL` 標的中有 7 年以上資料者的完整週期中位數（目前是 MU 與 WDC），並在 DCF
  說明中註明。
- 資本支出不動。SNDK 偏低的資本支出與季報一致，很可能是與 Kioxia 合資的結構，不是資料
  錯誤。修改前要先確認。

**測試。** 用合成資料：10 年週期性利潤率得到 10 年中位數；3 年加同業得到同業中位數；
非循環股仍用 5 年。

**驗收（凍結輸入）。** 只有 4 檔循環股改變，每檔列出前後的期末利潤率、DCF 與評級。
SNDK 的期末利潤率不高於同業完整週期中位數。非循環股沒有任何一列改變。

### E. N3：一個不合理的輸入就決定了評級（P1，估值）

**原因。** Forward P/E 方法是同業中位數 × Yahoo 的 `forwardEps`。NVDA 的預估 EPS
$16.62 讓它自己的 Forward P/E 只有 8.5x，同業中位數卻是 29.1x。要不是 EPS 有問題，就是
同業不可比，結果算出 $484.19，比市價高 243%。

**不採用：** 剔除與其他方法中位數相差 2 倍以上的方法。用最新的 front matter 模擬，29 檔
有估值的標的中有 8 檔觸發。TSLA 的兩個同業方法和 DCF 一致，卻因為分析師共識才是離群值
而被剔除。這個規則是拿鄰居判斷一個方法，而不是看它的輸入。

**修改：檢查輸入，而不是輸出。**
- `config/valuation.py`：新增 `PEER_MULTIPLE_RATIO_MAX = 3.0`。
- `method_values()` 中，公司自身倍數（`forwardPE`、`enterpriseToEbitda` 等）與同業
  中位數相差超過 3 倍（任一方向）時，跳過該相對估值方法，記為無法計算並附原因。§8.8
  已經會列出沒有數值的方法。

**測試。** NVDA 的數字（自身 8.5x、同業 29.1x）會剔除 `fwd_pe` 並附原因。相差 2 倍則
保留。

**驗收（凍結輸入）。** 列出這條規則剔除的每一檔與每個方法，逐一人工判讀是否合理。超過
五分之一不合理時，規則退回重審，不合併。預期 NVDA 合理價值從 $282.77 降到約 $215，
評級維持強烈買入（MOS 約 34%）。這項修正的重點是合理價值，不是評級。

### F. N1 與 N7：評級建立在流程本身不信任的數字上（P1，政策）

**這是政策修改，擁有者已於 2026-12-21 同意（第 4 節）。**

**原因。** DCF 與市價相差超過 50% 時，已經會被標為 `DCF_GAP`（「需要檢視的讀數」），
卻仍保有完整權重，可以產生強烈買入或賣出。同樣地，只剩一個方法時（PLTR 的 DCF 90%；
NBIS、ONDS、PL、RKLB 的 P/S 90%），評級等於只看一個數字。

**修改。**
- `config/valuation.py`：新增 `DCF_GAP_MAX_WEIGHT = 0.20`。
- `weigh()` 中，DCF 觸發 `DCF_GAP_WARN` 時，其占比上限為 20%，其餘非共識方法等比放大。
- DCF 觸發 `DCF_GAP_WARN`，或只剩一個非共識方法時，估值為**低信心**。此時 `rating()`
  把評級限制在減碼至買入之間，front matter 加上 `valuation_confidence: low`。
- §8.8 寫出原因，讓報告說明評級為何被限制。

**預期效果。** 以 2026-12-21 的 front matter 模擬（不含 D 與 E）：29 個評級中有 14 個
改變。11 個賣出變成減碼，3 個強烈買入（MU、SNDK、VST）變成買入。沒有任何評級改變方向。

| 修改前 | 強烈買入 4 · 買入 7 · 持有 5 · 減碼 0 · 賣出 13 |
|---|---|
| 修改後 | 強烈買入 1 · 買入 10 · 持有 5 · 減碼 11 · 賣出 2（AVGO、INTC：沒有 DCF 落差，且不只一個方法） |

這正是這條規則的目的：輸入和市場的分歧大到這個程度時，報告不應落在評級的兩端。擁有者已於
2026-12-21 接受（第 4 節）。

**測試。** 合成一個 DCF +100% 的估值：DCF 權重上限 20%，評級限制在買入。只剩一個方法
時，評級不低於減碼。DCF +40% 不受影響。

**驗收（凍結輸入）。** 評級分布與模擬結果一致，差異只來自 D 與 E。沒有任何評級改變方向
（從買方變賣方或反過來）。

### G. N6：兩份報告結論相反卻互不提及（P2，網站）

**修改。** 在 `build_docs.py` 中，同一檔標的最新的基本面評級與技術面訊號方向相反時（買方
評級配 `signal: bearish`，或賣方評級配 `signal: bullish`），在兩份報告頁與標的索引顯示
標記「基本面與技術面結論相反」。字串加入 `LANG_TEXT` 的 `en` 與 `zh`。prompt 不改，
每份報告仍然各自獨立。

**測試。** 為配對函式寫單元測試。在本機建置網站，確認 NVDA 出現標記。

**驗收。** 只有掃描 front matter 判定為相反的標的出現標記，不多也不少。

---

## 4. 決定事項（2026-12-21 已決定）

| # | 問題 | 決定 | 理由 |
|---|---|---|---|
| 1 | 低信心時是否限制評級？ | **是。** 低信心估值的評級限制在減碼至買入 | 最可能錯的評級，正好是最極端的那些 |
| 2 | 落差超過 50% 時的 DCF 權重上限 | **20%**（`DCF_GAP_MAX_WEIGHT = 0.20`） | DCF 仍列在 §8.8，但不能單獨決定評級。設為 0 會讓 DCF 消失 |
| 3 | 現有報告 | **不處理**，由下一次每日執行自然取代 | 省下每檔一次 LLM 執行。每項修改合併後，以第一次每日執行產生的報告驗收（§2.4） |

PR 5 依此執行。若要再改，須以經過審查的修改更新本表。

---

## 5. 順序與要超越的基準線

| PR | 修正 | 依賴 | 規模 |
|---|---|---|---|
| 1 | A（N4）+ B（N5、2330.TW） | — | 小。只動 validate 與 pipeline |
| 2 | C 驗證工具 | — | 小。新腳本，不改行為 |
| 3 | D（N2） | 2 | 中 |
| 4 | E（N3） | 2 | 小 |
| 5 | F（N1、N7） | 2 | 中 |
| 6 | G（N6） | — | 小。只動網站 |

PR 1、2、6 可以平行進行。

**基準線（最新報告，2026-12-21）。**

| 指標 | 目前 | 六項完成後的目標 |
|---|---|---|
| 有 `rating` 卻沒有 `rating_computed` | 1（ANT） | 0 |
| 有估值卻 `arithmetic_check: unparsed` | 1（2330.TW） | 0 |
| 最近 3 天的 `VALUATION_OVERRIDE` | 1 | 0 |
| 有 DCF 的公司報告中觸發 `DCF_GAP` | 21 份中 12 份 | D 之後循環股減少。旗標本身保留 |
| 低信心估值卻是強烈買入或賣出 | 14 | 0 |
| 相對估值方法的自身倍數與同業相差超過 3 倍 | 至少 1（NVDA） | 0 |
| 基本面與技術面結論相反卻沒有標記 | 至少 1（NVDA） | 0 |
| `pytest tests/` | 1430 passed | 全部通過，加上新案例 |

**完成條件：** 連續三天的每日執行中，每一列都達到目標，並把結果更新到
`REPORT_REVIEW.md` §0.1。

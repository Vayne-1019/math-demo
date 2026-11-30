# 決策紀錄（2026-11-30，主幹，v3 Django 版）

> v3 只換技術實作，D1～D15、D4 判定表、必測 14 案**內容與 v2 相同**。技術對照見文末「T 系列（技術決策）」。

| # | 決策 | 理由 |
|---|---|---|
| D1 | 第一版範圍：解題（提示/詳解/追問）＋錯題本＋同類題檢核＋保存為核心 | 使用者確認以解題與錯題系統為主 |
| D2 | 歷史查詢與保存由**應用後端**執行，不由 MaiAgent 工具呼叫 | 避開「工具如何取得可信身分」的阻塞；工具直連列為未來版本 |
| D3 | 同類題由後端以「隱藏呼叫」請 AI 出題，回傳固定 JSON；答案只存後端，前端只顯示題目 | 防止提前公布答案；判定不依賴 AI 自然語言 |
| D4 | **檢核規則（v1）**：一次一題；學生必須填「答案」＋「一句話說明想法」。見下表 | 使用者決定：單題通過＋AI 通過即給過，有問題寫待覆核 |
| D5 | 作答框格式限制：整數、負數、分數（如 `-3`、`5/2`、`-7/4`），格式錯誤前端與後端都拒收 | 確保程式比對可靠 |
| D6 | 協助程度由按鈕事件記錄：獨立完成／提示後／看詳解後 | 不由 AI 推測 |
| D7 | 錯誤答案對應錯因：AI 出題時同時提供常見錯誤答案與對應標籤；學生答錯時用程式比對，命中則顯示可能錯因 | 讓答錯的學生知道錯在哪 |
| D8 | 錯誤標籤 v0.1（展示草案），見 `core/tags.py`；AI 只能從清單選，否則記「錯因待判定」 | 不冒充正式教材分類 |
| D9 | 單元影片推薦：單元↔YouTube 對照表；同單元錯題 ≥2 或檢核未通過時推薦；手機顯示按鈕、電腦顯示 QR Code；示範連結需標示 | 連動補習班講義 QR |
| D10 | 家長：第一版由教師匯出摘要 PDF；資料庫預留 `Notification` 表；LINE 重點摘要列入第三版 | 尚未申辦官方帳號 |
| D11 | 第一版加值功能：「卡在第幾步」選擇器、本週前三大錯誤觀念、用量儀表板 | 使用者確認 |
| D12 | 介面深色／淺色切換，預設深色 | 使用者確認 |
| D14 | 學生可對錯題按「我已理解這個觀念」。按下後**不消失**：卡片改灰階並標示「已理解・曾錯過」，可取消。這是學生自評，不等於檢核通過；教師端另列「自評已理解但未通過檢核」清單 | 使用者決定：重點是確認學生是否真的理解，同時保留曾錯過的痕跡 |
| D15 | 檢核規則 D4 經使用者確認（2026-11-30 18:11） | — |
| D13 | 第二版：理由選擇題、三段式提示、教師核定題庫 | 延後 |

## D4 檢核判定表

| 程式比對答案 | AI 評估說明（verdict） | 最終結果 `result` | 是否需覆核 |
|---|---|---|---|
| 正確 | `SOUND`（理由合理） | `PASSED` 通過 | 否 |
| 正確 | `FLAWED`（理由有誤） | `PENDING_REVIEW` 待覆核 | 是 |
| 正確 | `UNCLEAR`（看不出來） | `PENDING_REVIEW` 待覆核 | 是 |
| 正確 | AI 呼叫失敗／輸出格式不合 | `PENDING_REVIEW` 待覆核 | 是（記錄失敗原因） |
| 錯誤 | 任何 | `FAILED` 未通過 | 否（AI 評估僅作錯因建議） |
| 無法解析（理論上被格式擋下） | — | `UNDETERMINED` 無法判定 | 否 |

- 教師覆核 `PENDING_REVIEW` 後改為 `PASSED` 或 `FAILED`，保留修改紀錄（`ReviewLog`）。
- AI 的 verdict 永遠不能單獨讓結果變成 `PASSED`；程式比對正確是必要條件。
- 「說明想法」最少 4 個字、最多 200 字。

## 必測 14 案（照抄規劃草案 §13，編號供各任務引用）
1. −3＋5＝−8：先提示，不直接公布答案。
2. 要求數線詳解：正確得到 2。
3. 要求同類新題：不提前公布答案。
4. 檢核答對、答錯、無法判定：狀態均正確。
5. 沒有作答過程：錯因待判定。
6. 模糊照片：請求確認，不亂猜。
7. 沒有保存能力：明確說尚未保存。
8. 重送同筆提交：只保存一筆。
9. 保存逾時：查詢狀態，不盲目重送。
10. 學生 A 嘗試讀取學生 B：後端拒絕。
11. 教師讀取未授權班級：後端拒絕。
12. AI 服務失敗：顯示錯誤，可重試且不假裝成功。
13. 重新整理頁面：已保存紀錄仍存在。
14. QR Code：可開啟示範頁，沒有真實影片假象。

## MaiAgent 介接（2026-11-30 已確認 / 待實測）
**已確認（主幹提供）**
- `POST https://api.maiagent.ai/api/v1/chatbots/{chatbot_id}/completions/`
- 標頭 `Authorization: Api-Key <key>`
- 主體：`message.content`（必填）、`conversation`（續接用；空＝新對話）、`message.attachments`、`message.metadata.timezone`、`message.queryMetadata`、`isStreaming`
- 回應含 `conversationId`

**待實測**
- 回應中「回覆文字」的確切欄位名稱
- 是否含引用來源、欄位格式
- 用量欄位（tokens／點數）是否存在
- 附件格式（圖片如何上傳、`attachments` 內容）
- 呼叫頻率限制、金鑰權限範圍

## T 系列：技術決策（v3 新增，只影響實作，不影響業務規則）
| # | 決策 | 理由 |
|---|---|---|
| T1 | Python 3.12 + Django 5 + Django REST framework；PostgreSQL 16（Docker） | 對應應徵職缺技術棧 |
| T2 | 資料結構集中在 `core/models.py`，migrations 只由主幹產生 | 平行開發時避免 migration 衝突 |
| T3 | 資料格式用 pydantic v2（`core/schemas/`），DRF 只負責路由、權限與回應；不另寫 DRF serializer | 一份格式同時驗 API 輸入與 AI JSON 輸出，與 v2 zod 角色相同 |
| T4 | 自建 `AuthSession` 表（只存權杖 SHA-256 雜湊）＋中介層，而非 Django 內建 session | Django 內建 session 表存原始 session key，不符 v2「資料庫只存雜湊」規則 |
| T5 | 前端：Django templates + HTMX（CDN）＋少量原生 JS；KaTeX 用 CDN | 不需另建前端專案與打包工具；非工程背景也較好維護。保存狀態／重試流程（需 localStorage）用原生 JS |
| T6 | HTML 清理用 `nh3`；QR Code 用 `qrcode`（伺服端產 SVG）；PDF 用 `reportlab` 內建繁中字型 `MSung-Light` | Windows 上免裝 GTK（WeasyPrint 需要），免附字型檔 |
| T7 | 不用 Celery。AI 重試在請求內同步做 1 次；Celery 列第二版（批次通知、LINE 推播時再加） | 目前沒有背景工作需求 |
| T8 | 套件管理 uv（`pyproject.toml`＋`uv.lock`）；新增套件只能由主幹改 | 平行分支各自加套件會讓 lock 檔衝突 |
| T9 | 測試 pytest + pytest-django，連 Docker 內 PostgreSQL；端對端用 Playwright for Python（僅整合階段） | 並發、交易測試必須用真 PostgreSQL |
| T10 | （2026-11-30，B0）本機開發預設 **SQLite**；設定 `DATABASE_URL` 時改用 PostgreSQL（部署一律 PostgreSQL）。`Problem.tag_ids` 由 `ArrayField` 改為 `JSONField(default=list)`（內容仍是字串清單，API 不變）。依賴 PostgreSQL 的事項：①`select_for_update` 在 SQLite 是整個資料庫鎖、並發／交易測試（必測案中的重複提交競態）要在 PostgreSQL 驗證；②依標籤篩選（`tag_ids__contains`）SQLite 不支援，篩選請在 Python 端做或於整合時以 PostgreSQL 驗證；③T9 的「真 PostgreSQL 測試」延到整合階段。 | 開發機沒有 Docker；ArrayField 在 SQLite 無法建表。資料表欄位與意義不變 |

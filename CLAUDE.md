# 專案共同規則（所有分支必讀）

本專案：國中數學錯題複習展示系統（Django 版）。規格來源依序為：
1. `docs/decisions.md`（決策紀錄，最優先）
2. `core/schemas/`（資料格式檢查表，pydantic）
3. `core/models.py`（資料庫結構，Django ORM）
4. 你的分支任務說明 `tasks/Bx_*.md`

## 使用者背景
專案負責人不是工程師。回報時用清楚、具體的語言說明「改了什麼、為什麼、影響什麼」。
工程名詞第一次出現時用一句話解釋。

## 鐵則
- **不得修改**（只有主幹能改）：`core/`（models、schemas、enums、tags、auth_api、api_error、auth_stub、templates/base）、`core/migrations/`、`config/`（settings、urls）、`pyproject.toml`、`uv.lock`、`docker-compose.yml`、`docs/decisions.md`、`CLAUDE.md`。
  需要改時停止，在回報中寫「需要主幹變更規格」並附理由與建議內容（含要加的套件）。
- 只能修改任務說明中「可修改檔案」列出的路徑。
- 不要執行 `makemigrations`。若發現需要新欄位 → 回報主幹。
- 不要順便重構、重新命名或修改與任務無關的程式。發現問題可以提出，但不要擅自修改。
- 不得編造 MaiAgent 平台能力。介接不確定時標示「待確認」並列出需驗證事項。
- 真實 AI 與模擬模式必須明確區分；模擬回覆不得假裝是真實串接。
- 不得假裝保存成功：只有資料庫交易成功才能回 `SAVED`／顯示「已保存」。
- 不得聲稱未執行的測試已通過。無法驗證的事寫「尚未驗證」。
- MaiAgent 金鑰與 chatbot_id 只放 `.env`，只在後端使用，不得出現在模板、瀏覽器 JS 或日誌中。
- 所有資料讀寫都必須在後端檢查角色與資料歸屬（透過 `core.auth`）。
- 所有虛構資料顯示「展示資料」。

## 重大修改前先停下來確認
以下情況先提出簡短計畫，等確認再做：
改資料結構或輸出格式、刪除或大量重構功能、修改多個核心檔案、需求有多種合理解讀且結果不同。

## 完成後回報格式
1. 修改了什麼、為什麼
2. 修改了哪些檔案
3. 哪些既有行為保持不變
4. 執行了哪些測試、實際結果（貼出指令與輸出摘要）
5. 尚未驗證的事項、假設與風險
6. 需要主幹處理的事項（規格變更、跨分支依賴、新套件）

## 技術約定
- Python 3.12、Django 5、Django REST framework（API）
- PostgreSQL 16（`docker compose up -d db`）＋ Django ORM
- pydantic v2 驗證所有 API 輸入與 AI 結構化輸出（`core/schemas/`）
- 測試：pytest + pytest-django（每個分支寫在自己的 `tests/bX/`）；Playwright for Python 僅整合階段
- 頁面：Django templates + HTMX（CDN）；公式 KaTeX（CDN，auto-render）
- 主題：深色／淺色可切換，預設深色，用 localStorage 記住選擇（B0 的 `core/static/core/theme.js`）
- 時間一律由後端產生（`USE_TZ=True`，UTC 存放，`TIME_ZONE="Asia/Taipei"` 顯示）
- 套件管理：uv（`uv sync`、`uv run pytest`）
- API 路徑沿用 v2（`/api/...`），JSON 欄位維持 camelCase
- 錯誤一律 `raise ApiException("FORBIDDEN", "...")`，由 `core.api_error` 轉成統一格式

## 程式目錄（誰負責什麼）
| 路徑 | 負責 |
|---|---|
| `config/`、`core/`、`pyproject.toml`、`docker-compose.yml` | 主幹（B0 建立） |
| `accounts/` | B1 身分 |
| `student/` | B2 學生端頁面 |
| `teacher/` | B3 教師端 |
| `aiclient/` | B4 AI 串接 |
| `checks/` | B5 檢核、保存、歷史 |
| `videos/`、`README.md`、`Dockerfile` | B6 |

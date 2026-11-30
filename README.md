# 國中數學錯題複習展示系統

學生整理錯題 → AI 助理引導思考 → 同類題檢核確認是否真的理解 → 教師看全班常見錯誤。
**所有帳號與資料都是虛構的「展示資料」。**

## 一、需要先安裝的軟體
| 軟體 | 用途 | 確認指令（PowerShell） |
|---|---|---|
| Python 3.12 | 執行程式 | `python --version` |
| uv | 安裝套件的工具 | `uv --version` |
| git | 版本管理 | `git --version` |
| Docker Desktop | 選用：跑 PostgreSQL 資料庫、或把整個網站包成容器 | `docker --version` |

> 只想在自己電腦看看：不需要 Docker，預設使用 SQLite（一個檔案的資料庫）。

## 二、第一次啟動（不用 Docker）
```powershell
uv sync
copy .env.example .env
uv run python manage.py migrate
uv run python manage.py seed_demo
uv run python manage.py runserver
```
1. `uv sync`：安裝所有套件。
2. `copy .env.example .env`：建立設定檔（`.env` 不會被上傳，金鑰只放這裡）。
3. `migrate`：建立資料表。
4. `seed_demo`：放入虛構的展示資料與測試帳號。
5. `runserver`：啟動網站，瀏覽器開 <http://127.0.0.1:8000>。

## 三、改用 PostgreSQL（選用）
```powershell
docker compose up -d db
```
並在 `.env` 設定 `DATABASE_URL=postgres://postgres:postgres@localhost:5432/mathdemo`，再重跑 `migrate` 與 `seed_demo`。

## 四、執行測試
```powershell
uv run pytest
```

## 五、測試帳號（展示資料）
| 角色 | 帳號 | 密碼 |
|---|---|---|
| 學生 王小明（展示） | student-a | demo-a-2026 |
| 學生 陳小華（展示） | student-b | demo-b-2026 |
| 學生 林小芳（展示・他班） | student-c | demo-c-2026 |
| 教師 李老師（展示） | teacher-1 | demo-t-2026 |
| 管理者（展示） | admin-1 | demo-admin-2026 |

## 六、模擬模式／真實模式
`.env` 的 `AI_MODE`：
- `mock`（預設）：使用內建的模擬回覆，畫面會標示「模擬模式」，**不是**真的 AI。
- `real`：串接 MaiAgent，需要在 `.env` 填 `MAIAGENT_API_KEY` 與 `MAIAGENT_CHATBOT_ID`。這兩個值只在後端使用，不要貼進聊天、網頁或 git。

## 七、MaiAgent WebChat（展示入口頁）
`.env` 的 `WEBCHAT_EMBED_URL` 填 WebChat 網址，入口頁會嵌入該視窗；留空則顯示「WebChat 尚未開放」。
目前公開網址範例：`https://chat.maiagent.ai/web-chats/cea172d3-1b70-4f2b-8b4b-6d643e229a98`

## 八、單元影片與 QR Code
- 學生同單元錯題 ≥ 2 題（已標「已理解」的不算），或該單元最近一次檢核未通過，就會推薦該單元影片。
- 手機顯示「觀看複習影片」按鈕；電腦顯示 QR Code（內容只有影片網址）。
- 影片網址只接受 youtube.com / youtu.be。展示用影片標示「示範連結」。
- 管理者可在 `/admin/videos` 新增、修改，或用 CSV（欄位 `unitId,title,url`）匯入。

## 九、用 Docker 啟動整個網站（選用）
```powershell
docker compose -f docker-compose.yml -f docker-compose.app.yml up --build
docker compose -f docker-compose.yml -f docker-compose.app.yml exec web python manage.py seed_demo
```
網站在 <http://localhost:8000>。**此流程在本機尚未驗證**（見交付回報）。

## 十、部署（部署時再確認）
建議：Render 或 Railway 跑 Django（使用本專案 `Dockerfile`），搭配 Neon 的 PostgreSQL。
- 設定環境變數：`DATABASE_URL`、`DJANGO_SECRET_KEY`、`DJANGO_DEBUG=false`、`DJANGO_ALLOWED_HOSTS`（填網站網域）、`AI_MODE`、`WEBCHAT_EMBED_URL`。
- 首次上線後在服務的 Shell 執行一次 `python manage.py seed_demo`。
- 待確認：靜態檔（CSS/JS）在正式環境由誰提供（可能需要加 WhiteNoise 套件，需主幹決定）、各平台免費方案限制。

## 後續版本
見 `docs/roadmap.md`。

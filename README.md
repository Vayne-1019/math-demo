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
- `claude`：串接 Claude API（Anthropic 官方 SDK）。需要在 `.env` 填 `ANTHROPIC_API_KEY`。
  - `CLAUDE_MODEL`：預設 `claude-sonnet-5-5`；要更強可改 `claude-opus-5-5`，要更省可改 `claude-haiku-5-5`。
  - `CLAUDE_EFFORT`：聊天的思考深度，`low`（預設，最省）／`medium`／`high`。
  - `CLAUDE_EFFORT_CHECK`：出同類題、評估學生說明，預設 `medium`（題目答案要算對）。
  - 教學規則在 `aiclient/system_prompt.md`，改這個檔就能調整 AI 的說話方式。
  - 學生上傳的照片／PDF 會在該題第一次問 AI 時一起送給 Claude。
  - **重點卡**：學生按「幫我整理重點卡」，Claude 依他的錯題、卡住的地方和問過的問題挑一個單元整理。
    模型用 `CARD_MODEL`（預設 `claude-opus-5-5`）、`CARD_EFFORT`（預設 `medium`），計入每日 AI 上限。
    AI 只輸出受限的 JSON，版面、圖形都由網站自己畫，卡片固定寬 720px，可下載成圖片或列印。
- `maiagent`（面試展示用）：學生對話（提示、完整解法、追問）改由 MaiAgent 平台上調好的 AI 助理回答，
  需要填 `MAIAGENT_API_KEY` 與 `MAIAGENT_CHATBOT_ID`（只放 `.env`／Render 後台）。程式在 `aiclient/maiagent.py`。
  - 角色與教學規則設定在 MaiAgent 平台上，網站只送「本題題目＋學生卡在哪＋學生的問題」。
  - 平台回傳的 `conversationId` 存在該題的對話紀錄，追問時帶回去，平台就記得前文。
  - **出同類題、評估學生說明仍用 Claude**：這一步需要固定格式的 JSON（含不給學生看的正確答案），
    MaiAgent 助理是對話用、回覆受平台角色設定影響，尚未驗證能穩定只輸出合格 JSON；答案錯了會誤判學生。
    所以有 `ANTHROPIC_API_KEY` 時這一步交給 Claude；沒有才改用 MaiAgent，且輸出一定先驗證，不合格就報錯。
  - **重點卡**由 `CARD_MODE` 決定（和 `AI_MODE` 分開）：
    - `CARD_MODE=maiagent`：送到 MaiAgent 上的第二個助理「重點卡助理」（`MAIAGENT_CARD_CHATBOT_ID`，共用同一把金鑰）。
      平台設定與要貼的角色指令見 [docs/maiagent_card_agent_prompt.md](docs/maiagent_card_agent_prompt.md)。
      回覆會先去掉 ``` 包裝、檢查結構，不合格重試 1 次，仍失敗顯示 `BAD_OUTPUT`；長度、格數、圖形參數照舊由網站把關。
      失敗時預設**不**改用 Claude；要改用就設 `CARD_FALLBACK_CLAUDE=true`。
    - `CARD_MODE=claude`（預設）：照舊用 Claude（`CARD_MODEL`）。
  - 回覆文字取 `content` 欄位；題目照片／PDF 在第一次提問時先上傳到 MaiAgent（`/attachments-upload/`），
    再把平台回傳的附件物件放進訊息。上傳失敗會顯示錯誤代碼 `ATTACHMENT_UPLOAD_FAILED`，不會假裝成功。
    格式依 MaiAgent 後台 API 文件，**尚未用真實金鑰實際呼叫過**。
  - 展示結束後把 `AI_MODE` 改回 `claude` 即可，Claude 的程式沒有動。
- `real`：舊的 MaiAgent 介接（全部功能都送 MaiAgent），保留相容。
- 金鑰只在後端使用，不要貼進聊天、網頁或 git。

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

## 十、部署到網路上（Render ＋ Neon，免費）
網站放在 **Render**（跑 Django），資料庫放在 **Neon**（免費 PostgreSQL）。設定都寫在 `render.yaml`。

### 步驟 1：在 Neon 建資料庫
1. 到 <https://neon.tech> 註冊並登入，按 **Create project**，區域選 **Singapore**（離台灣近）。
2. 建好後在 **Connection string** 複製連線字串，長得像：
   `postgresql://帳號:密碼@ep-xxxx.ap-southeast-1.aws.neon.tech/neondb?sslmode=require`
3. 確認最後有 `?sslmode=require`（加密連線，沒有的話自己補上）。這串**等同資料庫密碼，不要貼到任何公開的地方**。

### 步驟 2：把程式放上 GitHub
在 GitHub 建一個 **private** repo，把本專案 push 上去。`.env`、`db.sqlite3`、`uploads/` 已在 `.gitignore`，不會被傳上去。

### 步驟 3：在 Render 建網站
1. 到 <https://render.com> 用 GitHub 帳號登入。
2. 按 **New → Blueprint**，選剛才的 repo。Render 會讀 `render.yaml`，自動建立一個免費、位於新加坡的網站。
3. 它會要你填兩個值（其他都已預設好）：

| 名稱 | 填什麼 |
|---|---|
| `DATABASE_URL` | 步驟 1 複製的 Neon 連線字串 |
| `ANTHROPIC_API_KEY` | 到 <https://console.anthropic.com> → API Keys 建立的金鑰 |

4. 按 **Apply**。第一次建置約 3～5 分鐘，會自動：安裝套件 → 整理 CSS/JS → 建資料表 → 載入單元目錄。
5. 完成後網址會是 `https://math-demo-xxxx.onrender.com`。

其他可調整的設定（Render 後台 → 你的服務 → Environment）：
- `CLAUDE_MODEL`、`CLAUDE_EFFORT`、`CLAUDE_EFFORT_CHECK`：見「六、模擬模式／真實模式」。
- `AI_DAILY_CALL_LIMIT`：每個人每天最多問 AI 幾次（預設 60），避免費用失控。
- 想先不花錢測試：把 `AI_MODE` 改成 `mock`。
- **正式站**（`render.yaml` 目前的設定）：`SEED_DEMO=false`、`SHOW_DEMO_ACCOUNTS=false`。展示帳號就算還在資料庫裡，也一律不能登入。
- **展示站**（要給人試用時，請另外開一個站、另一個資料庫）：測試帳號的密碼是公開的，管理者看得到全部學生，所以**不要和真實學生放在同一個站**。
  - `SEED_DEMO=true`：每次部署自動建立展示帳號（student-a、teacher-1 等；已存在就略過，不會改掉密碼）。
  - `SHOW_DEMO_ACCOUNTS=true`：首頁公開測試帳號表，並允許展示帳號登入。
  - `AI_USER_DAILY_LIMIT=10`：每個帳號每天（台北時間）最多 10 則 AI 回覆（提示、聊天、出題、評估都算）；`0` 或刪掉＝不限制。
  - 要開給真的學生前：把前兩個改回 `false`，AI 上限改成你要的數字，並用 `create_account` 建正式帳號。

### 步驟 4：建立第一個老師與學生帳號
Render 免費版沒有遠端命令列，所以**從你自己的電腦**連到 Neon 建帳號：
1. 在本機 `.env` 暫時加上一行 `DATABASE_URL=（Neon 連線字串）`。
2. 執行（每個帳號一行，會要你輸入兩次密碼，至少 8 碼）：
```powershell
uv run python manage.py create_account teacher-wang --name "王老師" --role TEACHER --class "七年三班"
```
```powershell
uv run python manage.py create_account s001 --name "小明" --role STUDENT --class "七年三班"
```
   同一個 `--class` 名稱的老師和學生會自動在同一班；老師只看得到自己班的學生。
3. 建完後**把 `.env` 的 `DATABASE_URL` 刪掉或註解**，免得本機開發時改到正式資料。
4. 正式網站不要執行 `seed_demo`：展示帳號的密碼是公開的。

### 免費方案要知道的事
- Render 免費網站 15 分鐘沒人用會休眠，下一次打開要等約 30～60 秒。
- Render 免費版的磁碟每次重啟都會清空，所以學生上傳的照片／PDF 存在資料庫裡（照片會先縮到長邊 1600 像素）。
- Neon 免費版有容量上限（約 0.5 GB），照片很多時要留意。
- Claude API 依用量計費，與 Render／Neon 無關；可在 Anthropic Console 設每月花費上限。

## 後續版本
見 `docs/roadmap.md`。

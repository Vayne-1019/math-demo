# 專案狀態（2026-11-30，整合驗收後）

AI 目前為**模擬模式**（`AI_MODE=mock`），回覆前綴「【模擬回覆】」，頁面顯示「模擬模式」標籤。真實 MaiAgent 只留接口，未填金鑰、未連線。
本機資料庫為 SQLite（無 Docker），PostgreSQL 相關項目見「待完成」。

## 已完成
- B1～B6 已合併到 main；`core/auth.py` 改指向 B1 真實登入（cookie 權杖），`core/auth_stub.py` 已刪除，測試改用真實登入權杖。
- B2 假 API（`student/fake_api.py`）已刪除，學生端全部呼叫真實 `/api/...`。
- 首頁 `/` 改為 B6 展示入口頁（測試帳號、進入學生端／教師端、WebChat 佔位）。
- 登入導向修正：學生 → `/student/problems`、教師 → `/teacher`、管理者 → `/admin/usage`；`/student/`、`/teacher/` 也會轉址。
- 學生頁面在後端檢查角色（未登入或非學生導回 `/login`）。
- 修正 B2 錯題詳情頁沒把題目 id 交給瀏覽器程式（原本所有按鈕都打到 `/api/problems/undefined/...`）。
- 學生端影片推薦改用 B6 的卡片元件（手機顯示按鈕、桌機顯示 QR Code，標示「示範連結」）。
- 頁首新增「登入者名稱＋登出」按鈕（`POST /logout`）。

- 錯題本加「年級（一上～三下）＋單元」篩選，單元 60 個取自翰林題庫章節目錄（只取名稱），選項後顯示錯題數。
- 「新增錯題」改名「我有問題」：可拖曳／多選上傳照片與 PDF（每檔 20 MB 上限）、填「我卡在哪裡」（問題闡述）。
  資料庫新增 `Problem.description`、`Attachment.problem`、`Attachment.original_name`（migration 0002）。
  檔案存在不公開的 `uploads/`，只能經 `/api/attachments/<id>` 讀取：本人、同班老師、管理者。
- 介面套用方案 B「夜讀」。

- AI 新增 `AI_MODE=claude`（Claude API，預設 claude-sonnet-5-5；聊天 effort low、出題評分 medium），系統提示在 `aiclient/system_prompt.md`；測試全部用假 SDK，**尚未用真金鑰實測**。
- 部署：`render.yaml`（Render 免費、新加坡）＋ Neon；附件改存資料庫；`load_catalog`、`create_account` 指令。**尚未實際部署驗證**。

## 瀏覽器實走（2026-11-30，本機 runserver，模擬模式）
student-a 登入 → 導到錯題本 → 開「計算 −3 ＋ 5」→ 給我提示（【模擬回覆】只提示符號規則，未給答案）→ 出一題同類題（−4 ＋ 7，未顯示答案）→ 作答 3＋一句說明 → 顯示「已保存／通過／協助程度：提示後」→ 重新整理仍顯示「已通過一次」與最近結果 → 按「我已理解這個觀念」→ 重新整理仍為「已理解・曾錯過」→ 登出（再開學生頁會被導回登入）→ teacher-1 登入 → 國一 A 班摘要（錯題數、前三大錯誤觀念、依協助程度的結果表含剛才那筆）→ 待覆核 1 筆（陳小華「比較 |−5| 與 |3|」錯因待判定）→ 指定單元後送出 → 待覆核清單變為「沒有待覆核項目」。

## 必測 14 案
| # | 案例 | 結果 | 依據 |
|---|---|---|---|
| 1 | −3＋5 先提示不給答案 | ✅（模擬） | 瀏覽器實走；`test_hint_has_no_final_answer` |
| 2 | 數線詳解得 2 | ✅（模擬，僅自動測試） | `test_solution_records_event`；瀏覽器未按「看詳解」 |
| 3 | 同類新題不提前公布答案 | ✅（模擬） | 瀏覽器實走；`test_check_question_no_answer_leak`、`test_real_api_flow_student_a` |
| 4 | 答對／答錯／無法判定狀態正確 | ✅ | `test_d4_table[*]`、`test_pass_fail_pending`；瀏覽器實走「通過」 |
| 5 | 無作答過程 → 錯因待判定 | ✅ | `test_problem_list_only_own_and_undetermined`；教師端畫面顯示「錯因待判定」 |
| 6 | 模糊照片請求確認 | ⬜ 尚未驗證 | 網站沒有照片上傳；屬 MaiAgent 助理端行為，需在 MaiAgent 平台測 |
| 7 | 沒有保存能力 → 明說尚未保存 | ✅（網站端） | `test_save_failure_returns_500`（失敗不回 SAVED）；MaiAgent 助理端說法尚未驗證 |
| 8 | 重送同筆只存一筆 | ✅（SQLite） | `test_duplicate_and_conflict`、`test_concurrent_same_submission`、`test_real_api_flow_student_a`；PostgreSQL 並發尚未驗證 |
| 9 | 保存逾時查狀態不盲目重送 | ✅（後端） | `test_lost_response_then_by_submission`；瀏覽器端逾時重試流程未實際模擬 |
| 10 | 學生 A 讀學生 B 被拒 | ✅ | `test_must_3_10_*`、`test_other_student_forbidden`、`test_other_student_cannot_touch_problem` |
| 11 | 教師讀未授權班級被拒 | ✅ | `test_must_11_*`、`test_must11_forbidden_other_class` |
| 12 | AI 失敗顯示錯誤可重試 | ✅（自動測試） | `test_ai_failure_returns_unavailable`、`test_check_question_ai_fail`；瀏覽器未模擬 AI 故障 |
| 13 | 重新整理後已保存紀錄仍在 | ✅ | 瀏覽器實走；`test_persist_after_reload` |
| 14 | QR Code 開示範頁、無真實影片假象 | ✅ | `test_qr_contains_only_url_and_demo_label`；瀏覽器看到「示範連結，非正式教材」 |

real 模式的 #1、#2、#3、#6（回覆時間、用量）：**未取得**（使用者決定先不接真實 MaiAgent）。

## 待完成
- 真實 MaiAgent 串接（填 `.env` 金鑰與 chatbot_id 後跑 real 模式 #1、#2、#3、#6）。
- PostgreSQL 驗證（並發重複提交、標籤篩選）——需要 Docker 或雲端資料庫。
- 部署測試網址；WebChat 公開入口驗收通過後再開。
- Playwright 自動化整條流程（本次以瀏覽器手動實走代替）。
- ruff 尚有 7 個既有警告（未使用變數、型別參數寫法），不影響執行，未修改。

## 觀察到但未修改
- 教師端「待覆核數」顯示 0，但「待覆核」清單有 1 筆「錯因待判定」的錯題：數字只算檢核作答、清單也含錯題本身，兩者口徑不同，建議 B3 統一。
- 學生詳情頁「歷次檢核」只顯示最近一次結果（需要後端詳情 API，B2 標示待確認）。

## 阻塞
- 無（真實 AI 與部署是使用者決定暫緩，不是技術阻塞）。

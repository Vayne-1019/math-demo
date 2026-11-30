# B4｜MaiAgent AI 串接（真實＋模擬）

> 先讀 `CLAUDE.md` 與 `docs/decisions.md` 的「MaiAgent 介接」段。依賴：B0。**不得編造 MaiAgent API 格式**；「待實測」的部分寫成可替換的設定並列入筆記。

## 目標
實作 `core/schemas/ai.py` 的 `AiClient` 兩個版本，並提供聊天 API。

## 已確認的 MaiAgent API（照這個寫）
```
POST {MAIAGENT_BASE_URL}/chatbots/{MAIAGENT_CHATBOT_ID}/completions/
     （預設 BASE_URL = https://api.maiagent.ai/api/v1）
Authorization: Api-Key {MAIAGENT_API_KEY}
Content-Type: application/json

{
  "conversation": "<上次回應的 conversationId；新對話時省略或 null>",
  "message": {
    "content": "<必填：要送的文字>",
    "attachments": [],                         // 第一版不送圖片（格式待實測）
    "metadata": { "timezone": "Asia/Taipei" },
    "queryMetadata": {}                        // 第一版不用
  },
  "isStreaming": false                         // 第一版一律不串流
}
回應：含 "conversationId"（存到 AiConversation.maiagent_conversation_id）
```
**待實測（寫進 `docs/maiagent-integration-notes.md`，附實測日期與結果）**：回覆文字欄位名稱、引用來源、用量欄位、附件格式、頻率限制。
- 回覆文字欄位：在 `aiclient/real.py` 用一個函式 `_extract_text(resp_json)` 集中處理，先嘗試常見欄位，找不到丟 `AiUnavailableError("BAD_RESPONSE")`，**不得回傳空字串假裝成功**。
- 引用來源、用量：取不到就 `citations=[]`、`Usage()` 全為 None，**不得填 0**。
- 實測方法：在 `aiclient/management/commands/maiagent_probe.py` 寫一個手動指令，送一則測試訊息，把回應的**欄位名稱結構**（不含金鑰、不含完整內容）印出，貼進 notes。

## 要做的事
1. `aiclient/mock.py`：讀 `fixtures/mock-ai/*.json`，`mode="mock"`，聊天回覆開頭帶【模擬回覆】。另提供 `FailingMockClient`（測試用，所有方法丟 `AiUnavailableError`）。
2. `aiclient/real.py`：用 `httpx` 同步呼叫上面的 API。
   - 金鑰與 chatbot_id 只從 settings（環境變數）讀；日誌遮蔽 `Authorization` 與金鑰（寫一個 logging filter）。
   - 逾時 30 秒；連線錯誤、逾時、非 2xx → 丟 `AiUnavailableError`（code 例：TIMEOUT、HTTP_429、HTTP_5XX）。
   - 隱藏呼叫（出題、評估）**每次開新對話**（不帶 conversation），不污染學生聊天對話。
3. `aiclient/client.py`：`get_ai_client()` 依 `AI_MODE` 選擇版本。`AI_MODE=real` 但金鑰或 chatbot_id 為空 → `GET /api/health/ai` 回失敗（503 + 原因），**不得退回 mock 假裝成功**。
4. `aiclient/prompts.py` 隱藏呼叫提示詞：
   - generate_check_question：要求只輸出 `GeneratedCheckQuestion` JSON；同單元、同觀念、不同數字；提供 2～3 個常見錯誤答案及標籤（只能用 `core/tags.py` 清單）。
   - evaluate_reasoning：要求只輸出 `ReasoningEvaluation` JSON；feedback 不得包含答案以外的新題答案。
   - 輸出先用 pydantic `model_validate_json` 驗證（可先去掉 ```json 包裝）；不合格重試 1 次，仍失敗丟 `AiUnavailableError("BAD_OUTPUT")`。（同步重試，不用 Celery）
5. 對話對應：每位學生每道錯題一個 `AiConversation`；**不得跨學生共用**（查詢條件一定含 student 與 problem）。只帶入本題與 `checks.history.summary_text(student_id)` 的精簡本人歷史，不帶整段聊天或照片。B5 未完成前該函式回空字串。
6. `POST /api/problems/<id>/chat`（`ChatReq` → `ChatRes`）：
   - 檢查本人權限；記錄 HINT/SOLUTION 為 `AssistEvent`（含 stuck_step）。
   - 回覆轉 html：`markdown` 轉換後用 `nh3.clean` 清理（保留 KaTeX 的 `$...$` 文字），回傳 html。
   - 每次呼叫寫 `UsageLog`（含失敗，`ok=False`、`error_code`）。
   - 每位使用者每日（Asia/Taipei）呼叫上限 `AI_DAILY_CALL_LIMIT`（數 UsageLog），超過回 RATE_LIMITED。
   - AI 失敗 → 回 AI_UNAVAILABLE（503），前端可重試。
7. `GET /api/admin/usage`（ADMIN）：依日期、用途、模式、成功／失敗彙總；None 用量在 `/admin/usage` 頁面顯示「未取得」。

## 可修改檔案
`aiclient/**`（不含 migrations）、`docs/maiagent-integration-notes.md`、`tests/b4/**`

## 驗收（以 mock 模式自動化；real 模式另附手動測試紀錄）
- [ ] 必測 #1：HINT 回覆不含最終答案「2」（mock 驗證流程；real 手動記錄）
- [ ] 必測 #12：模擬 AI 失敗 → 回 AI_UNAVAILABLE，UsageLog 記一筆 ok=False
- [ ] AI 輸出 `<script>` → 回傳 html 中被移除
- [ ] AI 回傳不合格 JSON → 重試一次後丟 BAD_OUTPUT（用假的 httpx transport 測，不打真 API）
- [ ] AI_MODE=real 且無金鑰 → /api/health/ai 回失敗
- [ ] 學生 A 的對話識別不會用於學生 B
- [ ] 送出的請求主體符合上面格式、標頭為 `Api-Key`（用 `httpx.MockTransport` 檢查）
- [ ] 日誌中搜不到金鑰字串

# MaiAgent 介接筆記（B4）

狀態：**尚未用真實金鑰驗證任何一項**（截至 2026-11-30）。程式用 mock／假的 httpx transport 測試。

## 已確認（主幹提供，依此實作）
- `POST {MAIAGENT_BASE_URL}/chatbots/{MAIAGENT_CHATBOT_ID}/completions/`，標頭 `Authorization: Api-Key <key>`
- 主體 `conversation`、`message.content/attachments/metadata.timezone/queryMetadata`、`isStreaming:false`
- 回應含 `conversationId`

## 待實測（實測後填入日期與結果）
| 項目 | 目前程式的做法 | 實測結果 |
|---|---|---|
| 回覆文字欄位名稱 | `real._extract_text` 依序嘗試 content/text/reply/answer/response/output、message(.content)；找不到丟 `BAD_RESPONSE` | 待實測 |
| 引用來源 | 嘗試 citations/sources/references；找不到＝空清單 | 待實測 |
| 用量欄位 | 嘗試 `usage.{input_tokens,output_tokens,credits}`；找不到＝None（不填 0） | 待實測 |
| 附件格式 | 第一版不送圖片，`attachments: []` | 待實測 |
| 頻率限制、金鑰權限 | 應用內另有每日上限 `AI_DAILY_CALL_LIMIT` | 待實測 |
| 隱藏呼叫是否真的只輸出 JSON | 輸出先驗證，不合格重試 1 次後丟 `BAD_OUTPUT` | 待實測 |

## 實測方法
1. `.env` 設 `AI_MODE=real`、`MAIAGENT_API_KEY`、`MAIAGENT_CHATBOT_ID`
2. `uv run python manage.py maiagent_probe`
3. 把印出的欄位結構（不含內容）貼在下方，並調整 `aiclient/real.py` 的 `_extract_*`

### 實測紀錄
（尚無）

## 其他說明
- `GET /api/health/ai`：real 模式只檢查金鑰與 chatbot_id 是否設定，**不會實際連線**，回應含 `verified:false`。
- 必測 #1（HINT 不含答案）的 real 模式需人工記錄：（尚未驗證）
- 隱藏呼叫若第一次輸出不合格會重試一次，此時 UsageLog 只記一筆（該方法層級），實際平台呼叫為兩次。

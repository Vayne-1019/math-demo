# 提交與歷史查詢 API（給 MaiAgent 工具介接參考）

> **第一版由後端執行（D2）**：檢核提交、保存、歷史查詢都由本應用後端完成，不由 MaiAgent 工具呼叫。
> **工具直連需先解決身分傳遞（待確認）**：MaiAgent 工具呼叫時如何帶入「可信的學生身分」尚未驗證；
> 在確認前，不得讓工具自行指定 studentId。下列範例供未來介接與除錯參考。
> 開發環境以標頭 `X-Demo-User` 模擬登入（僅限 pytest 或 mock+DEBUG）。

## 提交檢核答案
`POST /api/check-attempts`
```bash
curl -X POST http://localhost:8000/api/check-attempts \
  -H "X-Demo-User: student-a" -H "Content-Type: application/json" \
  -d '{"submissionId":"3f1c9b0e-7d1a-4c55-9a52-2b1f6f0e1a11","checkQuestionId":"<id>","answer":"3","reasoning":"異號相減再取絕對值大的符號"}'
```
- `submissionId` 由前端產生；重送必須沿用同一個。
- 回應 `saveStatus: "SAVED"` 代表資料庫交易已成功；`duplicated: true` 代表同一提交重送、回傳既有紀錄。
- 同 `submissionId` 但內容不同 → 409 `CONFLICT`。
- 寫入失敗 → 500，不會回 `SAVED`。

## 逾時後查詢提交狀態（不要盲目重送）
`GET /api/check-attempts/by-submission/<submissionId>`
```bash
curl -H "X-Demo-User: student-a" http://localhost:8000/api/check-attempts/by-submission/3f1c9b0e-7d1a-4c55-9a52-2b1f6f0e1a11
```
回 `{"found": true/false, "attempt": {...}}`；只能查本人。

## 本人歷史
`GET /api/me/history?unitId=7A-1-2`
```bash
curl -H "X-Demo-User: student-a" "http://localhost:8000/api/me/history?unitId=7A-1-2"
```
回傳依「單元＋錯因標籤」彙總（次數、最近日期、最近結果、協助程度、最多 5 筆錯題編號）。
後端內部另提供 `checks.history.summary_text(student_id)` 給 AI 對話當背景。

## 其他
- `POST /api/problems/<id>/check-question`：產生同類題，回應不含答案。
- `POST /api/problems/<id>/understood`：`{"understood": true|false}`，學生自評（D14），不影響檢核結果。

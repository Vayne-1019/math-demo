"""MaiAgent 串接（AI_MODE=maiagent）——面試展示用；展示完把 AI_MODE 改回 claude 即可。

分工：
- 學生對話（提示、完整解法、追問）：送到 MaiAgent 平台上調好的 AI 助理。
  角色與教學規則設定在平台上，這裡只送「本題題目＋學生卡在哪＋學生的問題」，不送我們的系統提示。
  平台回傳的 conversationId 存在 AiConversation.maiagent_conversation_id，下一則訊息帶回去接續對話。
- 出同類題、評估學生說明（需要固定格式 JSON，含隱藏答案）、重點卡：改用 Claude。
  原因：MaiAgent 助理是對話用、回覆格式受平台角色設定影響，尚未驗證能穩定只輸出合格 JSON；
  答案比對錯了會直接誤判學生，所以這一步留給 Claude。未設定 ANTHROPIC_API_KEY 時才退回
  MaiAgent 出 JSON（輸出一定先經 pydantic 驗證，不合格重試一次後丟 BAD_OUTPUT，不會假裝成功）。

回應與附件格式依使用者 MaiAgent 後台 API 文件（截圖）：
- 回覆文字在 `content`（REPLY_TEXT_FIELD），`conversationId` 接續對話。
- 附件兩步：POST /attachments-upload/（multipart 欄位 file）→ 回 {id, type, filename, file}，
  把這個物件原樣放進 message.attachments。上傳失敗丟 ATTACHMENT_UPLOAD_FAILED，不假裝成功。
尚未用真實金鑰實際呼叫過。
"""
import logging
from typing import Optional

import httpx

from django.conf import settings

from core.schemas.ai import AiReply, AiUnavailableError

from .real import TIMEOUT_SECONDS, RealAiClient, _extract_text

logger = logging.getLogger("aiclient.real")  # 同一個 logger，已掛金鑰遮蔽過濾器
UPLOAD_MIME = {"image/png": "png", "image/jpeg": "jpg", "image/gif": "gif", "image/webp": "webp",
               "application/pdf": "pdf"}

# 回覆文字所在欄位（依 MaiAgent 文件為 content；若平台改名只改這一行）。
# 這個欄位有文字就用它；沒有才退回容錯取法，都找不到丟 BAD_RESPONSE。
REPLY_TEXT_FIELD = "content"


class MaiAgentAiClient(RealAiClient):
    mode = "real"            # 真實 AI（非模擬）；AiReply.mode 只有 real／mock
    conv_mode = "maiagent"   # AiConversation.mode：和 Claude 的對話分開，避免把 Claude 的對話代號送給 MaiAgent

    def __init__(self, *args, claude=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._claude = claude

    def _claude_client(self):
        if self._claude is None and settings.ANTHROPIC_API_KEY:
            from .claude import ClaudeAiClient

            self._claude = ClaudeAiClient()
        return self._claude

    def _extract_text(self, data: dict) -> str:
        v = data.get(REPLY_TEXT_FIELD) if isinstance(data, dict) else None
        if isinstance(v, str) and v.strip():
            return v
        return _extract_text(data)

    def chat(self, *, student_id: str, conversation_id: Optional[str], message: str,
             context: Optional[str] = None, action: Optional[str] = None,
             attachments: Optional[list] = None) -> AiReply:
        # 題目背景與照片只在新對話第一則帶入；之後靠平台 conversationId 記得上下文。
        content = f"{context}\n\n{message}" if context and not conversation_id else message
        files = self._upload_all(attachments) if attachments and not conversation_id else []
        reply = self._post(content, conversation_id, files)
        if not reply.conversation_id:
            reply.conversation_id = conversation_id
        return reply

    def _upload_all(self, attachments: list) -> list:
        return [self._upload(mime, data, i) for i, (mime, data) in enumerate(attachments)
                if data and mime in UPLOAD_MIME]

    def _upload(self, mime: str, data: bytes, idx: int) -> dict:
        """上傳一個檔案，回傳平台給的附件物件（{id, type, filename, file}），原樣放進 attachments。"""
        url = f"{self.base_url}/attachments-upload/"
        name = f"problem-{idx + 1}.{UPLOAD_MIME[mime]}"
        try:
            with httpx.Client(timeout=TIMEOUT_SECONDS, transport=self._transport) as c:
                r = c.post(url, files={"file": (name, data, mime)},
                           headers={"Authorization": f"Api-Key {self.api_key}"})
        except httpx.HTTPError as e:
            logger.warning("MaiAgent upload error: %s", type(e).__name__)
            raise AiUnavailableError("ATTACHMENT_UPLOAD_FAILED", "題目照片上傳到 AI 服務失敗") from None
        if r.status_code // 100 != 2:
            logger.warning("MaiAgent upload HTTP status %s", r.status_code)
            raise AiUnavailableError("ATTACHMENT_UPLOAD_FAILED", f"題目照片上傳失敗（{r.status_code}）")
        try:
            obj = r.json()
        except ValueError:
            obj = None
        if not isinstance(obj, dict) or not obj.get("id"):
            raise AiUnavailableError("ATTACHMENT_UPLOAD_FAILED", "題目照片上傳後沒有取得附件編號")
        return obj

    def generate_check_question(self, *, student_id: str, problem_text: str, unit_id: Optional[str]):
        c = self._claude_client()
        if c is not None:
            return c.generate_check_question(student_id=student_id, problem_text=problem_text, unit_id=unit_id)
        return super().generate_check_question(student_id=student_id, problem_text=problem_text, unit_id=unit_id)

    def evaluate_reasoning(self, *, student_id: str, question_text: str, student_answer: str, reasoning: str):
        c = self._claude_client()
        if c is not None:
            return c.evaluate_reasoning(student_id=student_id, question_text=question_text,
                                        student_answer=student_answer, reasoning=reasoning)
        return super().evaluate_reasoning(student_id=student_id, question_text=question_text,
                                          student_answer=student_answer, reasoning=reasoning)

    def make_card(self, *, student_id: str, prompt: str):
        c = self._claude_client()
        if c is None:
            raise AiUnavailableError("NO_API_KEY", "重點卡使用 Claude，但未設定 ANTHROPIC_API_KEY")
        return c.make_card(student_id=student_id, prompt=prompt)

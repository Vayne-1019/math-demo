"""MaiAgent 串接（AI_MODE=maiagent）——面試展示用；展示完把 AI_MODE 改回 claude 即可。

分工：
- 學生對話（提示、完整解法、追問）：送到 MaiAgent 平台上調好的 AI 助理。
  角色與教學規則設定在平台上，這裡只送「本題題目＋學生卡在哪＋學生的問題」，不送我們的系統提示。
  平台回傳的 conversationId 存在 AiConversation.maiagent_conversation_id，下一則訊息帶回去接續對話。
- 出同類題、評估學生說明（需要固定格式 JSON，含隱藏答案）、重點卡：改用 Claude。
  原因：MaiAgent 助理是對話用、回覆格式受平台角色設定影響，尚未驗證能穩定只輸出合格 JSON；
  答案比對錯了會直接誤判學生，所以這一步留給 Claude。未設定 ANTHROPIC_API_KEY 時才退回
  MaiAgent 出 JSON（輸出一定先經 pydantic 驗證，不合格重試一次後丟 BAD_OUTPUT，不會假裝成功）。

待確認（尚未用真實金鑰驗證）：
- 回覆文字欄位名稱：沿用 real._extract_text 的容錯取法，找不到丟 BAD_RESPONSE（不回空字串）。
- 附件格式：題目照片／PDF 目前不送給 MaiAgent（attachments: []），只送文字題目。
"""
from typing import Optional

from django.conf import settings

from core.schemas.ai import AiReply, AiUnavailableError

from .real import RealAiClient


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

    def chat(self, *, student_id: str, conversation_id: Optional[str], message: str,
             context: Optional[str] = None, action: Optional[str] = None,
             attachments: Optional[list] = None) -> AiReply:
        # 題目背景只在新對話第一則帶入；之後靠平台 conversationId 記得上下文。附件格式待確認，先不送。
        content = f"{context}\n\n{message}" if context and not conversation_id else message
        reply = self._post(content, conversation_id)
        if not reply.conversation_id:
            reply.conversation_id = conversation_id
        return reply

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

"""Claude API 串接（AI_MODE=claude）。官方 anthropic SDK。

- 金鑰只從環境變數 ANTHROPIC_API_KEY 讀（SDK 預設），不進日誌、模板或瀏覽器。
- 模型：CLAUDE_MODEL（預設 claude-sonnet-5-5；可改 claude-opus-5-5、claude-haiku-5-5）。
- 不送 thinking 參數（Sonnet 5.5 送 {type: "disabled"} 會 400），用 output_config.effort 控制成本：
  聊天用 CLAUDE_EFFORT（預設 low）；出同類題、評估學生說明用 CLAUDE_EFFORT_CHECK（預設 medium，答案要算對）。
- Opus 5.5／Sonnet 5.5 開啟伺服器端 refusal fallback；仍被拒絕（stop_reason == "refusal"）時丟 REFUSAL。
- Claude API 不記上下文：聊天紀錄存 core.AiMessage（學生＋thread_key），每次帶上最近的紀錄。
- 題目照片／PDF 只在一個對話的第一則訊息附上（base64 image／document block）。
"""
import base64
import logging
import time
import uuid
from pathlib import Path
from typing import Optional

import anthropic
from django.conf import settings

from core.schemas.ai import AiReply, AiUnavailableError, GeneratedCheckQuestion, ReasoningEvaluation, Usage

from . import prompts

logger = logging.getLogger("aiclient.claude")

SYSTEM_PROMPT = (Path(__file__).parent / "system_prompt.md").read_text(encoding="utf-8")
JSON_SYSTEM = "你是國中數學老師的後台助手。只輸出題目要求的一個 JSON 物件，不要任何其他文字、不要 Markdown。"
FALLBACK_MODELS = {"claude-opus-5-5", "claude-sonnet-5-5"}  # Haiku 5.5 沒有伺服器端 fallback
HISTORY_LIMIT = 30  # 每次最多帶最近 30 則訊息


class ClaudeAiClient:
    mode = "real"  # 真實 AI（非模擬）；實際模型記在 UsageLog.model

    def __init__(self, client: Optional[anthropic.Anthropic] = None):
        if client is None and not settings.ANTHROPIC_API_KEY:
            raise AiUnavailableError("NO_API_KEY", "未設定 ANTHROPIC_API_KEY")
        self.client = client or anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY, timeout=100.0, max_retries=1)  # 重點卡用 Opus 可能較久；gunicorn timeout 120
        self.model = settings.CLAUDE_MODEL
        self.effort = settings.CLAUDE_EFFORT
        self.effort_check = settings.CLAUDE_EFFORT_CHECK

    # ---------- 底層呼叫 ----------
    def _call(self, system: str, messages: list, max_tokens: int = 8000, effort: Optional[str] = None,
              model: Optional[str] = None, output_format: Optional[dict] = None) -> AiReply:
        model = model or self.model
        output_config = {"effort": effort or self.effort}
        if output_format:  # 受限的結構化 JSON（重點卡用）
            output_config["format"] = output_format
        kwargs = {
            "model": model, "max_tokens": max_tokens, "messages": messages,
            "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            "output_config": output_config,
        }
        t0 = time.monotonic()
        try:
            resp = None
            if model in FALLBACK_MODELS:
                try:
                    resp = self.client.beta.messages.create(
                        betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs)
                except anthropic.BadRequestError as e:
                    if "usage limit" in str(e.message).lower():
                        raise  # 額度用完：換一般呼叫也一樣會失敗，不再多打一次
                    # 帳號未開放 fallback beta 等情況：記錄後改用一般呼叫
                    logger.warning("fallback beta 被拒，改用一般呼叫：%s", str(e.message)[:300])
            if resp is None:
                resp = self.client.messages.create(**kwargs)
        except anthropic.APITimeoutError:
            raise AiUnavailableError("TIMEOUT", "AI 回應逾時") from None
        except anthropic.RateLimitError:
            raise AiUnavailableError("HTTP_429", "AI 使用量暫時太多，請稍後再試") from None
        except anthropic.AuthenticationError:
            raise AiUnavailableError("HTTP_401", "AI 金鑰無效") from None
        except anthropic.APIStatusError as e:
            code = "HTTP_5XX" if e.status_code >= 500 else f"HTTP_{e.status_code}"
            err_type = ((e.body or {}).get("error") or {}).get("type") if isinstance(e.body, dict) else None
            if err_type:  # 例如 HTTP_400_invalid_request_error、HTTP_404_not_found_error，方便在用量頁看出原因
                code = f"{code}_{err_type}"[:50]
            if "usage limit" in str(e.message).lower():  # Anthropic Console 設的花費上限到了
                raise AiUnavailableError("USAGE_LIMIT", "AI 帳號的用量上限已到", detail=str(e.message)[:300]) from None
            logger.warning("Claude API status %s: %s", e.status_code, str(e.message)[:300])
            raise AiUnavailableError(code, f"AI 服務回應錯誤（{e.status_code}）", detail=str(e.message)[:300]) from None
        except anthropic.APIConnectionError:
            raise AiUnavailableError("CONNECTION_ERROR", "無法連線到 AI 服務") from None
        latency = int((time.monotonic() - t0) * 1000)
        if resp.stop_reason == "refusal":
            raise AiUnavailableError("REFUSAL", "AI 無法回答這個請求")
        text = "".join(b.text for b in resp.content if getattr(b, "type", None) == "text").strip()
        if not text:
            raise AiUnavailableError("BAD_RESPONSE", "AI 沒有回覆文字")
        u = resp.usage
        return AiReply(text=text, latency_ms=latency, mode="real",
                       usage=Usage(input_tokens=getattr(u, "input_tokens", None),
                                   output_tokens=getattr(u, "output_tokens", None), model=resp.model))

    # ---------- 對話 ----------
    def chat(self, *, student_id: str, conversation_id: Optional[str], message: str,
             context: Optional[str] = None, action: Optional[str] = None,
             attachments: Optional[list] = None) -> AiReply:
        from core.models import AiMessage

        key = conversation_id or uuid.uuid4().hex
        past = list(AiMessage.objects.filter(student_id=student_id, thread_key=key)
                    .order_by("-created_at")[:HISTORY_LIMIT])[::-1]
        while past and past[0].role != "user":  # API 規定第一則要是 user
            past.pop(0)
        msgs = [{"role": m.role, "content": m.content} for m in past]
        text = f"{context}\n\n{message}" if context and not past else message
        content: list = []
        if not past:
            content.extend(_file_blocks(attachments or []))
        content.append({"type": "text", "text": text})
        msgs.append({"role": "user", "content": content})
        reply = self._call(SYSTEM_PROMPT, msgs)
        AiMessage.objects.create(student_id=student_id, thread_key=key, role="user", content=text)
        AiMessage.objects.create(student_id=student_id, thread_key=key, role="assistant", content=reply.text)
        reply.conversation_id = key
        return reply

    # ---------- 隱藏呼叫（只要 JSON） ----------
    def _json(self, prompt: str) -> AiReply:
        return self._call(JSON_SYSTEM, [{"role": "user", "content": prompt}], max_tokens=4000, effort=self.effort_check)

    def read_problem(self, *, student_id: str, attachments: list, prompt: str):
        """讀題：照片＋讀題指令，只要 JSON（不存進學生的對話紀錄）。"""
        from .reading import parse_read

        content = _file_blocks(attachments or []) + [{"type": "text", "text": prompt}]
        reply = self._call(JSON_SYSTEM, [{"role": "user", "content": content}], max_tokens=12000,
                           effort=self.effort_check)
        return parse_read(reply.text), reply

    def make_card(self, *, student_id: str, prompt: str):
        """重點卡：CARD_MODEL（預設 Opus 5.5）＋ effort medium，輸出受 CARD_SCHEMA 限制的 JSON。"""
        import json

        from student.cards import CARD_SCHEMA, CARD_SYSTEM

        reply = self._call(CARD_SYSTEM, [{"role": "user", "content": prompt}], max_tokens=12000,
                           effort=settings.CARD_EFFORT, model=settings.CARD_MODEL,
                           output_format={"type": "json_schema", "schema": CARD_SCHEMA})
        try:
            data = json.loads(prompts.strip_fence(reply.text))
        except ValueError:
            raise AiUnavailableError("BAD_OUTPUT", "AI 回傳的卡片格式不正確") from None
        return data, reply

    def generate_check_question(self, *, student_id: str, problem_text: str, unit_id: Optional[str]):
        prompt = prompts.generate_check_prompt(problem_text, unit_id)
        return prompts.call_with_retry(GeneratedCheckQuestion, lambda: self._json(prompt))

    def evaluate_reasoning(self, *, student_id: str, question_text: str, student_answer: str, reasoning: str):
        prompt = prompts.evaluate_prompt(question_text, student_answer, reasoning)
        return prompts.call_with_retry(ReasoningEvaluation, lambda: self._json(prompt))


def _file_blocks(attachments: list) -> list:
    """attachments：[(mime_type, bytes)]。照片 → image block，PDF → document block，其他略過。"""
    out = []
    for mime, data in attachments:
        if not data:
            continue
        b64 = base64.standard_b64encode(data).decode("ascii")
        if mime in ("image/jpeg", "image/png", "image/gif", "image/webp"):
            out.append({"type": "image", "source": {"type": "base64", "media_type": mime, "data": b64}})
        elif mime == "application/pdf":
            out.append({"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": b64}})
    return out

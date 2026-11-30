"""MaiAgent 真實串接（同步 httpx）。

狀態：請求格式依主幹提供的已確認規格撰寫；回應欄位（回覆文字、引用、用量）**尚未用真實金鑰驗證**，
見 docs/maiagent-integration-notes.md。金鑰與 chatbot_id 只從 settings 讀，不進日誌。
"""
import logging
import time
from typing import Any, Optional

import httpx
from django.conf import settings

from core.schemas.ai import (
    AiReply,
    AiUnavailableError,
    Citation,
    GeneratedCheckQuestion,
    ReasoningEvaluation,
    Usage,
)

from . import prompts
from .logging_filter import RedactSecretsFilter

logger = logging.getLogger("aiclient.real")
logger.addFilter(RedactSecretsFilter())
logging.getLogger("httpx").addFilter(RedactSecretsFilter())

TIMEOUT_SECONDS = 30

# 待實測：回覆文字欄位名稱。依序嘗試；全找不到就丟 BAD_RESPONSE，不回傳空字串。
_TEXT_KEYS = ("content", "text", "reply", "answer", "response", "output")


def _extract_text(resp: Any) -> str:
    """集中處理回覆文字的取法（待實測確認欄位）。"""
    if isinstance(resp, dict):
        for k in _TEXT_KEYS:
            v = resp.get(k)
            if isinstance(v, str) and v.strip():
                return v
        msg = resp.get("message")
        if isinstance(msg, str) and msg.strip():
            return msg
        if isinstance(msg, dict):
            for k in _TEXT_KEYS:
                v = msg.get(k)
                if isinstance(v, str) and v.strip():
                    return v
    raise AiUnavailableError("BAD_RESPONSE", "無法從 MaiAgent 回應找到回覆文字")


def _extract_citations(resp: dict) -> list[Citation]:
    """待實測：欄位名稱與格式未知；取不到就空清單。"""
    for k in ("citations", "sources", "references"):
        v = resp.get(k)
        if isinstance(v, list):
            out = []
            for it in v:
                if isinstance(it, dict):
                    title = it.get("title") or it.get("name") or it.get("filename")
                    if title:
                        ref = it.get("url") or it.get("id")
                        out.append(Citation(title=str(title), ref=str(ref) if ref else None))
            return out
    return []


def _extract_usage(resp: dict) -> Usage:
    """待實測：取不到一律 None，不填 0。"""
    u = resp.get("usage")
    if not isinstance(u, dict):
        return Usage()

    def pick(*keys):
        for k in keys:
            if isinstance(u.get(k), (int, float)) and not isinstance(u.get(k), bool):
                return u[k]
        return None

    in_t = pick("input_tokens", "prompt_tokens", "inputTokens")
    out_t = pick("output_tokens", "completion_tokens", "outputTokens")
    cred = pick("credits", "credit")
    model = u.get("model") if isinstance(u.get("model"), str) else None
    return Usage(input_tokens=int(in_t) if in_t is not None else None,
                 output_tokens=int(out_t) if out_t is not None else None,
                 credits=float(cred) if cred is not None else None, model=model)


class RealAiClient:
    mode = "real"

    def __init__(self, api_key: Optional[str] = None, chatbot_id: Optional[str] = None,
                 base_url: Optional[str] = None, transport: Optional[httpx.BaseTransport] = None):
        self.api_key = api_key if api_key is not None else settings.MAIAGENT_API_KEY
        self.chatbot_id = chatbot_id if chatbot_id is not None else settings.MAIAGENT_CHATBOT_ID
        self.base_url = (base_url or settings.MAIAGENT_BASE_URL).rstrip("/")
        self._transport = transport
        if not self.api_key or not self.chatbot_id:
            raise AiUnavailableError("NO_API_KEY", "未設定 MAIAGENT_API_KEY 或 MAIAGENT_CHATBOT_ID")

    def _extract_text(self, data: dict) -> str:
        return _extract_text(data)

    def _post(self, content: str, conversation_id: Optional[str], attachments: Optional[list] = None) -> AiReply:
        url = f"{self.base_url}/chatbots/{self.chatbot_id}/completions/"
        body = {
            "conversation": conversation_id or None,
            "message": {"content": content, "attachments": attachments or [],
                        "metadata": {"timezone": "Asia/Taipei"}, "queryMetadata": {}},
            "isStreaming": False,
        }
        headers = {"Authorization": f"Api-Key {self.api_key}", "Content-Type": "application/json"}
        t0 = time.monotonic()
        try:
            with httpx.Client(timeout=TIMEOUT_SECONDS, transport=self._transport) as c:
                r = c.post(url, json=body, headers=headers)
        except httpx.TimeoutException as e:
            logger.warning("MaiAgent timeout: %s", type(e).__name__)
            raise AiUnavailableError("TIMEOUT", "AI 回應逾時") from None
        except httpx.HTTPError as e:
            logger.warning("MaiAgent connection error: %s", type(e).__name__)
            raise AiUnavailableError("CONNECTION_ERROR", "無法連線到 AI 服務") from None
        latency = int((time.monotonic() - t0) * 1000)
        if r.status_code // 100 != 2:
            code = "HTTP_5XX" if r.status_code >= 500 else f"HTTP_{r.status_code}"
            logger.warning("MaiAgent HTTP status %s", r.status_code)
            raise AiUnavailableError(code, f"AI 服務回應錯誤（{r.status_code}）")
        try:
            data = r.json()
        except ValueError:
            raise AiUnavailableError("BAD_RESPONSE", "AI 回應不是 JSON") from None
        if not isinstance(data, dict):
            raise AiUnavailableError("BAD_RESPONSE", "AI 回應格式不符")
        return AiReply(text=self._extract_text(data), latency_ms=latency, mode="real",
                       citations=_extract_citations(data), usage=_extract_usage(data),
                       conversation_id=data.get("conversationId"))

    def chat(self, *, student_id: str, conversation_id: Optional[str], message: str,
             context: Optional[str] = None, action: Optional[str] = None,
             attachments: Optional[list] = None) -> AiReply:
        # 背景資料只在新對話第一則訊息帶入
        content = f"{context}\n\n{message}" if context and not conversation_id else message
        return self._post(content, conversation_id)

    def generate_check_question(self, *, student_id: str, problem_text: str, unit_id: Optional[str]):
        prompt = prompts.generate_check_prompt(problem_text, unit_id)
        return prompts.call_with_retry(GeneratedCheckQuestion, lambda: self._post(prompt, None))

    def evaluate_reasoning(self, *, student_id: str, question_text: str, student_answer: str, reasoning: str):
        prompt = prompts.evaluate_prompt(question_text, student_answer, reasoning)
        return prompts.call_with_retry(ReasoningEvaluation, lambda: self._post(prompt, None))

    def make_card(self, *, student_id: str, prompt: str):
        raise AiUnavailableError("NOT_SUPPORTED", "MaiAgent 模式不支援重點卡，請改用 AI_MODE=claude")

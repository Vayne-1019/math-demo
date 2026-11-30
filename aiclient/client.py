"""get_ai_client()：依 AI_MODE 選版本，並（預設）包一層寫 UsageLog。"""
import time
from typing import Optional

from django.conf import settings

from core.models import UsageLog
from core.schemas.ai import AiReply, AiUnavailableError


def config_problem() -> Optional[str]:
    """設定有問題時回傳原因，否則 None。real 缺金鑰時不得退回 mock。"""
    mode = settings.AI_MODE
    if mode not in ("real", "maiagent", "claude", "mock"):
        return f"AI_MODE 值不合法：{mode}"
    if mode in ("real", "maiagent") and (not settings.MAIAGENT_API_KEY or not settings.MAIAGENT_CHATBOT_ID):
        return f"AI_MODE={mode} 但 MAIAGENT_API_KEY 或 MAIAGENT_CHATBOT_ID 未設定"
    if mode == "claude" and not settings.ANTHROPIC_API_KEY:
        return "AI_MODE=claude 但 ANTHROPIC_API_KEY 未設定"
    return None


def _build_client():
    problem = config_problem()
    if problem:
        raise AiUnavailableError("NO_API_KEY", problem)
    if settings.AI_MODE == "claude":
        from .claude import ClaudeAiClient

        return ClaudeAiClient()
    if settings.AI_MODE in ("real", "maiagent"):
        from .real import RealAiClient

        return RealAiClient()
    from .mock import MockAiClient

    return MockAiClient()


class LoggedAiClient:
    """每次呼叫（含失敗）寫一筆 UsageLog。缺設定時，呼叫時記錄失敗後丟出。"""

    def __init__(self):
        self._inner = None
        self._init_error: Optional[AiUnavailableError] = None
        try:
            self._inner = _build_client()
        except AiUnavailableError as e:
            self._init_error = e

    @property
    def mode(self) -> str:
        return getattr(self._inner, "mode", "mock" if settings.AI_MODE == "mock" else "real")

    def _run(self, purpose: str, user_id: str, fn):
        t0 = time.monotonic()
        try:
            if self._init_error:
                raise self._init_error
            result = fn(self._inner)
        except AiUnavailableError as e:
            UsageLog.objects.create(user_id=user_id, purpose=purpose, mode=self.mode,
                                    latency_ms=int((time.monotonic() - t0) * 1000), ok=False,
                                    error_code=e.code[:50])
            raise
        reply: AiReply = result[1] if isinstance(result, tuple) else result
        u = reply.usage
        UsageLog.objects.create(user_id=user_id, purpose=purpose, mode=reply.mode, latency_ms=reply.latency_ms,
                                input_tokens=u.input_tokens, output_tokens=u.output_tokens,
                                credits_used=u.credits, model=u.model, ok=True)
        return result

    def chat(self, *, student_id, conversation_id, message, context=None, action=None, attachments=None):
        return self._run("chat", student_id, lambda c: c.chat(
            student_id=student_id, conversation_id=conversation_id, message=message,
            context=context, action=action, attachments=attachments))

    def generate_check_question(self, *, student_id, problem_text, unit_id):
        return self._run("generate_check", student_id, lambda c: c.generate_check_question(
            student_id=student_id, problem_text=problem_text, unit_id=unit_id))

    def evaluate_reasoning(self, *, student_id, question_text, student_answer, reasoning):
        return self._run("evaluate_reasoning", student_id, lambda c: c.evaluate_reasoning(
            student_id=student_id, question_text=question_text, student_answer=student_answer,
            reasoning=reasoning))


def get_ai_client(logged: bool = True):
    """logged=True（預設）：包裝版，會寫 UsageLog；缺金鑰時於呼叫時丟 AiUnavailableError。
    logged=False：原始版本，缺金鑰時立即丟錯。"""
    return LoggedAiClient() if logged else _build_client()

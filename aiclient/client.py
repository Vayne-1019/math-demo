"""get_ai_client()：依 AI_MODE 選版本，並（預設）包一層寫 UsageLog。"""
import time
from datetime import datetime
from datetime import time as dtime
from typing import Optional

from django.conf import settings
from django.utils import timezone

from core.auth_api import ApiException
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
    if settings.AI_MODE == "maiagent":
        from .maiagent import MaiAgentAiClient

        return MaiAgentAiClient()
    if settings.AI_MODE == "real":
        from .real import RealAiClient

        return RealAiClient()
    from .mock import MockAiClient

    return MockAiClient()


NO_KEY_MESSAGE = "網站還沒設定 AI 金鑰，AI 目前無法使用（請管理者檢查主機的 AI 設定）。"


def unavailable_message(e: AiUnavailableError, default: str) -> str:
    """給學生看的錯誤訊息：缺金鑰要講清楚（不能默默退回模擬），其他情況用一般說法。"""
    if e.code == "NO_API_KEY":
        # 依實際缺的設定說明（例如 MAIAGENT_CHATBOT_ID），不要一律寫 ANTHROPIC_API_KEY
        reason = str(e).strip()
        return f"網站還沒設定好 AI，AI 目前無法使用（缺少：{reason}）。" if reason else NO_KEY_MESSAGE
    if e.code == "USAGE_LIMIT":
        return "網站的 AI 額度暫時用完了，AI 目前無法回覆（請管理者到 Anthropic Console 調整用量上限）。"
    return f"{default}（錯誤代碼：{e.code}）"


USER_LIMIT_MESSAGE = "目前為測試期間，您已達到回覆上限，明天再來試試吧。"


def user_calls_today(user_id: str) -> int:
    """這個帳號今天（台北時間）已成功取得的 AI 回覆數（提示、聊天、出題、評估都算）。"""
    now = timezone.localtime()
    start = datetime.combine(now.date(), dtime.min, tzinfo=now.tzinfo)
    return UsageLog.objects.filter(user_id=user_id, ok=True, created_at__gte=start).count()


def user_limit_reached(user_id: str) -> bool:
    limit = settings.AI_USER_DAILY_LIMIT
    return bool(limit and limit > 0 and user_calls_today(user_id) >= limit)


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

    @property
    def conv_mode(self) -> str:
        """AiConversation.mode：maiagent 的對話代號和 Claude 的分開存。"""
        return getattr(self._inner, "conv_mode", None) or self.mode

    def _run(self, purpose: str, user_id: str, fn):
        # 每帳號每日上限：超過就不呼叫 API。評估學生說明時改丟 AiUnavailableError，
        # 讓作答照常保存並依 D4 記「待覆核」，不會因為上限而遺失學生的答案。
        if user_limit_reached(user_id):
            if purpose == "evaluate_reasoning":
                raise AiUnavailableError("USER_DAILY_LIMIT", USER_LIMIT_MESSAGE)
            raise ApiException("RATE_LIMITED", USER_LIMIT_MESSAGE)
        t0 = time.monotonic()
        try:
            if self._init_error:
                raise self._init_error
            result = fn(self._inner)
        except AiUnavailableError as e:
            UsageLog.objects.create(user_id=user_id, purpose=purpose, mode=self.mode,
                                    latency_ms=int((time.monotonic() - t0) * 1000), ok=False,
                                    error_code=e.code[:50], error_detail=(e.detail or str(e))[:300])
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

    def read_problem(self, *, student_id, attachments, prompt):
        """讀題（照片裡有哪幾題）。回傳 (ReadResult 或 None, AiReply)；None = AI 有回但格式不對。"""
        from .reading import parse_read

        def run(c):
            if hasattr(c, "read_problem"):
                return c.read_problem(student_id=student_id, attachments=attachments, prompt=prompt)
            # MaiAgent／real：用一個全新的平台對話送照片與讀題指令（不沿用學生的對話）
            reply = c.chat(student_id=student_id, conversation_id=None, message=prompt,
                           context=None, action="READ", attachments=attachments)
            return parse_read(reply.text), reply

        return self._run("read_problem", student_id, run)

    def make_card(self, *, student_id, prompt):
        from . import maiagent_card  # CARD_MODE=maiagent 時改送重點卡助理

        return self._run("study_card", student_id,
                         lambda c: maiagent_card.make_card(c, student_id=student_id, prompt=prompt))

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

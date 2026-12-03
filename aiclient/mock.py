"""模擬模式 AI（讀 fixtures/mock-ai）。回覆一律標示【模擬回覆】，mode="mock"。"""
import json
import time
from pathlib import Path
from typing import Optional

from django.conf import settings

from core.schemas.ai import AiReply, AiUnavailableError, GeneratedCheckQuestion, ReasoningEvaluation


def _load(name: str) -> dict:
    path = Path(settings.BASE_DIR) / "fixtures" / "mock-ai" / name
    return json.loads(path.read_text(encoding="utf-8"))


def _ms(t0: float) -> int:
    return int((time.monotonic() - t0) * 1000)


class MockAiClient:
    mode = "mock"

    def chat(self, *, student_id: str, conversation_id: Optional[str], message: str,
             context: Optional[str] = None, action: Optional[str] = None,
             attachments: Optional[list] = None) -> AiReply:
        t0 = time.monotonic()
        data = _load("chat.json")
        text = data.get(action or "ASK") or data["ASK"]
        if not text.startswith("【模擬回覆】"):
            text = "【模擬回覆】" + text
        # 模擬模式沒有平台對話，不編造 conversationId
        return AiReply(text=text, latency_ms=_ms(t0), mode="mock")

    def read_problem(self, *, student_id: str, attachments: list, prompt: str):
        """模擬讀題：不看照片內容，固定回一題並標明是模擬。"""
        from .reading import ReadQuestion, ReadResult

        t0 = time.monotonic()
        text = "【模擬讀題】附件中的題目（模擬模式不會真的讀照片）"
        return (ReadResult(questions=[ReadQuestion(label="", text=text)]),
                AiReply(text=text, latency_ms=_ms(t0), mode="mock"))

    def generate_check_question(self, *, student_id: str, problem_text: str, unit_id: Optional[str]):
        t0 = time.monotonic()
        raw = _load("generate-check.json")["default"]
        q = GeneratedCheckQuestion.model_validate(raw)
        return q, AiReply(text=json.dumps(raw, ensure_ascii=False), latency_ms=_ms(t0), mode="mock")

    def evaluate_reasoning(self, *, student_id: str, question_text: str, student_answer: str, reasoning: str):
        t0 = time.monotonic()
        data = _load("evaluate-reasoning.json")
        rule = next((r for r in data["rules"] if r["ifContains"] in reasoning), data["fallback"])
        raw = {k: rule[k] for k in ("verdict", "feedback", "suggestedTagIds")}
        ev = ReasoningEvaluation.model_validate(raw)
        return ev, AiReply(text=json.dumps(raw, ensure_ascii=False), latency_ms=_ms(t0), mode="mock")


def _mock_card(self, *, student_id: str, prompt: str):
    """模擬模式的重點卡：固定內容（fixtures/mock-ai/study-card.json），標題標示「模擬」。"""
    t0 = time.monotonic()
    raw = _load("study-card.json")
    return raw, AiReply(text=json.dumps(raw, ensure_ascii=False), latency_ms=_ms(t0), mode="mock")


MockAiClient.make_card = _mock_card


class FailingMockClient:
    """測試用：所有方法都丟 AiUnavailableError。"""

    mode = "mock"

    def __init__(self, code: str = "MOCK_FAILURE"):
        self.code = code

    def _fail(self):
        raise AiUnavailableError(self.code, "模擬 AI 失敗（測試用）")

    def chat(self, **kwargs):
        self._fail()

    def generate_check_question(self, **kwargs):
        self._fail()

    def evaluate_reasoning(self, **kwargs):
        self._fail()

    def read_problem(self, **kwargs):
        self._fail()

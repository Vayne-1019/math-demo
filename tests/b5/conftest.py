import pytest

from core.schemas.ai import (
    AiReply,
    AiUnavailableError,
    GeneratedCheckQuestion,
    ReasoningEvaluation,
    WrongAnswer,
)


class FakeAi:
    """符合 AiClient 介面的假物件（B4 完成前使用）。"""

    def __init__(self, verdict="SOUND", fail=False):
        self.verdict, self.fail, self.eval_calls = verdict, fail, 0

    def generate_check_question(self, *, student_id, problem_text, unit_id):
        gq = GeneratedCheckQuestion(
            questionText="計算 −4 ＋ 7", correctAnswer="3", unitId="7A-1-2",
            wrongAnswers=[WrongAnswer(answer="-11", tagId="SIGN_RULE", explanation="把 −4＋7 當成同號相加")],
        )
        return gq, AiReply(text="", latency_ms=1, mode="mock")

    def evaluate_reasoning(self, *, student_id, question_text, student_answer, reasoning):
        self.eval_calls += 1
        if self.fail:
            raise AiUnavailableError("TIMEOUT", "逾時")
        ev = ReasoningEvaluation(verdict=self.verdict, feedback="說明收到", suggestedTagIds=[])
        return ev, AiReply(text="", latency_ms=1, mode="mock")


@pytest.fixture
def fake_ai(monkeypatch):
    ai = FakeAi()
    monkeypatch.setattr("checks.services.get_ai", lambda: ai)
    return ai


def _make_cq():
    from core.models import CheckQuestion, Problem, User

    a = User.objects.get(login_id="student-a")
    p = Problem.objects.filter(student=a).first()
    return CheckQuestion.objects.create(
        problem=p, question_text="計算 −4 ＋ 7", correct_answer="3", source="mock",
        wrong_answers=[{"answer": "-11", "tagId": "SIGN_RULE", "explanation": "x"}],
    )


@pytest.fixture
def cq(seeded_db):
    """student-a 的第一題 + 一道檢核題（正解 3）。"""
    return _make_cq()


@pytest.fixture
def cq_t(transactional_db):
    from core.seed import TEST_SEED_PATH, load_seed

    load_seed(TEST_SEED_PATH)
    return _make_cq()

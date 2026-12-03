"""上傳後的引導流程：讀題寫回標題、多題拆成多筆、詳解門檻、三種 AI 模式的讀題。"""
import json

import httpx
import pytest
from django.test import override_settings

from aiclient import client as client_mod
from aiclient.mock import FailingMockClient, MockAiClient
from aiclient.reading import PLACEHOLDER, ReadQuestion, ReadResult
from core.models import Attachment, Problem, StudentQuestion, UsageLog, User
from core.schemas.ai import AiReply

TWO = [{"label": "第 9 題", "text": "計算 $-3+5$"}, {"label": "第 10 題", "text": "計算 $4-7$"}]


@pytest.fixture
def photo_prob(seeded_db):
    a = User.objects.get(login_id="student-a")
    p = Problem.objects.create(student=a, question_text=PLACEHOLDER, tag_version="v0.1-draft", description="卡住")
    Attachment.objects.create(owner=a, storage_key="", mime_type="image/jpeg", size_bytes=3, data=b"abc",
                              original_name="q.jpg", problem=p)
    return p


class TwoQuestionClient(MockAiClient):
    def read_problem(self, **kw):
        r = ReadResult(questions=[ReadQuestion(**q) for q in TWO])
        return r, AiReply(text="{}", latency_ms=1, mode="mock")


def post(c, url, body=None):
    return c.post(url, body or {}, content_type="application/json")


def test_mock_read_writes_title(client_as, photo_prob):
    c = client_as("student-a")
    assert c.get(f"/api/problems/{photo_prob.id}/assist").json()["needsRead"] is True
    r = post(c, f"/api/problems/{photo_prob.id}/read").json()
    assert len(r["questions"]) == 1
    photo_prob.refresh_from_db()
    assert "模擬讀題" in photo_prob.question_text
    assert UsageLog.objects.filter(purpose="read_problem", ok=True).count() == 1
    # 開始問之後就不再呼叫 AI 讀題
    post(c, f"/api/problems/{photo_prob.id}/chat", {"message": "請給我提示", "action": "HINT"})
    assert c.get(f"/api/problems/{photo_prob.id}/assist").json()["needsRead"] is False
    post(c, f"/api/problems/{photo_prob.id}/read")
    assert UsageLog.objects.filter(purpose="read_problem").count() == 1


def test_two_questions_split(client_as, photo_prob, monkeypatch):
    monkeypatch.setattr(client_mod, "_build_client", lambda: TwoQuestionClient())
    c = client_as("student-a")
    r = post(c, f"/api/problems/{photo_prob.id}/read").json()
    assert [q["label"] for q in r["questions"]] == ["第 9 題", "第 10 題"]
    photo_prob.refresh_from_db()
    assert photo_prob.question_text == PLACEHOLDER  # 等學生勾選
    r = post(c, f"/api/problems/{photo_prob.id}/split", {"questions": r["questions"]})
    assert r.status_code == 201
    body = r.json()
    assert body["problem"]["questionText"].startswith("第 9 題")
    assert len(body["others"]) == 1 and body["others"][0]["questionText"].startswith("第 10 題")
    other = Problem.objects.get(id=body["others"][0]["id"])
    assert other.student_id == photo_prob.student_id and other.description == "卡住"
    # 兩筆都看得到原圖
    for pid in (photo_prob.id, other.id):
        att = Problem.objects.get(id=pid).files.get()
        assert c.get(f"/api/attachments/{att.id}").content == b"abc"
    # 已整理過不能再拆
    assert post(c, f"/api/problems/{photo_prob.id}/split", {"questions": TWO}).status_code == 400


def test_split_pick_only_one(client_as, photo_prob):
    c = client_as("student-a")
    r = post(c, f"/api/problems/{photo_prob.id}/split", {"questions": TWO[1:]}).json()
    assert r["others"] == [] and r["problem"]["questionText"].startswith("第 10 題")


def test_split_and_read_need_owner(client_as, photo_prob):
    assert post(client_as("student-b"), f"/api/problems/{photo_prob.id}/split", {"questions": TWO}).status_code == 403
    assert post(client_as("student-b"), f"/api/problems/{photo_prob.id}/read").status_code == 403
    assert client_as("teacher-1").get(f"/api/problems/{photo_prob.id}/assist").status_code == 403


def test_read_failure_does_not_block(client_as, photo_prob, monkeypatch):
    monkeypatch.setattr(client_mod, "_build_client", lambda: FailingMockClient("TIMEOUT"))
    r = post(client_as("student-a"), f"/api/problems/{photo_prob.id}/read")
    assert r.status_code == 200 and r.json()["questions"] == []
    photo_prob.refresh_from_db()
    assert photo_prob.question_text == PLACEHOLDER


def test_maiagent_style_read_via_chat(client_as, photo_prob, monkeypatch):
    """沒有 read_problem 的用戶端（MaiAgent／real）改走 chat，回覆 JSON 再解析。"""
    seen = {}

    class ChatOnly:
        mode = "real"

        def chat(self, **kw):
            seen.update(kw)
            return AiReply(text="```json\n" + json.dumps({"questions": TWO[:1]}, ensure_ascii=False) + "\n```",
                           latency_ms=1, mode="real", conversation_id="c-new")

    monkeypatch.setattr(client_mod, "_build_client", lambda: ChatOnly())
    post(client_as("student-a"), f"/api/problems/{photo_prob.id}/read")
    photo_prob.refresh_from_db()
    assert photo_prob.question_text.startswith("第 9 題")
    assert seen["conversation_id"] is None and seen["attachments"] == [("image/jpeg", b"abc")]


def test_claude_read_problem():
    from aiclient.claude import ClaudeAiClient

    class Blk:
        type = "text"
        text = json.dumps({"questions": TWO})

    class Resp:
        stop_reason = "end_turn"
        content = [Blk()]
        model = "m"

        class usage:
            input_tokens = 1
            output_tokens = 1

    class Msgs:
        def create(self, **kw):
            Msgs.kw = kw
            return Resp()

    class Fake:
        messages = Msgs()

        class beta:
            messages = Msgs()

    with override_settings(ANTHROPIC_API_KEY="x"):
        c = ClaudeAiClient(client=Fake())
    import base64
    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")
    result, reply = c.read_problem(student_id="s", attachments=[("image/png", png)], prompt="讀題")
    assert [q.label for q in result.questions] == ["第 9 題", "第 10 題"]
    assert Msgs.kw["messages"][0]["content"][0]["type"] == "image"


@override_settings(SOLUTION_UNLOCK_AFTER=2)
def test_solution_locked_until_guided(client_as, photo_prob):
    c = client_as("student-a")
    url = f"/api/problems/{photo_prob.id}/chat"
    sol = {"message": "請給我詳解", "action": "SOLUTION"}
    assert c.get(f"/api/problems/{photo_prob.id}/assist").json()["solutionUnlocked"] is False
    assert post(c, url, sol).status_code == 400
    assist = f"/api/problems/{photo_prob.id}/assist"
    post(c, url, {"message": "請給我提示", "action": "HINT"})
    r = c.get(assist).json()
    assert r["guidedCount"] == 1 and r["solutionUnlocked"] is False
    post(c, url, {"message": "為什麼", "action": "ASK"})
    assert c.get(assist).json()["solutionUnlocked"] is True
    assert post(c, url, sol).status_code == 200
    assert StudentQuestion.objects.filter(problem=photo_prob, action="SOLUTION").count() == 1


def test_default_unlock_is_three(monkeypatch):
    from aiclient.reading import solution_unlock_after

    monkeypatch.delenv("SOLUTION_UNLOCK_AFTER", raising=False)
    assert solution_unlock_after() == 3
    monkeypatch.setenv("SOLUTION_UNLOCK_AFTER", "5")
    assert solution_unlock_after() == 5


def test_split_problem_chat_context_mentions_only_this(client_as, photo_prob):
    seen = {}
    orig = MockAiClient.chat

    def spy(self, **kw):
        seen.update(kw)
        return orig(self, **kw)

    MockAiClient.chat = spy
    try:
        c = client_as("student-a")
        post(c, f"/api/problems/{photo_prob.id}/split", {"questions": TWO})
        post(c, f"/api/problems/{photo_prob.id}/chat", {"message": "請給我提示", "action": "HINT"})
    finally:
        MockAiClient.chat = orig
    assert "第 9 題" in seen["context"] and "只討論【本題】" in seen["context"]


# ---- 第 5 點：讀題時順便歸單元
def _unit_ids():
    from core.models import Unit

    return list(Unit.objects.order_by("id").values_list("id", flat=True)[:2])


def test_split_sets_unit_per_question(client_as, photo_prob, monkeypatch):
    u1, u2 = _unit_ids()
    qs = [{**TWO[0], "unitId": u1}, {**TWO[1], "unitId": u2}]

    class C(MockAiClient):
        def read_problem(self, **kw):
            assert u1 in kw["prompt"]  # 單元清單有送給 AI
            return ReadResult(questions=[ReadQuestion(**q) for q in qs]), AiReply(text="{}", latency_ms=1, mode="mock")

    monkeypatch.setattr(client_mod, "_build_client", lambda: C())
    c = client_as("student-a")
    r = post(c, f"/api/problems/{photo_prob.id}/read").json()
    assert [q["unitId"] for q in r["questions"]] == [u1, u2]
    body = post(c, f"/api/problems/{photo_prob.id}/split", {"questions": r["questions"]}).json()
    assert body["problem"]["unitId"] == u1 and body["others"][0]["unitId"] == u2


def test_single_read_sets_unit_and_rejects_unknown(client_as, photo_prob, monkeypatch):
    u1 = _unit_ids()[0]
    for uid, want in (("9Z-9-9", None), (u1, u1)):
        Problem.objects.filter(id=photo_prob.id).update(question_text=PLACEHOLDER, unit=None)

        class C(MockAiClient):
            def read_problem(self, **kw):
                return (ReadResult(questions=[ReadQuestion(label="", text="x", unitId=uid)]),
                        AiReply(text="{}", latency_ms=1, mode="mock"))

        monkeypatch.setattr(client_mod, "_build_client", lambda: C())
        post(client_as("student-a"), f"/api/problems/{photo_prob.id}/read")
        photo_prob.refresh_from_db()
        assert photo_prob.unit_id == want


def test_typed_problem_gets_unit_once(client_as, seeded_db, monkeypatch):
    u1 = _unit_ids()[0]
    seen = []

    class C(MockAiClient):
        def read_problem(self, **kw):
            seen.append(kw["prompt"])
            return (ReadResult(questions=[ReadQuestion(label="", text="AI 改寫", unitId=u1)]),
                    AiReply(text="{}", latency_ms=1, mode="mock"))

    monkeypatch.setattr(client_mod, "_build_client", lambda: C())
    a = User.objects.get(login_id="student-a")
    p = Problem.objects.create(student=a, question_text="−3＋5＝？", tag_version="v0.1-draft")
    c = client_as("student-a")
    assert c.get(f"/api/problems/{p.id}/assist").json()["needsRead"] is True
    r = post(c, f"/api/problems/{p.id}/read").json()
    p.refresh_from_db()
    assert p.unit_id == u1 and p.question_text == "−3＋5＝？" and r["questions"] == []
    assert "−3＋5＝？" in seen[0]
    assert c.get(f"/api/problems/{p.id}/assist").json()["needsRead"] is False


def test_no_auto_unit_after_chat_started(client_as, seeded_db):
    a = User.objects.get(login_id="student-a")
    p = Problem.objects.create(student=a, question_text="−3＋5＝？", tag_version="v0.1-draft")
    c = client_as("student-a")
    post(c, f"/api/problems/{p.id}/chat", {"message": "請給我提示", "action": "HINT"})
    assert c.get(f"/api/problems/{p.id}/assist").json()["needsRead"] is False

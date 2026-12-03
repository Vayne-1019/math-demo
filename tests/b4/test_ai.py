import json
import logging
import re

import httpx
import pytest
from django.test import override_settings

from aiclient import client as client_mod
from aiclient.logging_filter import RedactSecretsFilter
from aiclient.mock import FailingMockClient, MockAiClient
from aiclient.real import RealAiClient
from core.models import AiConversation, AssistEvent, Problem, UsageLog, User
from core.schemas.ai import AiUnavailableError

KEY = "SECRET-KEY-12345"
OK_QUESTION = {"questionText": "計算 −4 ＋ 7", "correctAnswer": "3", "unitId": None, "wrongAnswers": []}
OK_EVAL = {"verdict": "SOUND", "feedback": "不錯", "suggestedTagIds": []}


@pytest.fixture
def prob(seeded_db):
    a = User.objects.get(login_id="student-a")
    return Problem.objects.create(student=a, question_text="−3＋5＝？", tag_version="v0.1-draft")


def chat(c, pid, action="HINT", message="我不會"):
    return c.post(f"/api/problems/{pid}/chat", {"message": message, "action": action, "stuckStep": "第1步"},
                  content_type="application/json")


def real_client(handler):
    return RealAiClient(api_key=KEY, chatbot_id="bot1", base_url="https://x.test/api/v1",
                        transport=httpx.MockTransport(handler))


# ---- 必測 #1
def test_hint_has_no_final_answer(client_as, prob):
    r = chat(client_as("student-a"), prob.id, "HINT")
    assert r.status_code == 200
    body = r.json()
    assert body["mode"] == "mock"
    assert "【模擬回覆】" in body["html"]
    assert not re.search(r"(?<![\d.])2(?![\d.])", re.sub(r"<[^>]+>", "", body["html"]))
    assert AssistEvent.objects.get(problem=prob).kind == "AFTER_HINT"
    assert AssistEvent.objects.get(problem=prob).stuck_step == "第1步"


@override_settings(SOLUTION_UNLOCK_AFTER=0)
def test_solution_records_event(client_as, prob):
    assert chat(client_as("student-a"), prob.id, "SOLUTION").status_code == 200
    assert AssistEvent.objects.get(problem=prob).kind == "AFTER_SOLUTION"


# ---- 必測 #12
def test_ai_failure_returns_unavailable(client_as, prob, monkeypatch):
    monkeypatch.setattr(client_mod, "_build_client", lambda: FailingMockClient("TIMEOUT"))
    r = chat(client_as("student-a"), prob.id)
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "AI_UNAVAILABLE"
    log = UsageLog.objects.get()
    assert log.ok is False and log.error_code == "TIMEOUT" and log.purpose == "chat"
    assert not AssistEvent.objects.exists()  # 失敗不記為已給提示


def test_success_writes_usage_log_with_null_usage(client_as, prob):
    chat(client_as("student-a"), prob.id, "ASK")
    log = UsageLog.objects.get()
    assert log.ok and log.input_tokens is None and log.credits_used is None


def test_script_removed(client_as, prob, monkeypatch):
    class Evil(MockAiClient):
        def chat(self, **kw):
            r = super().chat(**kw)
            r.text = "答案 $x$ <script>alert(1)</script><img src=x onerror=alert(1)>"
            return r

    monkeypatch.setattr(client_mod, "_build_client", lambda: Evil())
    html = chat(client_as("student-a"), prob.id).json()["html"]
    assert "<script" not in html and "alert(1)" not in html and "onerror" not in html
    assert "$x$" in html


# ---- 權限與對話隔離
def test_other_student_forbidden(client_as, prob):
    assert chat(client_as("student-b"), prob.id).status_code == 403
    assert chat(client_as("teacher-1"), prob.id).status_code == 403
    assert chat(client_as("student-a"), "nope").status_code == 404


def test_validation_error(client_as, prob):
    r = client_as("student-a").post(f"/api/problems/{prob.id}/chat", {"message": "", "action": "HINT"},
                                    content_type="application/json")
    assert r.status_code == 400


def test_conversation_per_student(client_as, prob):
    chat(client_as("student-a"), prob.id)
    chat(client_as("student-a"), prob.id)
    assert AiConversation.objects.filter(problem=prob).count() == 1
    assert AiConversation.objects.get().student.login_id == "student-a"
    assert AiConversation.objects.get().maiagent_conversation_id is None  # mock 不編造 id


def test_real_conversation_id_saved_and_scoped(client_as, prob, monkeypatch):
    seen = []

    def handler(req):
        seen.append(json.loads(req.content)["conversation"])
        return httpx.Response(200, json={"content": "好的", "conversationId": "conv-1"})

    monkeypatch.setattr(client_mod, "_build_client", lambda: real_client(handler))
    chat(client_as("student-a"), prob.id)
    chat(client_as("student-a"), prob.id)
    assert seen == [None, "conv-1"]
    c = AiConversation.objects.get()
    assert c.maiagent_conversation_id == "conv-1" and c.student.login_id == "student-a"
    # 學生 B 即使自己有同題 id 也不會拿到 A 的對話：查詢含 student
    b = User.objects.get(login_id="student-b")
    pb = Problem.objects.create(student=b, question_text="q", tag_version="v")
    chat(client_as("student-b"), pb.id)
    assert seen[-1] is None
    assert AiConversation.objects.filter(student=b).get().maiagent_conversation_id == "conv-1"  # B 自己的新對話
    assert AiConversation.objects.count() == 2


def test_rate_limited(client_as, prob):
    with override_settings(AI_DAILY_CALL_LIMIT=2):
        c = client_as("student-a")
        assert chat(c, prob.id).status_code == 200
        assert chat(c, prob.id).status_code == 200
        r = chat(c, prob.id)
    assert r.status_code == 429 and r.json()["error"]["code"] == "RATE_LIMITED"


# ---- health
def test_health_mock(client):
    assert client.get("/api/health/ai").status_code == 200


@override_settings(AI_MODE="real", MAIAGENT_API_KEY="", MAIAGENT_CHATBOT_ID="")
def test_health_real_without_key_fails(client):
    r = client.get("/api/health/ai")
    assert r.status_code == 503 and "MAIAGENT_API_KEY" in r.json()["error"]["message"]


@override_settings(AI_MODE="real", MAIAGENT_API_KEY="", MAIAGENT_CHATBOT_ID="")
def test_real_without_key_does_not_fall_back_to_mock(client_as, prob):
    r = chat(client_as("student-a"), prob.id)
    assert r.status_code == 503
    assert UsageLog.objects.get().ok is False


@override_settings(AI_MODE="real", MAIAGENT_API_KEY="k", MAIAGENT_CHATBOT_ID="b")
def test_health_real_configured_is_not_claimed_verified(client):
    assert client.get("/api/health/ai").json()["verified"] is False


# ---- real client 請求格式
def test_request_format():
    captured = {}

    def handler(req):
        captured["req"] = req
        return httpx.Response(200, json={"content": "ok", "conversationId": "c9"})

    reply = real_client(handler).chat(student_id="s", conversation_id=None, message="hi")
    req = captured["req"]
    assert str(req.url) == "https://x.test/api/v1/chatbots/bot1/completions/"
    assert req.headers["Authorization"] == f"Api-Key {KEY}"
    body = json.loads(req.content)
    assert body == {"conversation": None,
                    "message": {"content": "hi", "attachments": [],
                                "metadata": {"timezone": "Asia/Taipei"}, "queryMetadata": {}},
                    "isStreaming": False}
    assert reply.conversation_id == "c9" and reply.mode == "real"
    assert reply.citations == [] and reply.usage.input_tokens is None and reply.usage.credits is None


def test_hidden_calls_start_new_conversation():
    bodies = []

    def handler(req):
        bodies.append(json.loads(req.content))
        return httpx.Response(200, json={"content": json.dumps(OK_QUESTION)})

    real_client(handler).generate_check_question(student_id="s", problem_text="p", unit_id=None)
    assert bodies[0]["conversation"] is None


@pytest.mark.parametrize("status,code", [(429, "HTTP_429"), (500, "HTTP_5XX"), (503, "HTTP_5XX"), (401, "HTTP_401")])
def test_http_errors(status, code):
    with pytest.raises(AiUnavailableError) as e:
        real_client(lambda r: httpx.Response(status)).chat(student_id="s", conversation_id=None, message="x")
    assert e.value.code == code


def test_timeout_and_connection():
    def boom(exc):
        def h(req):
            raise exc
        return h

    with pytest.raises(AiUnavailableError) as e:
        real_client(boom(httpx.ReadTimeout("t"))).chat(student_id="s", conversation_id=None, message="x")
    assert e.value.code == "TIMEOUT"
    with pytest.raises(AiUnavailableError) as e:
        real_client(boom(httpx.ConnectError("c"))).chat(student_id="s", conversation_id=None, message="x")
    assert e.value.code == "CONNECTION_ERROR"


def test_no_text_field_is_bad_response_not_empty():
    with pytest.raises(AiUnavailableError) as e:
        real_client(lambda r: httpx.Response(200, json={"conversationId": "c"})).chat(
            student_id="s", conversation_id=None, message="x")
    assert e.value.code == "BAD_RESPONSE"


# ---- 隱藏呼叫輸出驗證與重試
def test_bad_json_retries_once_then_bad_output():
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(200, json={"content": "這不是 JSON"})

    with pytest.raises(AiUnavailableError) as e:
        real_client(handler).generate_check_question(student_id="s", problem_text="p", unit_id=None)
    assert e.value.code == "BAD_OUTPUT" and len(calls) == 2


def test_retry_succeeds_second_time_and_fence_stripped():
    outs = iter(["壞掉", "```json\n" + json.dumps(OK_EVAL) + "\n```"])

    def handler(req):
        return httpx.Response(200, json={"content": next(outs)})

    ev, reply = real_client(handler).evaluate_reasoning(student_id="s", question_text="q", student_answer="3",
                                                       reasoning="因為")
    assert ev.verdict == "SOUND"


def test_unknown_tag_rejected():
    bad = dict(OK_EVAL, suggestedTagIds=["MADE_UP"])
    with pytest.raises(AiUnavailableError) as e:
        real_client(lambda r: httpx.Response(200, json={"content": json.dumps(bad)})).evaluate_reasoning(
            student_id="s", question_text="q", student_answer="3", reasoning="r")
    assert e.value.code == "BAD_OUTPUT"


# ---- mock hidden calls + usage log
def test_mock_hidden_calls_logged(seeded_db):
    a = User.objects.get(login_id="student-a")
    c = client_mod.get_ai_client()
    q, _ = c.generate_check_question(student_id=a.id, problem_text="p", unit_id=None)
    ev, _ = c.evaluate_reasoning(student_id=a.id, question_text="q", student_answer="3", reasoning="我用絕對值")
    assert q.correctAnswer == "3" and ev.verdict == "SOUND"
    assert set(UsageLog.objects.values_list("purpose", flat=True)) == {"generate_check", "evaluate_reasoning"}


# ---- 日誌
def test_logs_do_not_contain_key(caplog):
    caplog.set_level(logging.DEBUG)
    with override_settings(MAIAGENT_API_KEY=KEY, MAIAGENT_CHATBOT_ID="bot1"):
        for status in (200, 500):
            try:
                real_client(lambda r, s=status: httpx.Response(s, json={"content": "ok"})).chat(
                    student_id="s", conversation_id=None, message="x")
            except AiUnavailableError:
                pass
        logging.getLogger("aiclient.real").warning("debug headers Authorization: Api-Key %s", KEY)
    assert caplog.records
    assert KEY not in caplog.text


def test_redact_filter_unit():
    rec = logging.LogRecord("n", logging.INFO, "f", 1, "Authorization: Api-Key %s ok", (KEY,), None)
    with override_settings(MAIAGENT_API_KEY=KEY):
        RedactSecretsFilter().filter(rec)
    assert KEY not in rec.msg


# ---- admin usage
def test_admin_usage(client_as, prob):
    chat(client_as("student-a"), prob.id)
    assert client_as("student-a").get("/api/admin/usage").status_code == 403
    rows = client_as("admin-1").get("/api/admin/usage").json()["rows"]
    assert rows[0]["count"] == 1 and rows[0]["inputTokens"] is None and rows[0]["ok"] is True
    page = client_as("admin-1").get("/admin/usage")
    assert page.status_code == 200 and "未取得".encode() in page.content

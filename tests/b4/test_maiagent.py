"""AI_MODE=maiagent：用假的 HTTP 層（httpx.MockTransport），不會真的呼叫 MaiAgent。"""
import json

import httpx
import pytest
from django.test import override_settings

from aiclient import client as client_mod
from aiclient.maiagent import MaiAgentAiClient
from core.models import AiConversation, Problem, UsageLog, User
from core.schemas.ai import AiReply, AiUnavailableError

KEY = "SECRET-MAI-KEY-999"
OK_QUESTION = {"questionText": "計算 −4 ＋ 7", "correctAnswer": "3", "unitId": None, "wrongAnswers": []}


def mai(handler, claude=None):
    return MaiAgentAiClient(api_key=KEY, chatbot_id="bot-x", base_url="https://x.test/api/v1",
                            transport=httpx.MockTransport(handler), claude=claude)


@pytest.fixture
def prob(seeded_db):
    a = User.objects.get(login_id="student-a")
    return Problem.objects.create(student=a, question_text="−3＋5＝？", tag_version="v0.1-draft")


def chat(c, pid, message="我不會"):
    return c.post(f"/api/problems/{pid}/chat", {"message": message, "action": "HINT", "stuckStep": "第1步"},
                  content_type="application/json")


def test_success_request_format():
    seen = {}

    def handler(req):
        seen["url"] = str(req.url)
        seen["auth"] = req.headers["Authorization"]
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, json={"conversationId": "conv-1", "content": "先想想正負號"})

    reply = mai(handler).chat(student_id="s", conversation_id=None, message="學生訊息：我不會",
                              context="【本題】−3＋5＝？")
    assert seen["url"] == "https://x.test/api/v1/chatbots/bot-x/completions/"
    assert seen["auth"] == f"Api-Key {KEY}"
    assert seen["body"]["conversation"] is None and seen["body"]["isStreaming"] is False
    assert "【本題】−3＋5＝？" in seen["body"]["message"]["content"]
    assert "國中數學" not in seen["body"]["message"]["content"]  # 不送我們自己的系統提示
    assert reply.text == "先想想正負號" and reply.conversation_id == "conv-1" and reply.mode == "real"


def test_continue_conversation_sends_id_and_skips_context():
    bodies = []

    def handler(req):
        bodies.append(json.loads(req.content))
        return httpx.Response(200, json={"conversationId": "conv-1", "content": "好"})

    mai(handler).chat(student_id="s", conversation_id="conv-1", message="追問", context="【本題】X")
    assert bodies[0]["conversation"] == "conv-1"
    assert bodies[0]["message"]["content"] == "追問"


@pytest.mark.parametrize("status,code", [(401, "HTTP_401"), (429, "HTTP_429"), (502, "HTTP_5XX")])
def test_http_errors(status, code):
    with pytest.raises(AiUnavailableError) as e:
        mai(lambda r: httpx.Response(status)).chat(student_id="s", conversation_id=None, message="x")
    assert e.value.code == code


def test_missing_reply_text_is_error_not_empty_success():
    with pytest.raises(AiUnavailableError) as e:
        mai(lambda r: httpx.Response(200, json={"conversationId": "c"})).chat(
            student_id="s", conversation_id=None, message="x")
    assert e.value.code == "BAD_RESPONSE"


class FakeClaude:
    def __init__(self):
        self.called = []

    def generate_check_question(self, **kw):
        self.called.append("check")
        return "Q", AiReply(text="{}", latency_ms=1, mode="real")

    def make_card(self, **kw):
        self.called.append("card")
        return {}, AiReply(text="{}", latency_ms=1, mode="real")


def test_check_question_and_card_use_claude():
    fake = FakeClaude()
    c = mai(lambda r: pytest.fail("不應呼叫 MaiAgent"), claude=fake)
    c.generate_check_question(student_id="s", problem_text="p", unit_id=None)
    c.make_card(student_id="s", prompt="p")
    assert fake.called == ["check", "card"]


@override_settings(ANTHROPIC_API_KEY="")
def test_without_claude_key_check_falls_back_to_validated_maiagent_and_card_errors():
    c = mai(lambda r: httpx.Response(200, json={"content": json.dumps(OK_QUESTION)}))
    q, _ = c.generate_check_question(student_id="s", problem_text="p", unit_id=None)
    assert q.correctAnswer == "3"
    with pytest.raises(AiUnavailableError) as e:
        c.make_card(student_id="s", prompt="p")
    assert e.value.code == "NO_API_KEY"


# ---- 模式切換
@override_settings(AI_MODE="maiagent", MAIAGENT_API_KEY="k", MAIAGENT_CHATBOT_ID="b")
def test_mode_maiagent_builds_maiagent_client():
    assert isinstance(client_mod._build_client(), MaiAgentAiClient)


@override_settings(AI_MODE="claude", ANTHROPIC_API_KEY="k")
def test_mode_claude_still_builds_claude_client():
    from aiclient.claude import ClaudeAiClient
    assert isinstance(client_mod._build_client(), ClaudeAiClient)


@override_settings(AI_MODE="maiagent", MAIAGENT_API_KEY="", MAIAGENT_CHATBOT_ID="")
def test_maiagent_without_key_errors_not_mock(client_as, prob):
    r = chat(client_as("student-a"), prob.id)
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "AI_UNAVAILABLE"
    assert UsageLog.objects.get().ok is False
    assert UsageLog.objects.get().error_code == "NO_API_KEY"


# ---- 端到端：conversationId 存檔、接續、和 Claude 對話分開、寫 UsageLog
@override_settings(AI_MODE="maiagent", MAIAGENT_API_KEY="k", MAIAGENT_CHATBOT_ID="b")
def test_view_saves_and_reuses_conversation_id(client_as, prob, monkeypatch):
    bodies = []

    def handler(req):
        bodies.append(json.loads(req.content))
        return httpx.Response(200, json={"conversationId": "mai-1", "content": "提示"})

    # 先放一筆 Claude 模式留下的對話（代號是 Claude 的），不能被送到 MaiAgent
    AiConversation.objects.create(student=prob.student, problem=prob, mode="real", maiagent_conversation_id="claude-key")
    monkeypatch.setattr(client_mod, "_build_client", lambda: mai(handler))
    c = client_as("student-a")
    assert chat(c, prob.id).status_code == 200
    assert chat(c, prob.id, "那下一步呢").status_code == 200
    assert bodies[0]["conversation"] is None
    assert bodies[1]["conversation"] == "mai-1"
    conv = AiConversation.objects.get(mode="maiagent")
    assert conv.maiagent_conversation_id == "mai-1"
    assert UsageLog.objects.filter(ok=True, purpose="chat").count() == 2


@override_settings(AI_MODE="maiagent", MAIAGENT_API_KEY="k", MAIAGENT_CHATBOT_ID="b", AI_USER_DAILY_LIMIT=1)
def test_daily_limit_still_applies(client_as, prob, monkeypatch):
    monkeypatch.setattr(client_mod, "_build_client",
                        lambda: mai(lambda r: httpx.Response(200, json={"conversationId": "m", "content": "ok"})))
    c = client_as("student-a")
    assert chat(c, prob.id).status_code == 200
    r = chat(c, prob.id)
    assert r.json()["error"]["code"] == "RATE_LIMITED"


def test_reply_field_constant_is_used(monkeypatch):
    from aiclient import maiagent
    monkeypatch.setattr(maiagent, "REPLY_TEXT_FIELD", "botReply")
    r = mai(lambda req: httpx.Response(200, json={"conversationId": "c", "botReply": "從常數欄位取"})).chat(
        student_id="s", conversation_id=None, message="x")
    assert r.text == "從常數欄位取"


UPLOADED = {"id": "att-1", "type": "image", "filename": "problem-1.png", "file": "https://media.test/x.png"}


def test_attachment_uploaded_then_sent_as_is():
    seen = {}

    def handler(req):
        if req.url.path.endswith("/attachments-upload/"):
            seen["upload_ct"] = req.headers["Content-Type"]
            seen["upload_auth"] = req.headers["Authorization"]
            return httpx.Response(200, json=UPLOADED)
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, json={"conversationId": "c", "content": "看到圖了"})

    mai(handler).chat(student_id="s", conversation_id=None, message="x",
                      attachments=[("image/png", b"\x89PNG..."), ("text/plain", b"skip")])
    assert seen["upload_ct"].startswith("multipart/form-data") and seen["upload_auth"] == f"Api-Key {KEY}"
    assert seen["body"]["message"]["attachments"] == [UPLOADED]


def test_attachment_upload_failure_is_clear_error():
    def handler(req):
        if req.url.path.endswith("/attachments-upload/"):
            return httpx.Response(400)
        pytest.fail("上傳失敗不應繼續送對話")

    with pytest.raises(AiUnavailableError) as e:
        mai(handler).chat(student_id="s", conversation_id=None, message="x", attachments=[("image/png", b"x")])
    assert e.value.code == "ATTACHMENT_UPLOAD_FAILED"


def test_no_upload_when_continuing():
    paths = []

    def handler(req):
        paths.append(req.url.path)
        return httpx.Response(200, json={"conversationId": "c", "content": "ok"})

    mai(handler).chat(student_id="s", conversation_id="c", message="x", attachments=[("image/png", b"x")])
    assert not any(p.endswith("/attachments-upload/") for p in paths)

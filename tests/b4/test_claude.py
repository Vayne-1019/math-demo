"""AI_MODE=claude：一律用假的 SDK 物件，測試不會真的呼叫 Claude API。"""
import json
from types import SimpleNamespace

import anthropic
import httpx
import pytest

from aiclient.claude import ClaudeAiClient
from core.models import AiMessage, UsageLog, User
from core.schemas.ai import AiUnavailableError


def _resp(text, stop="end_turn", model="claude-sonnet-5-5"):
    return SimpleNamespace(content=[SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=text)],
                           stop_reason=stop, model=model, usage=SimpleNamespace(input_tokens=120, output_tokens=30))


class FakeSDK:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []
        self.messages = SimpleNamespace(create=self._create(beta=False))
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create(beta=True)))

    def _create(self, beta):
        def fn(**kw):
            self.calls.append({"beta": beta, **kw})
            r = self.replies.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        return fn


@pytest.fixture
def student(seeded_db):
    return User.objects.get(login_id="student-a")


def test_chat_sends_system_prompt_effort_fallback_and_keeps_history(student, settings):
    settings.CLAUDE_MODEL, settings.CLAUDE_EFFORT = "claude-sonnet-5-5", "low"
    sdk = FakeSDK([_resp("先想想 −3 和 5 的符號"), _resp("對，再試一次")])
    c = ClaudeAiClient(client=sdk)
    png = b"\x89PNG fake"
    r1 = c.chat(student_id=student.id, conversation_id=None, message="請給提示", context="【本題】−3＋5",
                attachments=[("image/png", png), ("application/pdf", b"%PDF-1.4"), ("text/plain", b"x")])
    first = sdk.calls[0]
    assert first["beta"] and first["fallbacks"] == "default" and first["output_config"] == {"effort": "low"}
    assert "thinking" not in first  # Opus 5.5 不能關 thinking，不送這個參數
    assert "國中數學錯題複習助理" in first["system"][0]["text"]
    blocks = first["messages"][0]["content"]
    assert [b["type"] for b in blocks] == ["image", "document", "text"]  # 純文字檔略過
    assert "【本題】" in blocks[-1]["text"]
    assert r1.text == "先想想 −3 和 5 的符號" and r1.mode == "real" and r1.usage.model == "claude-sonnet-5-5"

    r2 = c.chat(student_id=student.id, conversation_id=r1.conversation_id, message="是 −8 嗎")
    msgs = sdk.calls[1]["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant", "user"]
    assert all(b["type"] == "text" for b in msgs[-1]["content"])  # 照片只在第一則
    assert r2.conversation_id == r1.conversation_id
    assert AiMessage.objects.filter(student=student, thread_key=r1.conversation_id).count() == 4


def test_history_is_per_student(student, seeded_db):
    other = User.objects.get(login_id="student-b")
    sdk = FakeSDK([_resp("a"), _resp("b")])
    c = ClaudeAiClient(client=sdk)
    r = c.chat(student_id=student.id, conversation_id=None, message="hi")
    c.chat(student_id=other.id, conversation_id=r.conversation_id, message="偷看")
    assert len(sdk.calls[1]["messages"]) == 1  # 別的學生拿同一個 key 也讀不到紀錄


def test_haiku_uses_plain_endpoint(student, settings):
    settings.CLAUDE_MODEL = "claude-haiku-5-5"
    sdk = FakeSDK([_resp("ok", model="claude-haiku-5-5")])
    ClaudeAiClient(client=sdk).chat(student_id=student.id, conversation_id=None, message="hi")
    assert sdk.calls[0]["beta"] is False and "fallbacks" not in sdk.calls[0]


def test_refusal_and_errors_become_ai_unavailable(student):
    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    cases = [
        (_resp("", stop="refusal"), "REFUSAL"),
        (anthropic.APITimeoutError(request=req), "TIMEOUT"),
        (anthropic.APIConnectionError(request=req), "CONNECTION_ERROR"),
        (anthropic.InternalServerError("x", response=httpx.Response(500, request=req), body=None), "HTTP_5XX"),
    ]
    for r, code in cases:
        with pytest.raises(AiUnavailableError) as e:
            ClaudeAiClient(client=FakeSDK([r])).chat(student_id=student.id, conversation_id=None, message="hi")
        assert e.value.code == code
    assert not AiMessage.objects.exists()  # 失敗不留下半截對話


def test_check_question_json_with_retry(student):
    good = {"questionText": "計算 −4 ＋ 7", "correctAnswer": "3", "unitId": "7A-1-2",
            "wrongAnswers": [{"answer": "-11", "tagId": "SIGN_RULE", "explanation": "同號相加"}]}
    sdk = FakeSDK([_resp("不是 JSON"), _resp("```json\n" + json.dumps(good, ensure_ascii=False) + "\n```")])
    q, _reply = ClaudeAiClient(client=sdk).generate_check_question(student_id=student.id, problem_text="−3＋5",
                                                                  unit_id="7A-1-2")
    assert q.correctAnswer == "3" and len(sdk.calls) == 2
    assert sdk.calls[0]["output_config"] == {"effort": "medium"}  # 出題用 CLAUDE_EFFORT_CHECK
    assert "JSON" in sdk.calls[0]["system"][0]["text"]


def test_missing_key_fails_without_falling_back_to_mock(settings, seeded_db, client_as):
    settings.AI_MODE, settings.ANTHROPIC_API_KEY = "claude", ""
    from core.models import Problem

    p = Problem.objects.filter(student__login_id="student-a").first()
    r = client_as("student-a").post(f"/api/problems/{p.id}/chat", data=json.dumps({"message": "hi", "action": "HINT"}),
                                    content_type="application/json")
    assert r.status_code == 503 and r.json()["error"]["code"] == "AI_UNAVAILABLE"


def test_chat_endpoint_sends_problem_photo_and_description(settings, seeded_db, client_as, monkeypatch):
    import io

    from django.core.files.uploadedfile import SimpleUploadedFile
    from PIL import Image

    settings.AI_MODE, settings.ANTHROPIC_API_KEY = "claude", "test-key-not-real"
    sdk = FakeSDK([_resp("先看第 1 題：$(-3)+5$ 的兩個數符號一樣嗎？")])
    monkeypatch.setattr("aiclient.claude.anthropic.Anthropic", lambda **kw: sdk)
    c = client_as("student-a")
    buf = io.BytesIO()
    Image.new("RGB", (20, 20), "white").save(buf, "PNG")
    att = c.post("/api/uploads", {"file": SimpleUploadedFile("q.png", buf.getvalue(), content_type="image/png")}).json()
    p = c.post("/api/problems", data=json.dumps({"questionText": "", "description": "正負號不會判斷",
                                                  "attachmentIds": [att["id"]]}), content_type="application/json").json()
    r = c.post(f"/api/problems/{p['id']}/chat", data=json.dumps({"message": "我不會", "action": "ASK"}),
               content_type="application/json")
    assert r.status_code == 200, r.content
    assert r.json()["mode"] == "real"
    blocks = sdk.calls[0]["messages"][0]["content"]
    assert blocks[0]["type"] == "image" and blocks[0]["source"]["media_type"] == "image/jpeg"
    assert "正負號不會判斷" in blocks[-1]["text"]


def test_default_model_is_sonnet():
    from django.conf import settings as s

    assert s.CLAUDE_MODEL == "claude-sonnet-5-5"


def test_bad_request_error_type_is_kept_in_code(student):
    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    err = anthropic.BadRequestError("bad", response=httpx.Response(400, request=req),
                                    body={"type": "error", "error": {"type": "invalid_request_error", "message": "x"}})
    with pytest.raises(AiUnavailableError) as e:
        ClaudeAiClient(client=FakeSDK([err, err])).chat(student_id=student.id, conversation_id=None, message="hi")
    assert e.value.code == "HTTP_400_invalid_request_error"


def test_fallback_beta_400_retries_plain_call(student):
    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    err = anthropic.BadRequestError("bad", response=httpx.Response(400, request=req),
                                    body={"type": "error", "error": {"type": "invalid_request_error", "message": "x"}})
    sdk = FakeSDK([err, _resp("提示")])
    reply = ClaudeAiClient(client=sdk).chat(student_id=student.id, conversation_id=None, message="hi")
    assert reply.text == "提示"
    assert [c["beta"] for c in sdk.calls] == [True, False]


def test_admin_usage_lists_recent_failures(seeded_db, client_as):
    UsageLog.objects.create(user=None, purpose="chat", mode="real", ok=False, error_code="HTTP_404_not_found_error")
    html = client_as("admin-1").get("/admin/usage").content.decode()
    assert "HTTP_404_not_found_error" in html


def test_usage_limit_has_clear_code(student):
    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    err = anthropic.BadRequestError(
        "Error code: 400 - You have reached your specified API usage limits.", response=httpx.Response(400, request=req),
        body={"type": "error", "error": {"type": "invalid_request_error",
                                         "message": "You have reached your specified API usage limits."}})
    with pytest.raises(AiUnavailableError) as e:
        ClaudeAiClient(client=FakeSDK([err])).chat(student_id=student.id, conversation_id=None, message="hi")
    assert e.value.code == "USAGE_LIMIT"


def test_usage_limit_detail_is_logged_for_admin(settings, seeded_db, client_as, monkeypatch):
    settings.AI_MODE, settings.ANTHROPIC_API_KEY = "claude", "test-key-not-real"
    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    msg = "You have reached your specified API usage limits."
    err = anthropic.BadRequestError(msg, response=httpx.Response(400, request=req),
                                    body={"type": "error", "error": {"type": "invalid_request_error", "message": msg}})
    monkeypatch.setattr("aiclient.claude.anthropic.Anthropic", lambda **kw: FakeSDK([err]))
    from core.models import Problem

    p = Problem.objects.filter(student__login_id="student-a").first()
    r = client_as("student-a").post(f"/api/problems/{p.id}/chat", content_type="application/json",
                                    data=json.dumps({"message": "hi", "action": "HINT"}))
    assert r.status_code == 503 and "額度" in r.json()["error"]["message"]
    log = UsageLog.objects.get(ok=False)
    assert log.error_code == "USAGE_LIMIT" and "usage limits" in log.error_detail

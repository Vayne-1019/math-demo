"""CARD_MODE=maiagent：用假的 HTTP 層，不會真的呼叫 MaiAgent。"""
import json

import httpx
import pytest
from django.test import override_settings

from aiclient import maiagent_card
from aiclient.maiagent_card import MaiAgentCardClient
from core.schemas.ai import AiReply, AiUnavailableError, Usage
from student import cards

CARD = {"unitTitle": "正負數", "title": "負號不要跟丟", "subtitle": "", "banner": ["先看符號"],
        "sections": [{"type": "rule", "heading": "減負變加正", "rule": "$a-(-b)=a+b$", "example": "$4-(-6)=10$",
                      "tag": "去括號"}] * 8,
        "pitfalls": ["a", "b", "c", "d"], "footer": "加油"}


def card_client(texts, calls=None):
    seq = list(texts)

    def handler(req):
        body = json.loads(req.content)
        if calls is not None:
            calls.append(body)
        return httpx.Response(200, json={"conversationId": "c", "content": seq.pop(0)})

    return MaiAgentCardClient(api_key="K", chatbot_id="card-bot", base_url="https://x.test/api/v1",
                              transport=httpx.MockTransport(handler))


def test_valid_json_and_sanitized_limits():
    calls = []
    raw, reply = card_client([json.dumps(CARD)], calls).make_card(student_id="s", prompt="學生資料")
    assert calls[0]["conversation"] is None and calls[0]["message"]["content"].startswith("學生資料")
    assert reply.usage.model == "maiagent-card"
    data = cards.sanitize(raw)
    assert len(data["sections"]) == 6 and len(data["pitfalls"]) == 3


def test_fenced_json_with_extra_text():
    text = "好的，以下是卡片：\n```json\n" + json.dumps(CARD, ensure_ascii=False) + "\n```\n希望有幫助"
    raw, _ = card_client([text]).make_card(student_id="s", prompt="p")
    assert raw["title"] == "負號不要跟丟"


def test_invalid_output_retries_once_then_bad_output():
    calls = []
    with pytest.raises(AiUnavailableError) as e:
        card_client(["抱歉我無法", "還是不是 JSON"], calls).make_card(student_id="s", prompt="p")
    assert e.value.code == "BAD_OUTPUT" and len(calls) == 2


def test_schema_violation_retries_then_succeeds():
    bad = {"title": "x", "sections": "不是陣列"}
    raw, _ = card_client([json.dumps(bad), json.dumps(CARD)]).make_card(student_id="s", prompt="p")
    assert raw["sections"]


def test_schema_violation_twice_fails():
    bad = {"title": "x", "sections": [{"type": "html"}]}
    with pytest.raises(AiUnavailableError) as e:
        card_client([json.dumps(bad)] * 2).make_card(student_id="s", prompt="p")
    assert e.value.code == "BAD_OUTPUT"


class Inner:
    def __init__(self):
        self.called = 0

    def make_card(self, **kw):
        self.called += 1
        return {}, AiReply(text="{}", latency_ms=1, mode="real", usage=Usage(model="claude"))


@override_settings(CARD_MODE="claude")
def test_card_mode_claude_uses_inner():
    inner = Inner()
    maiagent_card.make_card(inner, student_id="s", prompt="p", card_client=pytest.fail)
    assert inner.called == 1


@override_settings(CARD_MODE="maiagent", CARD_FALLBACK_CLAUDE="false", ANTHROPIC_API_KEY="k")
def test_card_mode_maiagent_failure_does_not_fall_back_by_default():
    inner = Inner()
    with pytest.raises(AiUnavailableError):
        maiagent_card.make_card(inner, student_id="s", prompt="p", card_client=card_client(["x", "y"]))
    assert inner.called == 0


@override_settings(CARD_MODE="maiagent", MAIAGENT_API_KEY="k", MAIAGENT_CARD_CHATBOT_ID="")
def test_missing_card_chatbot_id_is_clear_error():
    with pytest.raises(AiUnavailableError) as e:
        maiagent_card.make_card(Inner(), student_id="s", prompt="p")
    assert e.value.code == "NO_API_KEY"


@override_settings(CARD_MODE="maiagent", CARD_FALLBACK_CLAUDE="true", ANTHROPIC_API_KEY="k")
def test_fallback_to_claude_when_enabled(monkeypatch):
    import aiclient.claude as cl
    hit = []
    monkeypatch.setattr(cl.ClaudeAiClient, "__init__", lambda self, client=None: None)
    monkeypatch.setattr(cl.ClaudeAiClient, "make_card",
                        lambda self, **kw: hit.append(1) or ({}, AiReply(text="{}", latency_ms=1, mode="real")))
    maiagent_card.make_card(Inner(), student_id="s", prompt="p", card_client=card_client(["x", "y"]))
    assert hit == [1]

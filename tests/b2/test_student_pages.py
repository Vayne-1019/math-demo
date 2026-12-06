"""B2 測試：頁面可渲染；整合後學生端改接真實 /api（以 student-a 真實登入跑一遍，回應符合 core/schemas）。
JS 行為（逾時重試、灰階、375px）尚未自動化 → 見 tests/b2/MANUAL_TEST.md。
"""
import json
import uuid

import pytest
from django.test import Client

from core.schemas.api import (
    ChatRes,
    HistoryItem,
    ProblemSummary,
    SubmissionStatusRes,
    SubmitAttemptRes,
    VideoRecommendation,
)


@pytest.fixture(autouse=True)
def _db(db):
    pass


def _seed_problem(seeded_db):
    from core.models import Problem

    return Problem.objects.get(student__login_id="student-a", question_text="計算 −3 ＋ 5")


def _post(c, url, body=None):
    return c.post(url, data=json.dumps(body or {}), content_type="application/json")


@pytest.mark.parametrize("url", ["/student/problems", "/student/problems/new", "/student/problems/p1", "/student/history"])
def test_pages_render(url, seeded_db, client_as):
    r = client_as("student-a").get(url)
    assert r.status_code == 200
    assert b"b2-config" in r.content and "展示資料".encode() in r.content


def test_pages_have_no_secrets_or_answers(seeded_db, client_as):
    html = client_as("student-a").get("/student/problems/p1").content.decode()
    for bad in ("MAIAGENT", "api_key", "chatbot", "Api-Key"):
        assert bad.lower() not in html.lower()


def test_detail_has_required_controls(seeded_db, client_as):
    html = client_as("student-a").get("/student/problems/p1").content.decode()
    for s in ("給我提示", "看詳解", "追問", "出一題同類題", "看不懂題目", "數線方向", "用一句話說明你的想法"):
        assert s in html


def test_pages_require_student_login(seeded_db, client_as):
    assert Client().get("/student/problems").url == "/login?as=student"
    assert client_as("teacher-1").get("/student/problems").url == "/login?as=student"


def test_detail_passes_problem_id_to_js(seeded_db, client_as):
    html = client_as("student-a").get("/student/problems/abc123").content.decode()
    assert '"problemId": "abc123"' in html


def test_no_fake_api_left():
    assert Client().get("/fake-api/problems").status_code == 404


def test_role_redirects_exist(seeded_db):
    assert Client().get("/student/").status_code in (301, 302)
    assert Client().get("/teacher/").status_code in (301, 302)


def test_real_api_flow_student_a(seeded_db, client_as):
    c = client_as("student-a")
    p = _seed_problem(seeded_db)
    items = c.get("/api/problems").json()
    assert [ProblemSummary(**i) for i in items] and any(i["id"] == p.id for i in items)
    chat = c.post(f"/api/problems/{p.id}/chat", data=json.dumps({"message": "給我提示", "action": "HINT"}),
                  content_type="application/json")
    assert chat.status_code == 200, chat.content
    assert ChatRes(**chat.json()).mode == "mock"
    cq = _post(c, f"/api/problems/{p.id}/check-question")
    assert cq.status_code == 200, cq.content
    assert set(cq.json()) == {"checkQuestionId", "questionText", "mode"}  # 不外洩答案
    sid = str(uuid.uuid4())
    body = {"submissionId": sid, "checkQuestionId": cq.json()["checkQuestionId"], "answer": "2",
            "reasoning": "異號相加，用大的絕對值減小的，取大的符號"}
    r = SubmitAttemptRes(**_post(c, "/api/check-attempts", body).json())
    assert r.saveStatus == "SAVED"
    assert SubmitAttemptRes(**_post(c, "/api/check-attempts", body).json()).duplicated is True
    st = SubmissionStatusRes(**c.get(f"/api/check-attempts/by-submission/{sid}").json())
    assert st.found
    [HistoryItem(**i) for i in c.get("/api/me/history").json()]
    [VideoRecommendation(**i) for i in c.get("/api/me/video-recommendations").json()]
    u = _post(c, f"/api/problems/{p.id}/understood", {"understood": True})
    assert ProblemSummary(**u.json()).selfUnderstood is True


def test_other_student_cannot_touch_problem(seeded_db, client_as):
    p = _seed_problem(seeded_db)
    r = _post(client_as("student-b"), f"/api/problems/{p.id}/understood", {"understood": True})
    assert r.status_code in (403, 404)
    assert _post(Client(), f"/api/problems/{p.id}/understood", {"understood": True}).status_code == 401


def test_units_from_bank_in_page_config(seeded_db, client_as):
    import re

    html = client_as("student-a").get("/student/problems").content.decode()
    cfg = json.loads(re.search(r'<script id="b2-config" type="application/json">(.*?)</script>', html, re.DOTALL).group(1))
    ids = [u["id"] for u in cfg["units"]]
    assert ids[:2] == ["7A-1-1", "7A-1-2"] and "9B-1-1" in ids
    assert [g["label"] for g in cfg["grades"]] == ["一上", "一下", "二上", "二下", "三上", "三下", "康橋 G7", "康橋 G8"]
    assert 'id="f-grade"' in html

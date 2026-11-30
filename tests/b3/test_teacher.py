import uuid

import pytest
from django.utils import timezone

from core.models import CheckAttempt, CheckQuestion, Problem, ReviewLog, User

T: dict = {}  # 由 _login 填入 teacher-1 的真實登入 cookie


def _cookie(login_id):
    from accounts import services

    token = services._create_session(User.objects.get(login_id=login_id))
    return {"HTTP_COOKIE": f"{services.COOKIE_NAME}={token}"}


@pytest.fixture(autouse=True)
def _login(request):
    T.clear()
    if "seeded_db" in request.fixturenames:
        request.getfixturevalue("seeded_db")
        T.update(_cookie("teacher-1"))


def _problem(text):
    return Problem.objects.get(question_text__contains=text)


def _attempt(problem, result="PENDING_REVIEW", assist="INDEPENDENT"):
    cq = CheckQuestion.objects.create(
        problem=problem, question_text="同類題", correct_answer="2", source="mock", unit=problem.unit
    )
    return CheckAttempt.objects.create(
        problem=problem, check_question=cq, submission_id=uuid.uuid4(), payload_hash="x",
        student_answer="2", student_reasoning="我用數線往右走", answer_correct=True,
        ai_verdict="UNCLEAR", ai_feedback="看不出推理", result=result, assist_level=assist, basis="test",
    )


def test_must11_forbidden_other_class(seeded_db, client):
    sc = User.objects.get(login_id="student-c")
    assert client.get("/api/teacher/classes/class-7b/summary", **T).status_code == 403
    r = client.get(f"/api/teacher/students/{sc.id}/parent-summary.pdf", **T)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "FORBIDDEN"


def test_requires_login_and_role(seeded_db, client):
    assert client.get("/api/teacher/classes").status_code == 401
    assert client.get("/api/teacher/classes", **_cookie("student-a")).status_code == 403


def test_classes_only_authorized(seeded_db, client):
    ids = [c["id"] for c in client.get("/api/teacher/classes", **T).json()["classes"]]
    assert ids == ["class-7a"]


def test_summary_sign_rule_is_2(seeded_db, client):
    d = client.get("/api/teacher/classes/class-7a/summary", **T).json()
    assert {t["tagId"]: t["count"] for t in d["tagCounts"]}["SIGN_RULE"] == 2
    assert d["problemCount"] == 5
    assert d["isDemoData"] is True
    assert d["repeatedErrors"][0]["tagId"] == "SIGN_RULE" and d["repeatedErrors"][0]["count"] == 2
    assert d["topTagsThisWeek"][0] == {"tagId": "SIGN_RULE", "count": 2}
    assert len(d["topTagsThisWeek"]) <= 3
    assert "錯誤率" not in str(d)


def test_self_marked_without_pass(seeded_db, client):
    p1, p2 = _problem("−3 ＋ 5"), _problem("−6 ＋ 2")
    now = timezone.now()
    Problem.objects.filter(id__in=[p1.id, p2.id]).update(self_understood_at=now)
    _attempt(p2, result="PASSED")
    d = client.get("/api/teacher/classes/class-7a/summary", **T).json()
    assert [s["problemId"] for s in d["selfMarkedWithoutPass"]] == [p1.id]


def test_assist_results_and_pending_count(seeded_db, client):
    _attempt(_problem("−3 ＋ 5"), "PENDING_REVIEW", "AFTER_HINT")
    _attempt(_problem("−6 ＋ 2"), "FAILED", "INDEPENDENT")
    d = client.get("/api/teacher/classes/class-7a/summary", **T).json()
    assert d["pendingReviewCount"] == 1
    assert {"assistLevel": "AFTER_HINT", "result": "PENDING_REVIEW", "count": 1} in d["resultsByAssist"]


def test_review_attempt_logs_and_keeps_history(seeded_db, client):
    p = _problem("−3 ＋ 5")
    a = _attempt(p)
    pend = client.get("/api/teacher/reviews/pending", **T).json()
    item = [x for x in pend["attempts"] if x["attemptId"] == a.id][0]
    assert item["studentReasoning"] and item["aiFeedback"]
    r = client.post(
        "/api/teacher/reviews",
        {"target": "attempt", "id": a.id, "field": "result", "value": "PASSED", "note": "說明合理"},
        content_type="application/json", **T,
    )
    assert r.status_code == 200
    a.refresh_from_db(); p.refresh_from_db()
    assert a.result == "PASSED" and p.status == "PASSED_ONCE"
    log = ReviewLog.objects.get()
    assert (log.before, log.after, log.field) == ("PENDING_REVIEW", "PASSED", "result")
    assert CheckAttempt.objects.filter(id=a.id).exists()  # 原檢核紀錄仍在
    # 再次覆核同一筆 → CONFLICT
    r2 = client.post(
        "/api/teacher/reviews", {"target": "attempt", "id": a.id, "field": "result", "value": "FAILED"},
        content_type="application/json", **T,
    )
    assert r2.status_code == 409 and ReviewLog.objects.count() == 1


def test_review_rejects_other_class_and_bad_values(seeded_db, client):
    pc = _problem("(−2) × (−4)")
    body = {"target": "problem", "id": pc.id, "field": "unitId", "value": "7A-1-1"}
    assert client.post("/api/teacher/reviews", body, content_type="application/json", **T).status_code == 403
    pa = _problem("−3 ＋ 5")
    bad = {"target": "problem", "id": pa.id, "field": "tagIds", "value": ["NOPE"]}
    assert client.post("/api/teacher/reviews", bad, content_type="application/json", **T).status_code == 400
    pa.refresh_from_db()
    assert pa.tag_ids == ["SIGN_RULE"] and ReviewLog.objects.count() == 0


def test_review_problem_unit_and_tags(seeded_db, client):
    p = _problem("|−5|")
    for field, value in (("unitId", "7A-1-2"), ("tagIds", ["ABS_VALUE"])):
        r = client.post(
            "/api/teacher/reviews", {"target": "problem", "id": p.id, "field": field, "value": value},
            content_type="application/json", **T,
        )
        assert r.status_code == 200
    p.refresh_from_db()
    assert p.unit_id == "7A-1-2" and p.tag_ids == ["ABS_VALUE"]
    assert ReviewLog.objects.count() == 2


def test_parent_pdf_opens(seeded_db, client):
    sa = User.objects.get(login_id="student-a")
    _attempt(_problem("−3 ＋ 5"), "FAILED", "AFTER_HINT")
    r = client.get(f"/api/teacher/students/{sa.id}/parent-summary.pdf", **T)
    assert r.status_code == 200 and r["Content-Type"] == "application/pdf"
    assert r.content.startswith(b"%PDF")
    assert b"MSung-Light" in r.content


def test_pages(seeded_db, client):
    r = client.get("/teacher", **T)
    assert r.status_code == 200 and "國一 A 班".encode() in r.content
    assert "國一 B 班".encode() not in r.content
    r = client.get("/teacher/classes/class-7a/panel", **T)
    assert r.status_code == 200 and "展示資料".encode() in r.content
    assert "錯誤率".encode() not in r.content and "成績提升".encode() not in r.content
    assert client.get("/teacher/classes/class-7b/panel", **T).status_code == 403


def test_teacher_home_redirects_to_login_when_not_teacher(seeded_db, client):
    assert client.get("/teacher").url == "/login?as=teacher"
    assert client.get("/teacher", **_cookie("student-a")).url == "/login?as=teacher"


def test_review_unit_of_problem_without_unit(seeded_db, client):
    """學生自己新增的題目一開始沒有單元；老師指定單元不能出錯（曾因 before=NULL 500）。"""
    sa = User.objects.get(login_id="student-a")
    p = Problem.objects.create(student=sa, question_text="（題目在附件中）", tag_version="v0.1-draft")
    r = client.post("/api/teacher/reviews", data={"target": "problem", "id": p.id, "field": "unitId",
                                                  "value": "7A-1-2"}, content_type="application/json", **T)
    assert r.status_code == 200, r.content
    assert r.json()["before"] is None and r.json()["after"] == "7A-1-2"
    p.refresh_from_db()
    assert p.unit_id == "7A-1-2"

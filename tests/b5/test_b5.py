import json
import threading
import uuid

import pytest

from checks.answer import normalize_answer
from checks.services import decide_result
from core.models import AssistEvent, CheckAttempt, Problem, SelfMarkLog, User


def submit(c, cq, answer="3", reasoning="異號相減再取大的符號", sid=None):
    return c.post("/api/check-attempts", data=json.dumps({
        "submissionId": str(sid or uuid.uuid4()), "checkQuestionId": cq.id,
        "answer": answer, "reasoning": reasoning}), content_type="application/json")


# ---- D4 判定表六列 ----
@pytest.mark.parametrize("correct,verdict,expected", [
    (True, "SOUND", "PASSED"),
    (True, "FLAWED", "PENDING_REVIEW"),
    (True, "UNCLEAR", "PENDING_REVIEW"),
    (True, "AI_ERROR", "PENDING_REVIEW"),
    (False, "SOUND", "FAILED"),
    (None, "SOUND", "UNDETERMINED"),
])
def test_d4_table(correct, verdict, expected):
    assert decide_result(correct, verdict) == expected


def test_normalize():
    assert normalize_answer("10/4") == "5/2"
    assert normalize_answer("-6/3") == "-2"
    assert normalize_answer("-0") == "0"
    with pytest.raises(ValueError):
        normalize_answer("3/0")


def test_check_question_no_answer_leak(cq, client_as, fake_ai):
    res = client_as("student-a").post(f"/api/problems/{cq.problem.id}/check-question")
    assert res.status_code == 200
    raw = res.content.decode()
    assert "correctAnswer" not in raw and "wrongAnswers" not in raw and "SIGN_RULE" not in raw
    assert set(res.json()) == {"checkQuestionId", "questionText", "mode"}


def test_check_question_ai_fail(cq, client_as, monkeypatch):
    class Bad:
        def generate_check_question(self, **k):
            from core.schemas.ai import AiUnavailableError
            raise AiUnavailableError("TIMEOUT", "x")

    monkeypatch.setattr("checks.services.get_ai", lambda: Bad())
    res = client_as("student-a").post(f"/api/problems/{cq.problem.id}/check-question")
    assert res.status_code == 503 and res.json()["error"]["code"] == "AI_UNAVAILABLE"


def test_pass_fail_pending(cq, client_as, fake_ai):
    c = client_as("student-a")
    r = submit(c, cq).json()
    assert r["result"] == "PASSED" and r["saveStatus"] == "SAVED" and r["duplicated"] is False
    cq.problem.refresh_from_db()
    assert cq.problem.status == "PASSED_ONCE"
    r = submit(c, cq, answer="-11").json()
    assert r["result"] == "FAILED" and r["matchedWrongTag"] == "SIGN_RULE"
    cq.problem.refresh_from_db()
    assert cq.problem.status == "PASSED_ONCE"  # 不降級
    fake_ai.verdict = "UNCLEAR"
    assert submit(c, cq, answer="6/2").json()["result"] == "PENDING_REVIEW"
    cq.problem.refresh_from_db()
    assert cq.problem.status == "PASSED_ONCE"  # 待覆核也不降級已通過


def test_ai_failure_gives_pending(cq, client_as, fake_ai):
    fake_ai.fail = True
    r = submit(client_as("student-a"), cq).json()
    assert r["result"] == "PENDING_REVIEW"
    a = CheckAttempt.objects.get()
    assert a.ai_verdict == "AI_ERROR" and "失敗" in a.basis
    cq.problem.refresh_from_db()
    assert cq.problem.status == "PENDING_REVIEW"


def test_assist_level(cq, client_as, fake_ai):
    AssistEvent.objects.create(problem=cq.problem, kind="AFTER_HINT")
    assert submit(client_as("student-a"), cq).json()["assistLevel"] == "AFTER_HINT"
    AssistEvent.objects.create(problem=cq.problem, kind="AFTER_SOLUTION")
    assert submit(client_as("student-a"), cq).json()["assistLevel"] == "AFTER_SOLUTION"


def test_duplicate_and_conflict(cq, client_as, fake_ai):
    c, sid = client_as("student-a"), uuid.uuid4()
    first = submit(c, cq, sid=sid).json()
    again = submit(c, cq, sid=sid).json()
    assert again["duplicated"] is True and again["attemptId"] == first["attemptId"]
    assert CheckAttempt.objects.count() == 1
    assert fake_ai.eval_calls == 1
    assert submit(c, cq, answer="4", sid=sid).status_code == 409


def test_other_student_cannot_submit(cq, client_as, fake_ai):
    assert submit(client_as("student-b"), cq).status_code == 404


def test_lost_response_then_by_submission(cq, client_as, fake_ai):
    c, sid = client_as("student-a"), uuid.uuid4()
    assert c.get(f"/api/check-attempts/by-submission/{sid}").json()["found"] is False
    submit(c, cq, sid=sid)  # 假設回應遺失
    j = c.get(f"/api/check-attempts/by-submission/{sid}").json()
    assert j["found"] and j["attempt"]["saveStatus"] == "SAVED"
    assert client_as("student-b").get(f"/api/check-attempts/by-submission/{sid}").json()["found"] is False


@pytest.mark.django_db(transaction=True)
def _student_client(client_cls):
    from accounts import services
    from core.models import User

    c = client_cls()
    c.cookies[services.COOKIE_NAME] = services._create_session(User.objects.get(login_id="student-a"))
    return c


def test_concurrent_same_submission(cq_t, fake_ai):
    from django.db import connection
    from django.test import Client

    sid, out = uuid.uuid4(), []

    def run():
        try:
            out.append(submit(_student_client(Client), cq_t, sid=sid).json())
        except Exception as e:  # noqa: BLE001
            out.append({"exc": repr(e)})
        finally:
            connection.close()

    ts = [threading.Thread(target=run) for _ in range(2)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    failed = [o for o in out if "attemptId" not in o]
    if connection.vendor == "postgresql":
        assert not failed, out  # PostgreSQL：兩個請求都必須成功（一個新建、一個 duplicated）
    else:
        # T10：SQLite 以整庫鎖處理並發，可能有一方回錯誤；用戶端依規則以同 submissionId 重送
        for _ in failed:
            r = submit(_student_client(Client), cq_t, sid=sid).json()
            assert "attemptId" in r
    assert CheckAttempt.objects.count() == 1


def test_save_failure_returns_500(cq, client_as, fake_ai, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("db down")

    monkeypatch.setattr(CheckAttempt.objects, "create", boom)
    res = submit(client_as("student-a"), cq)
    assert res.status_code == 500
    assert "SAVED" not in res.content.decode() and "attemptId" not in res.content.decode()
    assert CheckAttempt.objects.count() == 0


def test_invalid_input_rejected(cq, client_as, fake_ai):
    assert submit(client_as("student-a"), cq, answer="3/0").status_code == 400
    assert submit(client_as("student-a"), cq, reasoning="好").status_code == 400


def test_persist_after_reload(cq, client_as, fake_ai):
    r = submit(client_as("student-a"), cq).json()
    assert CheckAttempt.objects.get(id=r["attemptId"]).result == "PASSED"
    items = client_as("student-a").get("/api/problems").json()
    assert next(i for i in items if i["id"] == cq.problem.id)["lastResult"] == "PASSED"


def test_problem_list_only_own_and_undetermined(seeded_db, client_as):
    items = client_as("student-b").get("/api/problems").json()
    assert len(items) == 2
    abs_item = next(i for i in items if "|" in i["questionText"])
    assert abs_item["tagIds"] == []  # 前端顯示「錯因待判定」
    assert client_as("student-b").get("/api/problems?unitId=7A-1-2").json()[0]["unitId"] == "7A-1-2"
    assert len(client_as("student-a").get("/api/problems?tagId=SIGN_RULE").json()) == 2


def test_create_problem(seeded_db, client_as):
    res = client_as("student-a").post("/api/problems", data=json.dumps({"questionText": "計算 1+1"}),
                                      content_type="application/json")
    assert res.status_code == 201 and res.json()["tagIds"] == []
    r = client_as("teacher-1").post("/api/problems", data="{}", content_type="application/json")
    assert r.status_code == 403


def test_self_mark(seeded_db, client_as):
    a = User.objects.get(login_id="student-a")
    p = Problem.objects.filter(student=a).first()
    c = client_as("student-a")

    def post(v, client=c):
        return client.post(f"/api/problems/{p.id}/understood", data=json.dumps({"understood": v}),
                           content_type="application/json")

    assert post(True).json()["selfUnderstood"] is True
    assert post(False).json()["selfUnderstood"] is False
    assert [x.action for x in SelfMarkLog.objects.order_by("created_at")] == ["MARK", "UNMARK"]
    p.refresh_from_db()
    assert p.status == "OPEN"
    assert post(True, client_as("student-b")).status_code == 403
    assert SelfMarkLog.objects.count() == 2


def test_history(cq, client_as, fake_ai):
    submit(client_as("student-a"), cq)
    items = client_as("student-a").get("/api/me/history").json()
    assert sum(i["count"] for i in items) >= 3
    assert all(len(i["problemIds"]) <= 5 for i in items)
    from checks.history import summary_text

    a = User.objects.get(login_id="student-a")
    assert "錯題" in summary_text(a.id)

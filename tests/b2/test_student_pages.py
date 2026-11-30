"""B2 測試：頁面可渲染、假 API 回應符合 core/schemas、答案不外洩、不重複提交（以假 API 計數）。
JS 行為（逾時重試、灰階、375px）尚未自動化 → 見 tests/b2/MANUAL_TEST.md。
"""
import json
import uuid

import pytest
from django.test import Client, RequestFactory

from core.schemas.api import (
    ChatRes,
    CheckQuestionRes,
    HistoryItem,
    ProblemSummary,
    SubmissionStatusRes,
    SubmitAttemptRes,
    VideoRecommendation,
)
from student import fake_api as fa


@pytest.fixture(autouse=True)
def _reset():
    fa.reset_state()


def call(view, method="GET", body=None, path="/x", **kw):
    rf = RequestFactory()
    data = json.dumps(body) if body is not None else ""
    req = getattr(rf, method.lower())(path, data=data, content_type="application/json") if method != "GET" else rf.get(path)
    return view(req, **kw)


def j(resp):
    return json.loads(resp.content)


@pytest.mark.parametrize("url", ["/student/problems", "/student/problems/new", "/student/problems/p1", "/student/history"])
def test_pages_render(url):
    r = Client().get(url)
    assert r.status_code == 200
    assert b"b2-config" in r.content and "展示資料".encode() in r.content


def test_pages_have_no_secrets_or_answers():
    html = Client().get("/student/problems/p1").content.decode()
    for bad in ("MAIAGENT", "api_key", "chatbot", "Api-Key"):
        assert bad.lower() not in html.lower()


def test_detail_has_required_controls():
    html = Client().get("/student/problems/p1").content.decode()
    for s in ("給我提示", "看詳解", "追問", "出一題同類題", "看不懂題目", "數線方向", "用一句話說明你的想法"):
        assert s in html


def test_list_and_understood_schema():
    items = j(call(fa.problems))
    assert [ProblemSummary(**i) for i in items]
    r = j(call(fa.understood, "POST", {"understood": True}, pid="p1"))
    assert ProblemSummary(**r).selfUnderstood is True
    items = j(call(fa.problems))  # 重新整理後仍在列表且為已理解
    assert len(items) == 2 and [i for i in items if i["id"] == "p1"][0]["selfUnderstood"] is True
    r = j(call(fa.understood, "POST", {"understood": False}, pid="p1"))
    assert r["selfUnderstood"] is False and r["selfUnderstoodAt"] is None


def test_chat_and_check_question_schema_no_answer_leak():
    assert ChatRes(**j(call(fa.chat, "POST", {"message": "x", "action": "HINT"}, pid="p1"))).mode == "mock"
    resp = call(fa.check_question, "POST", {}, pid="p1")
    assert CheckQuestionRes(**j(resp))
    assert set(j(resp)) == {"checkQuestionId", "questionText", "mode"}  # 沒有任何答案欄位


def _attempt(cqid, sid, ans="2"):
    return call(fa.check_attempts, "POST", {"submissionId": sid, "checkQuestionId": cqid, "answer": ans,
                                            "reasoning": "往右走五格就到了"})


def test_attempt_pass_fail_and_rejects_bad_format():
    cq = j(call(fa.check_question, "POST", {}, pid="p1"))["checkQuestionId"]
    ok = SubmitAttemptRes(**j(_attempt(cq, str(uuid.uuid4()))))
    assert ok.result == "PASSED" and ok.saveStatus == "SAVED"
    bad = SubmitAttemptRes(**j(_attempt(cq, str(uuid.uuid4()), "-8")))
    assert bad.result == "FAILED" and bad.matchedWrongTag == "SIGN_RULE"
    for ans in ("abc", "1.5"):
        r = _attempt(cq, str(uuid.uuid4()), ans)
        assert r.status_code == 400 and j(r)["error"]["code"] == "VALIDATION"


def test_duplicate_submission_saves_once_and_status_lookup():
    cq = j(call(fa.check_question, "POST", {}, pid="p1"))["checkQuestionId"]
    sid = str(uuid.uuid4())
    # 模擬逾時：資料已保存，但回應 504
    rf = RequestFactory()
    req = rf.post("/x?fakeTimeout=1", data=json.dumps({"submissionId": sid, "checkQuestionId": cq, "answer": "2",
                                                       "reasoning": "往右走五格就到了"}), content_type="application/json")
    assert fa.check_attempts(req).status_code == 504
    # 先查狀態：找得到 → 不需重送
    st = SubmissionStatusRes(**j(call(fa.by_submission, sid=uuid.UUID(sid))))
    assert st.found and st.attempt.saveStatus == "SAVED"
    posts_before = fa.STATE["post_count"]
    # 若仍重送（同一個 id）：回既有紀錄，不新增
    r = SubmitAttemptRes(**j(_attempt(cq, sid)))
    assert r.duplicated is True
    assert fa.STATE["saved_count"] == 1 and fa.STATE["post_count"] == posts_before + 1
    # 沒保存過的 id 查不到
    assert SubmissionStatusRes(**j(call(fa.by_submission, sid=uuid.uuid4()))).found is False


def test_history_and_videos_schema():
    assert [HistoryItem(**i) for i in j(call(fa.history))]
    assert [VideoRecommendation(**i) for i in j(call(fa.videos))]


def test_fake_api_off_by_default(monkeypatch):
    monkeypatch.delenv("B2_FAKE_API", raising=False)
    assert fa.fake_api_enabled() is False
    assert Client().get("/fake-api/problems").status_code == 404

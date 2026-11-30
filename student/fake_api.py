"""B2 假 API：後端未完成時給前端用。回應格式用 core.schemas.api 驗證。整合時主幹移除。

只在 DEBUG 且環境變數 B2_FAKE_API=1 時掛在 /fake-api/...。資料存在記憶體（重啟即清空），全為虛構展示資料。
測試鉤子：POST /fake-api/check-attempts?fakeTimeout=1 → 資料已保存，但第一次回應模擬逾時（504）。
STATE["post_count"] 計算 POST 次數、STATE["saved_count"] 計算實際保存筆數，用來驗證「不重複提交」。
"""
import json
import os
import uuid
from datetime import UTC, datetime

from django.conf import settings
from django.http import JsonResponse
from django.urls import path
from django.views.decorators.csrf import csrf_protect
from pydantic import ValidationError

from core.api_error import json_error
from core.schemas.api import (
    ChatReq,
    ChatRes,
    CheckQuestionRes,
    CreateProblemReq,
    HistoryItem,
    ProblemSummary,
    SelfMarkReq,
    SubmissionStatusRes,
    SubmitAttemptReq,
    SubmitAttemptRes,
    VideoRecommendation,
)


def fake_api_enabled() -> bool:
    return bool(settings.DEBUG) and os.environ.get("B2_FAKE_API") == "1"


def _now() -> str:
    return datetime.now(UTC).isoformat()


# 假題庫：答案只存在這個後端字典，不會出現在任何回應
_ANSWER = "2"
_WRONG = {"-8": "SIGN_RULE", "-2": "NUMBER_LINE_DIR"}
STATE: dict = {}


def reset_state():
    STATE.clear()
    STATE.update(problems={}, attempts={}, check_questions={}, post_count=0, saved_count=0, timeout_used=False)
    for i, (txt, tags) in enumerate([("計算 $-3 + 5$ 的值。", ["SIGN_RULE"]), ("計算 $-7 - (-2)$ 的值。", [])], start=1):
        pid = f"p{i}"
        STATE["problems"][pid] = {
            "id": pid, "questionText": txt, "unitId": "u1", "unitTitle": "整數的加減（展示）",
            "tagIds": tags, "status": "OPEN", "lastResult": None,
            "createdAt": _now(), "selfUnderstood": False, "selfUnderstoodAt": None,
        }


reset_state()


def _body(request):
    try:
        return json.loads(request.body or b"{}")
    except ValueError:
        return None


def _bad(e):
    errs = e.errors()
    msg = str(errs[0].get("msg", "輸入格式錯誤")).removeprefix("Value error, ") if errs else "輸入格式錯誤"
    return json_error("VALIDATION", msg)


def _validate(model, request):
    try:
        return model.model_validate(_body(request)), None
    except ValidationError as e:
        return None, _bad(e)


def problems(request):
    if request.method == "POST":
        req, err = _validate(CreateProblemReq, request)
        if err:
            return err
        pid = f"p{len(STATE['problems']) + 1}"
        p = ProblemSummary(
            id=pid, questionText=req.confirmedOcrText or req.questionText, unitId=None, unitTitle=None,
            tagIds=[], status="OPEN", lastResult=None, createdAt=_now(), selfUnderstood=False, selfUnderstoodAt=None,
        ).model_dump()
        STATE["problems"][pid] = p
        return JsonResponse(p, status=201)
    items = list(STATE["problems"].values())
    for key in ("unitId", "status"):
        v = request.GET.get(key)
        if v:
            items = [x for x in items if x[key] == v]
    tag = request.GET.get("tagId")
    if tag:
        items = [x for x in items if tag in x["tagIds"]]
    return JsonResponse([ProblemSummary(**x).model_dump() for x in items], safe=False)


def understood(request, pid):
    p = STATE["problems"].get(pid)
    if p is None:
        return json_error("NOT_FOUND", "找不到資料")
    req, err = _validate(SelfMarkReq, request)
    if err:
        return err
    p["selfUnderstood"] = req.understood
    p["selfUnderstoodAt"] = _now() if req.understood else None
    return JsonResponse(ProblemSummary(**p).model_dump())


def chat(request, pid):
    if pid not in STATE["problems"]:
        return json_error("NOT_FOUND", "找不到資料")
    req, err = _validate(ChatReq, request)
    if err:
        return err
    texts = {
        "HINT": "先想想：加上正數，在數線上要往哪個方向走？（模擬提示，不含答案）",
        "SOLUTION": "從 $-3$ 出發，往右走 5 格。（模擬詳解）",
    }
    html = "<p>" + texts.get(req.action, "這是模擬回覆，請說說你卡在哪一步。") + "</p>"
    return JsonResponse(ChatRes(html=html, citations=[], mode="mock").model_dump())


def check_question(request, pid):
    if pid not in STATE["problems"]:
        return json_error("NOT_FOUND", "找不到資料")
    cqid = uuid.uuid4().hex
    STATE["check_questions"][cqid] = {"problemId": pid}  # 答案固定在後端常數 _ANSWER，不放進任何回應
    res = CheckQuestionRes(checkQuestionId=cqid, questionText="計算 $-4 + 6$ 的值。（模擬同類題）", mode="mock")
    return JsonResponse(res.model_dump())


def check_attempts(request):
    req, err = _validate(SubmitAttemptReq, request)
    if err:
        return err
    STATE["post_count"] += 1
    sid = str(req.submissionId)
    existing = STATE["attempts"].get(sid)
    if existing:
        return JsonResponse(SubmitAttemptRes(**{**existing, "duplicated": True}).model_dump())
    cq = STATE["check_questions"].get(req.checkQuestionId)
    if cq is None:
        return json_error("NOT_FOUND", "找不到題目")
    ok = req.answer == _ANSWER
    tag = None if ok else _WRONG.get(req.answer)
    a = {
        "attemptId": uuid.uuid4().hex, "submissionId": sid,
        "result": "PASSED" if ok else "FAILED", "assistLevel": "INDEPENDENT",
        "feedback": "答對了，想法也合理。（模擬）" if ok else "答案不對，再想想。（模擬）",
        "matchedWrongTag": tag, "saveStatus": "SAVED", "duplicated": False,
    }
    STATE["attempts"][sid] = a
    STATE["saved_count"] += 1
    pr = STATE["problems"].get(cq["problemId"])
    if pr:
        pr["lastResult"] = a["result"]
        if ok:
            pr["status"] = "PASSED_ONCE"
    if request.GET.get("fakeTimeout") == "1" and not STATE["timeout_used"]:
        STATE["timeout_used"] = True  # 只逾時一次：已保存，但客戶端收不到回應
        return JsonResponse({"error": {"code": "INTERNAL", "message": "模擬逾時"}}, status=504)
    return JsonResponse(SubmitAttemptRes(**a).model_dump())


def by_submission(request, sid):
    a = STATE["attempts"].get(str(sid))
    res = SubmissionStatusRes(found=a is not None, attempt=SubmitAttemptRes(**a) if a else None)
    return JsonResponse(res.model_dump())


def history(request):
    item = HistoryItem(unitId="u1", tagId="SIGN_RULE", count=2, lastDate=_now(), lastResult="FAILED",
                       lastAssistLevel="AFTER_HINT", problemIds=["p1"])
    return JsonResponse([item.model_dump()], safe=False)


def videos(request):
    v = VideoRecommendation(unitId="u1", unitTitle="整數的加減（展示）", title="示範影片（展示連結）",
                            url="https://example.com/demo", isDemo=True, reason="同單元有 2 題錯題")
    return JsonResponse([v.model_dump(mode="json")], safe=False)


def fake_urlpatterns():
    P = csrf_protect  # POST 一律檢查 CSRF，與真實 API 行為一致
    return [
        path("fake-api/problems", P(problems)),
        path("fake-api/problems/<str:pid>/understood", P(understood)),
        path("fake-api/problems/<str:pid>/chat", P(chat)),
        path("fake-api/problems/<str:pid>/check-question", P(check_question)),
        path("fake-api/check-attempts", P(check_attempts)),
        path("fake-api/check-attempts/by-submission/<uuid:sid>", by_submission),
        path("fake-api/me/history", history),
        path("fake-api/me/video-recommendations", videos),
    ]

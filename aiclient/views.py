from collections import defaultdict
from datetime import datetime, timedelta
from datetime import time as dtime
from typing import Optional

import markdown
import nh3
from django.conf import settings
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response

from core.auth import auth
from core.auth_api import ApiException
from core.models import AiConversation, AssistEvent, Problem, StudentQuestion, UsageLog
from core.schemas.ai import AiUnavailableError
from core.schemas.api import ChatReq, ChatRes, CitationOut

from . import prompts
from .client import config_problem, get_ai_client, unavailable_message


def render_safe_html(text: str) -> str:
    """Markdown → HTML → nh3 清理。`$...$`（KaTeX）保留為文字。"""
    return nh3.clean(markdown.markdown(text, extensions=["nl2br"]))


def _history_summary(student_id: str) -> str:
    try:
        from checks.history import summary_text  # B5 完成前不存在 → 空字串
    except ImportError:
        return ""
    return summary_text(student_id) or ""


def _today_start():
    now = timezone.localtime()
    return datetime.combine(now.date(), dtime.min, tzinfo=now.tzinfo)


@api_view(["GET"])
def health_ai(request):
    problem = config_problem()
    if problem:
        raise ApiException("AI_UNAVAILABLE", problem)
    if settings.AI_MODE != "mock":
        # 只檢查設定存在；尚未實際連線驗證
        return Response({"ok": True, "mode": "real", "verified": False,
                         "note": f"金鑰已設定（{settings.AI_MODE}），但此檢查不會實際呼叫 AI"})
    return Response({"ok": True, "mode": "mock", "verified": True})


def _problem_files(problem) -> list:
    """題目附件（照片／PDF）的內容，只在新對話第一則訊息送給 AI。"""
    from student.uploads import read_bytes

    return [(a.mime_type, read_bytes(a)) for a in problem.files.order_by("created_at")]


@api_view(["POST"])
def problem_chat(request, problem_id):
    user = auth.require_role(request, ["STUDENT"])
    problem = Problem.objects.filter(id=problem_id).first()
    if problem is None:
        raise ApiException("NOT_FOUND", "找不到這道錯題")
    auth.assert_can_access_student(user, problem.student_id)
    req = ChatReq.model_validate(request.data)

    used = UsageLog.objects.filter(user_id=user.id, created_at__gte=_today_start()).count()
    if used >= settings.AI_DAILY_CALL_LIMIT:
        raise ApiException("RATE_LIMITED", "今天的 AI 使用次數已達上限")

    from .reading import assist_state, solution_unlock_after

    if req.action == "SOLUTION" and not assist_state(problem)["solutionUnlocked"]:
        raise ApiException("VALIDATION", f"先試著拿提示或追問 {solution_unlock_after()} 次，再看詳解喔")

    client = get_ai_client()
    # 查詢條件一定含 student 與 problem（不跨學生共用）
    conv = AiConversation.objects.filter(student_id=user.id, problem_id=problem.id,
                                         mode=getattr(client, "conv_mode", client.mode)).first()
    context = prompts.chat_context(problem.question_text, _history_summary(user.id), problem.description,
                                  has_files=problem.files.exists())
    try:
        reply = client.chat(
            student_id=user.id,
            conversation_id=conv.maiagent_conversation_id if conv else None,
            message=prompts.chat_message(req.action, req.message, req.stuckStep),
            context=context, action=req.action,
            attachments=None if conv else _problem_files(problem))
    except AiUnavailableError as e:
        raise ApiException("AI_UNAVAILABLE", unavailable_message(e, "AI 暫時無法使用，請稍後重試")) from None

    if conv is None:
        conv = AiConversation.objects.create(student_id=user.id, problem_id=problem.id,
                                             mode=getattr(client, "conv_mode", reply.mode))
    if reply.conversation_id and conv.maiagent_conversation_id != reply.conversation_id:
        conv.maiagent_conversation_id = reply.conversation_id
        conv.save(update_fields=["maiagent_conversation_id"])
    # 老師端「學生提問與使用狀況」：只存學生寫的內容（不存 AI 回覆），AI 成功回覆後才記一次
    StudentQuestion.objects.create(student_id=user.id, problem_id=problem.id, action=req.action,
                                   stuck_step=req.stuckStep, message=req.message[:1000])
    if req.action in ("HINT", "SOLUTION"):
        AssistEvent.objects.create(
            problem_id=problem.id, stuck_step=req.stuckStep,
            kind="AFTER_HINT" if req.action == "HINT" else "AFTER_SOLUTION")
    res = ChatRes(html=render_safe_html(reply.text),
                  citations=[CitationOut(title=c.title, ref=c.ref) for c in reply.citations],
                  mode=reply.mode)
    return Response(res.model_dump())


def _parse_date(s: Optional[str], default):
    if not s:
        return default
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except ValueError:
        raise ApiException("VALIDATION", "日期格式需為 YYYY-MM-DD") from None


def usage_summary(date_from: Optional[str], date_to: Optional[str]) -> list[dict]:
    today = timezone.localdate()
    d_from = _parse_date(date_from, today - timedelta(days=29))
    d_to = _parse_date(date_to, today)
    tz = timezone.get_current_timezone()
    start = datetime.combine(d_from, dtime.min, tzinfo=tz)
    end = datetime.combine(d_to + timedelta(days=1), dtime.min, tzinfo=tz)
    groups: dict[tuple, list] = defaultdict(list)
    for r in UsageLog.objects.filter(created_at__gte=start, created_at__lt=end):
        groups[(timezone.localtime(r.created_at).date().isoformat(), r.purpose, r.mode, r.ok)].append(r)

    def total(rows, attr):
        vals = [getattr(r, attr) for r in rows if getattr(r, attr) is not None]
        return sum(vals) if vals else None  # 全部未取得 → None（不填 0）

    out = []
    for (d, purpose, mode, ok), rows in sorted(groups.items(), reverse=True):
        out.append({"date": d, "purpose": purpose, "mode": mode, "ok": ok, "count": len(rows),
                    "inputTokens": total(rows, "input_tokens"), "outputTokens": total(rows, "output_tokens"),
                    "credits": total(rows, "credits_used")})
    return out


@api_view(["GET"])
def admin_usage(request):
    auth.require_role(request, ["ADMIN"])
    return Response({"rows": usage_summary(request.GET.get("from"), request.GET.get("to"))})


def admin_usage_page(request):
    try:
        auth.require_role(request, ["ADMIN"])
    except ApiException as e:
        if e.code == "UNAUTHENTICATED":
            return redirect("/login")
        return HttpResponse("沒有權限", status=403)
    period = request.GET.get("period", "30")
    if period not in USAGE_PERIODS:
        period = "30"
    rows = usage_summary(request.GET.get("from"), request.GET.get("to"))
    failures = UsageLog.objects.filter(ok=False).order_by("-created_at")[:20]
    people = usage_by_person(period)
    return render(request, "aiclient/usage.html", {
        "rows": rows, "failures": failures, "period": period, "periods": USAGE_PERIODS, **people})


USAGE_PERIODS = {"7": "近 7 天", "30": "近 30 天", "all": "全部"}


def usage_by_person(period: str) -> dict:
    """以人為主的用量：學生一列一人；老師、管理者與系統預生成另列；對不到人的照實標示。"""
    qs = UsageLog.objects.select_related("user")
    if period != "all":
        qs = qs.filter(created_at__gte=timezone.now() - timedelta(days=int(period)))
    groups: dict = {}
    for r in qs:
        key = r.user_id or ""
        g = groups.setdefault(key, {"user": r.user, "count": 0, "fail": 0, "inTok": 0, "outTok": 0,
                                    "missing": 0, "last": r.created_at})
        g["count"] += 1
        g["fail"] += 0 if r.ok else 1
        if r.input_tokens is None and r.output_tokens is None:
            g["missing"] += 1
        g["inTok"] += r.input_tokens or 0
        g["outTok"] += r.output_tokens or 0
        g["last"] = max(g["last"], r.created_at)
    students, others = [], []
    for g in groups.values():
        u = g["user"]
        if u is None:
            g["name"], g["kind"] = "對不到使用者（系統預生成或舊紀錄）", "系統"
            others.append(g)
        elif u.role == "STUDENT":
            g["name"], g["login"] = u.display_name, u.login_id
            students.append(g)
        else:
            g["name"], g["login"] = u.display_name, u.login_id
            g["kind"] = "老師" if u.role == "TEACHER" else "管理者"
            others.append(g)
    students.sort(key=lambda g: -(g["inTok"] + g["outTok"]))
    others.sort(key=lambda g: -(g["inTok"] + g["outTok"]))

    def sum_of(lst):
        return {k: sum(g[k] for g in lst) for k in ("count", "fail", "inTok", "outTok")}

    return {"students": students, "others": others,
            "studentTotal": sum_of(students), "allTotal": sum_of(students + others)}

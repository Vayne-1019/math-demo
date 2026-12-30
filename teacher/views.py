"""B3 教師端頁面（templates + HTMX）。資料權限與 API 相同，一律走 core.auth。"""
import functools

from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods
from pydantic import ValidationError

from core.api_error import json_error, to_code_message
from core.auth import auth
from core.auth_api import ApiException
from core.schemas.api import ReviewReq
from core.tags import ERROR_TAGS

from student.curriculum import SCOPES, clean

from . import services
from .api import ROLES

ASSIST = {"INDEPENDENT": "獨立完成", "AFTER_HINT": "提示後", "AFTER_SOLUTION": "看詳解後"}
RESULT = {"PASSED": "通過", "FAILED": "未通過", "UNDETERMINED": "無法判定", "PENDING_REVIEW": "待覆核"}


def _guard(fn):
    @functools.wraps(fn)
    def wrapper(request, *a, **kw):
        try:
            return fn(request, *a, **kw)
        except (ApiException, ValidationError) as e:
            code, msg = to_code_message(e)
            return json_error(code, msg)

    return wrapper


def _unit_groups():
    """單元選單依年級分組：一上 → 「1-2 正負數的加減」（同名單元如「應用問題」才分得出來）。"""
    from student.views import GRADES, _units

    labels = dict(GRADES)
    groups: dict = {}
    for u in _units():
        groups.setdefault(labels.get(u["grade"], "其他"), []).append(u)
    return list(groups.items())


def _panel_context(class_id):
    summary = services.class_summary(class_id)
    students = services.class_students(class_id)
    names = {s.id: s.display_name for s in students}
    labels = services.TAG_LABELS
    mx = max([t["count"] for t in summary["tagCounts"]] or [1])
    pending = services.pending_reviews([s.id for s in students])
    for a in pending["attempts"]:
        a["studentName"] = names.get(a["studentId"], "")
        a["assistLabel"] = ASSIST.get(a["assistLevel"], a["assistLevel"])
    for p in pending["problems"]:
        p["studentName"] = names.get(p["studentId"], "")
    return {
        "classId": class_id,
        "summary": summary,
        "students": students,
        "pending": pending,
        "tag_bars": [
            {"label": labels.get(t["tagId"], t["tagId"]), "count": t["count"], "pct": round(t["count"] * 100 / mx)}
            for t in summary["tagCounts"]
        ],
        "top_week": [
            {"label": labels.get(t["tagId"], t["tagId"]), "count": t["count"]} for t in summary["topTagsThisWeek"]
        ],
        "repeated": [
            {"name": names.get(r["studentId"], r["studentId"]), "label": labels.get(r["tagId"], r["tagId"]),
             "count": r["count"]}
            for r in summary["repeatedErrors"]
        ],
        "assist_rows": [
            {"assist": ASSIST.get(r["assistLevel"]), "result": RESULT.get(r["result"]), "count": r["count"]}
            for r in summary["resultsByAssist"]
        ],
        "self_marked": [
            {"name": names.get(r["studentId"], r["studentId"]), "markedAt": r["markedAt"][:10]}
            for r in summary["selfMarkedWithoutPass"]
        ],
        "unit_groups": _unit_groups(),
        "pending_total": len(pending["attempts"]) + len(pending["problems"]),
        "tags": ERROR_TAGS,
        "scope_options": SCOPES,
        "unset_students": [s for s in students if not clean(s.scopes)],
    }


def teacher_home(request):
    # 整頁：未登入或不是老師 → 導回登入頁（不要顯示 JSON 錯誤）
    try:
        user = auth.require_role(request, ROLES)
    except ApiException:
        return redirect("/login?as=teacher")
    return render(request, "teacher/home.html", {"classes": services.list_classes(user.id, user.role == "ADMIN")})


@_guard
def class_panel(request, class_id):
    user = auth.require_role(request, ROLES)
    auth.assert_can_access_class(user, class_id)
    return render(request, "teacher/_panel.html", _panel_context(class_id))


@_guard
def class_usage(request, class_id):
    """學生提問與使用狀況（HTMX 片段）。後端檢查：老師只能看自己被授權的班級。"""
    user = auth.require_role(request, ROLES)
    classes = services.list_classes(user.id, user.role == "ADMIN")
    if class_id == "all":  # 「全部年級」：老師自己被授權的所有班級
        seen, students = set(), []
        for c in classes:
            for s in services.class_students(c["id"]):
                if s.id not in seen:
                    seen.add(s.id)
                    students.append(s)
    else:
        auth.assert_can_access_class(user, class_id)
        students = list(services.class_students(class_id))
    period = request.GET.get("period", "week")
    if period not in services.PERIODS:
        period = "week"
    ctx = services.class_usage(students, period)
    grade = {}
    for c in classes:
        for s in services.class_students(c["id"]):
            grade.setdefault(s.id, c["name"].replace("（展示）", ""))
    for r in ctx["rows"]:
        r["grade"] = grade.get(r["id"], "")
    return render(request, "teacher/_usage.html",
                  {**ctx, "classId": class_id, "periods": services.PERIODS, "classes": classes})


def teacher_costs(request):
    """AI 費用報表（整頁）：每位學生某個月的估計花費；?format=csv 下載明細。只看得到自己被授權班級的學生。"""
    import csv

    from django.http import HttpResponse

    from .costs import cost_report

    try:
        user = auth.require_role(request, ROLES)
    except ApiException:
        return redirect("/login?as=teacher")
    seen, students = set(), []
    for c in services.list_classes(user.id, user.role == "ADMIN"):
        for s in services.class_students(c["id"]):
            if s.id not in seen:
                seen.add(s.id)
                students.append(s)
    ctx = cost_report(students, request.GET.get("month"))
    if request.GET.get("format") != "csv":
        return render(request, "teacher/costs.html", ctx)
    resp = HttpResponse(content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = 'attachment; filename="ai-cost-%s.csv"' % ctx["month"]
    resp.write("\ufeff")  # 讓 Excel 正確顯示中文
    w = csv.writer(resp)
    w.writerow(["學生", "時間", "用途", "模型", "讀入token", "寫出token", "新台幣", "計算方式"])
    for d in ctx["details"]:
        w.writerow([d["name"], d["at"].strftime("%Y-%m-%d %H:%M"), d["purpose"], d["model"],
                    "" if d["inTok"] is None else d["inTok"], "" if d["outTok"] is None else d["outTok"],
                    "%.2f" % d["twd"], "實算" if d["exact"] else "估算"])
    w.writerow([])
    for r in ctx["rows"]:
        w.writerow([r["name"], "", "合計", "", "", "", "%.2f" % r["twd"], "%d 次" % r["calls"]])
    return resp


@_guard
@require_http_methods(["POST"])
def review_submit(request):
    """表單送出覆核；成功後回傳更新後的班級面板。"""
    user = auth.require_role(request, ROLES)
    class_id = request.POST.get("classId", "")
    auth.assert_can_access_class(user, class_id)
    field = request.POST.get("field", "")
    value = request.POST.getlist("value") if field == "tagIds" else (request.POST.get("value") or None)
    req = ReviewReq.model_validate({
        "target": request.POST.get("target"), "id": request.POST.get("id"), "field": field,
        "value": value, "note": request.POST.get("note") or None,
    })
    services.apply_review(user.id, req, lambda sid: auth.assert_can_access_student(user, sid))
    return render(request, "teacher/_panel.html", _panel_context(class_id))


@_guard
@require_http_methods(["POST"])
def set_scopes(request, student_id):
    """老師勾選學生可看範圍（一上～三下、康橋 G7、G8）；全部不勾 = 全部都看得到。成功後回傳班級面板。"""
    from core.models import User

    user = auth.require_role(request, ROLES)
    class_id = request.POST.get("classId", "")
    auth.assert_can_access_class(user, class_id)
    auth.assert_can_access_student(user, student_id)
    if not services.ClassStudent.objects.filter(klass_id=class_id, student_id=student_id).exists():
        raise ApiException("FORBIDDEN", "這位學生不在這個班級")
    raw = request.POST.getlist("scopes")
    value = clean(raw)
    if len(value) != len(set(raw)):
        raise ApiException("VALIDATION", "只能勾一上～三下、康橋 G7、康橋 G8")
    User.objects.filter(id=student_id, role="STUDENT").update(scopes=value)
    return render(request, "teacher/_panel.html", _panel_context(class_id))


def student_chats(request, student_id):
    """某位學生的完整問答紀錄（學生提問＋AI 當時的回覆），依題目分組、依時間排序。只限老師／管理者，且要有權看這位學生。"""
    from core.models import AiConversation, AiMessage, User

    try:
        user = auth.require_role(request, ROLES)
    except ApiException:
        return redirect("/login?as=teacher")
    try:
        auth.assert_can_access_student(user, student_id)
    except ApiException:
        from django.http import HttpResponse

        return HttpResponse("沒有權限看這位學生", status=403)
    student = User.objects.filter(id=student_id, role="STUDENT").first()
    if student is None:
        from django.http import Http404

        raise Http404
    convs = {c.maiagent_conversation_id: c for c in AiConversation.objects.filter(student_id=student_id)
             .exclude(maiagent_conversation_id=None).select_related("problem__unit")}
    groups: dict = {}
    for m in AiMessage.objects.filter(student_id=student_id).order_by("created_at"):
        conv = convs.get(m.thread_key)
        p = conv.problem if conv else None
        g = groups.setdefault(p.id if p else "", {"problem": p, "messages": [], "last": m.created_at})
        g["messages"].append(m)
        g["last"] = m.created_at
    ordered = sorted(groups.values(), key=lambda g: g["last"], reverse=True)
    from core.models import StudentQuestion

    first_saved = AiMessage.objects.filter(student_id=student_id).order_by("created_at").first()
    older = StudentQuestion.objects.filter(student_id=student_id)
    if first_saved:
        older = older.filter(created_at__lt=first_saved.created_at)
    return render(request, "teacher/student_chats.html", {
        "student": student, "groups": ordered, "total": sum(len(g["messages"]) for g in ordered),
        "olderCount": older.count()})

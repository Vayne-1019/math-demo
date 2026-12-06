"""B2 學生端頁面。頁面只是外殼，資料由瀏覽器 JS 呼叫 /api/...（後端在 API 端檢查角色與歸屬）。"""
from django.shortcuts import redirect, render
from django.views.decorators.csrf import ensure_csrf_cookie

from core.auth import auth
from core.auth_api import ApiException
from core.tags import ERROR_TAGS
from videos.services import recommend_for_student

GRADES = [("7A", "一上"), ("7B", "一下"), ("8A", "二上"), ("8B", "二下"), ("9A", "三上"), ("9B", "三下"),
          ("G7", "康橋 G7"), ("G8", "康橋 G8")]


def _units(user=None):
    """單元清單（來源：題庫的章節目錄），給篩選選單用。只放名稱，不含任何題目內容。
    傳入學生時只給老師勾選的範圍（沒勾 = 全部），再加上他已經有錯題的單元（舊錯題的單元名稱才查得到）。"""
    from core.models import Problem, Unit

    from .curriculum import of_user, scope_of_unit

    order = {g: i for i, (g, _) in enumerate(GRADES)}
    us = Unit.objects.all()
    if user is not None:
        mine = of_user(user)
        used = set(Problem.objects.filter(student_id=user.id).exclude(unit_id=None).values_list("unit_id", flat=True))
        us = [u for u in us if scope_of_unit(u.id) in mine or u.id in used]
    us = sorted(us, key=lambda u: (order.get(u.id[:2], 99), [int(x) if x.isdigit() else x for x in u.id[3:].split("-")]))
    return [{"id": u.id, "grade": u.id[:2], "volume": u.volume, "chapter": u.chapter, "section": u.section, "title": u.title} for u in us]


STUCK_STEPS = ["看不懂題目", "不知道用哪個規則", "符號判斷", "數線方向", "計算"]


def _student_or_redirect(request):
    """頁面也在後端檢查角色：未登入或非學生 → 導回登入頁。資料本身仍由 /api 再檢查一次。"""
    try:
        return auth.require_role(request, ["STUDENT"]), None
    except ApiException:
        return None, redirect("/login?as=student")


def _render(request, template, **extra):
    user, resp = _student_or_redirect(request)
    if resp:
        return resp
    # B6 影片推薦卡由伺服器端用 videos/_recommend_card.html 產生
    return render(request, template, _ctx(videos=recommend_for_student(user.id), unit_user=user, **extra))


def _ctx(unit_user=None, **extra):
    return {
        "api_base": "/api",
        "tags": ERROR_TAGS,
        "stuck_steps": STUCK_STEPS,
        # 給瀏覽器 JS 的設定：只放非機密值
        "b2_config": {
            "apiBase": "/api",
            "tagLabels": {t["id"]: t["label"] for t in ERROR_TAGS},
            "units": _units(unit_user),
            "grades": [{"id": g, "label": label} for g, label in GRADES],
            **({"problemId": extra["problem_id"]} if "problem_id" in extra else {}),
        },
        **extra,
    }


@ensure_csrf_cookie
def problems_page(request):
    return _render(request, "student/problems.html")


@ensure_csrf_cookie
def problem_new_page(request):
    return _render(request, "student/problem_new.html")


@ensure_csrf_cookie
def problem_detail_page(request, problem_id):
    return _render(request, "student/problem_detail.html", problem_id=problem_id)


@ensure_csrf_cookie
def history_page(request):
    return _render(request, "student/history.html")

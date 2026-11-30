"""B2 學生端頁面。頁面只是外殼，資料由瀏覽器 JS 呼叫 /api/...（後端在 API 端檢查角色與歸屬）。"""
from django.shortcuts import redirect, render
from django.views.decorators.csrf import ensure_csrf_cookie

from core.auth import auth
from core.auth_api import ApiException
from core.tags import ERROR_TAGS
from videos.services import recommend_for_student

STUCK_STEPS = ["看不懂題目", "不知道用哪個規則", "符號判斷", "數線方向", "計算"]


def _student_or_redirect(request):
    """頁面也在後端檢查角色：未登入或非學生 → 導回登入頁。資料本身仍由 /api 再檢查一次。"""
    try:
        return auth.require_role(request, ["STUDENT"]), None
    except ApiException:
        return None, redirect("/login")


def _render(request, template, **extra):
    user, resp = _student_or_redirect(request)
    if resp:
        return resp
    # B6 影片推薦卡由伺服器端用 videos/_recommend_card.html 產生
    return render(request, template, _ctx(videos=recommend_for_student(user.id), **extra))


def _ctx(**extra):
    return {
        "api_base": "/api",
        "tags": ERROR_TAGS,
        "stuck_steps": STUCK_STEPS,
        # 給瀏覽器 JS 的設定：只放非機密值
        "b2_config": {
            "apiBase": "/api",
            "tagLabels": {t["id"]: t["label"] for t in ERROR_TAGS},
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

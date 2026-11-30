"""B2 學生端頁面。頁面只是外殼，資料由瀏覽器 JS 呼叫 /api/...（後端在 API 端檢查角色與歸屬）。"""
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie

from core.tags import ERROR_TAGS

STUCK_STEPS = ["看不懂題目", "不知道用哪個規則", "符號判斷", "數線方向", "計算"]


def _ctx(**extra):
    return {
        "api_base": "/api",
        "tags": ERROR_TAGS,
        "stuck_steps": STUCK_STEPS,
        # 給瀏覽器 JS 的設定：只放非機密值
        "b2_config": {
            "apiBase": "/api",
            "tagLabels": {t["id"]: t["label"] for t in ERROR_TAGS},
            **{k: v for k, v in extra.items() if k == "problemId"},
        },
        **extra,
    }


@ensure_csrf_cookie
def problems_page(request):
    return render(request, "student/problems.html", _ctx())


@ensure_csrf_cookie
def problem_new_page(request):
    return render(request, "student/problem_new.html", _ctx())


@ensure_csrf_cookie
def problem_detail_page(request, problem_id):
    return render(request, "student/problem_detail.html", _ctx(problem_id=problem_id))


@ensure_csrf_cookie
def history_page(request):
    return render(request, "student/history.html", _ctx())

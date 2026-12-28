from django.conf import settings
from django.http import HttpResponseRedirect
from django.shortcuts import render
from rest_framework.response import Response
from rest_framework.views import APIView

from core.api_error import to_code_message
from core.auth_api import ApiException
from core.schemas.api import LoginReq

from . import services

ROLE_HOME = {"STUDENT": "/student/problems", "TEACHER": "/teacher", "ADMIN": "/admin/usage"}


class LoginView(APIView):
    def post(self, request):
        req = LoginReq.model_validate(request.data)
        user, token = services.login(req.loginId, req.password)
        resp = Response(user.model_dump())
        services.set_session_cookie(resp, token)
        return resp


class LogoutView(APIView):
    def post(self, request):
        services.logout(request)
        resp = Response({"ok": True})
        services.clear_session_cookie(resp)
        return resp


class MeView(APIView):
    def get(self, request):
        return Response(services.auth.require_user(request).model_dump())


ENTRY = {"student": "STUDENT", "teacher": "TEACHER"}


def _entry(request):
    """/login?as=student｜teacher（舊網址、下方按鈕）：只決定下方先展開哪一組展示帳號，不影響登入結果。"""
    as_ = request.GET.get("as") or request.POST.get("as") or ""
    return as_ if as_ in ENTRY else ""


def _demo_groups():
    """下方「我是學生／我是老師」的展示帳號；管理者不放在快速切換（只能帳密登入）。"""
    from core.models import User

    users = list(User.objects.filter(is_demo=True, role__in=ENTRY.values()).order_by("login_id")
                 if settings.SHOW_DEMO_ACCOUNTS else [])
    return [{"key": k, "label": "我是學生" if k == "student" else "我是老師",
             "users": [u for u in users if u.role == role]} for k, role in ENTRY.items()]


def _render_login(request, error="", status=200):
    groups = _demo_groups()
    ctx = {"error": error, "entry": _entry(request), "groups": groups, "heading": "登入",
           "has_demo": any(g["users"] for g in groups)}  # 正式教學站沒有示範帳號：整段「展示」字樣都不顯示
    return render(request, "accounts/login.html", ctx, status=status)


def _home_for(user) -> str:
    """統一登入口：依帳號角色帶到各自首頁（學生／老師／管理者）。"""
    return ROLE_HOME.get(user.role, "/")


def login_page(request):
    """HTML 登入頁。GET 顯示表單；POST（帶 CSRF）驗證後導向各角色首頁。"""
    if request.method == "POST":
        try:
            user, token = services.login(request.POST.get("loginId", ""), request.POST.get("password", ""))
        except ApiException as e:
            code, msg = to_code_message(e)
            return _render_login(request, msg, 429 if code == "RATE_LIMITED" else 401)
        resp = HttpResponseRedirect(_home_for(user))
        services.set_session_cookie(resp, token)
        return resp
    return _render_login(request)


def demo_switch(request):
    """展示用快速切換角色（只限 is_demo 帳號）。"""
    if request.method != "POST":
        return HttpResponseRedirect("/login")
    try:
        user, token = services.login_demo(request.POST.get("loginId", ""))
    except ApiException:
        return _render_login(request, services.LOGIN_FAILED_MESSAGE, 401)
    resp = HttpResponseRedirect(_home_for(user))
    services.set_session_cookie(resp, token)
    return resp


def logout_page(request):
    """HTML 登出（POST＋CSRF）：刪除伺服器端登入紀錄、清 cookie，回首頁。"""
    if request.method != "POST":
        return HttpResponseRedirect("/")
    services.logout(request)
    resp = HttpResponseRedirect("/")
    services.clear_session_cookie(resp)
    return resp

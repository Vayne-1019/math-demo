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


ENTRY = {"student": ("STUDENT", "學生登入"), "teacher": ("TEACHER", "老師登入")}


def _entry(request):
    """入口：/login?as=student｜teacher。沒指定就是一般登入（管理者只能從這裡用帳密登入）。"""
    as_ = request.GET.get("as") or request.POST.get("as") or ""
    return as_ if as_ in ENTRY else ""


def _demo_users(entry: str):
    """快速切換只列該入口的展示帳號；管理者不放在快速切換。"""
    from core.models import User

    if not entry:
        return []
    return list(User.objects.filter(is_demo=True, role=ENTRY[entry][0]).order_by("login_id"))


def _render_login(request, error="", status=200):
    entry = _entry(request)
    ctx = {"error": error, "demo_users": _demo_users(entry), "entry": entry,
           "heading": ENTRY[entry][1] if entry else "登入"}
    return render(request, "accounts/login.html", ctx, status=status)


def _home_for(user, entry: str) -> str:
    """走錯入口（例如學生帳號從老師入口登入）仍讓他登入，帶到自己的首頁並提示。"""
    home = ROLE_HOME.get(user.role, "/")
    if entry and ENTRY[entry][0] != user.role:
        home += ("&" if "?" in home else "?") + "wrong_entry=1"
    return home


def login_page(request):
    """HTML 登入頁。GET 顯示表單；POST（帶 CSRF）驗證後導向各角色首頁。"""
    if request.method == "POST":
        try:
            user, token = services.login(request.POST.get("loginId", ""), request.POST.get("password", ""))
        except ApiException as e:
            code, msg = to_code_message(e)
            return _render_login(request, msg, 429 if code == "RATE_LIMITED" else 401)
        resp = HttpResponseRedirect(_home_for(user, _entry(request)))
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
    resp = HttpResponseRedirect(_home_for(user, _entry(request)))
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

from django.conf import settings
from django.http import HttpResponseNotAllowed, JsonResponse
from django.shortcuts import render

from core.api_error import json_error
from core.auth import auth
from core.auth_api import ApiException
from core.models import Unit, UnitVideo

from . import services


def recommendations(request):
    try:
        user = auth.require_role(request, ["STUDENT"])
        return JsonResponse(services.recommend_for_student(user.id), safe=False)
    except ApiException as e:
        return json_error(e.code, e.message)


def _render(request, **extra):
    ctx = {"videos": UnitVideo.objects.order_by("unit_id", "title"), "units": Unit.objects.order_by("id"), **extra}
    return render(request, "videos/admin_videos.html", ctx)


def _fields(request, create: bool):
    d = {"title": request.POST.get("title", "").strip()[:200],
         "url": services.validate_youtube_url(request.POST.get("url", "")),
         "is_demo": request.POST.get("is_demo") == "on"}
    if not d["title"]:
        raise ApiException("VALIDATION", "標題不可空白")
    if create:
        if not Unit.objects.filter(pk=request.POST.get("unit_id")).exists():
            raise ApiException("VALIDATION", "找不到單元")
        d["unit_id"] = request.POST["unit_id"]
    return d


def admin_videos(request):
    try:
        auth.require_role(request, ["ADMIN"])
        if request.method == "GET":
            return _render(request)
        if request.method != "POST":
            return HttpResponseNotAllowed(["GET", "POST"])
        try:
            UnitVideo.objects.create(**_fields(request, True))
        except ApiException as e:
            return _render(request, errors=[e.message])
        return _render(request, message="已新增")
    except ApiException as e:
        return json_error(e.code, e.message)


def admin_video_update(request, video_id):
    try:
        auth.require_role(request, ["ADMIN"])
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        v = UnitVideo.objects.filter(pk=video_id).first()
        if v is None:
            return json_error("NOT_FOUND", "找不到影片")
        try:
            for k, val in _fields(request, False).items():
                setattr(v, k, val)
            v.save()
        except ApiException as e:
            return _render(request, errors=[e.message])
        return _render(request, message="已儲存")
    except ApiException as e:
        return json_error(e.code, e.message)


def admin_videos_import(request):
    try:
        auth.require_role(request, ["ADMIN"])
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        f = request.FILES.get("file")
        if f is None:
            return _render(request, errors=["請選擇 CSV 檔"])
        try:
            text = f.read().decode("utf-8-sig")
        except UnicodeDecodeError:
            return _render(request, errors=["檔案請用 UTF-8 編碼"])
        res = services.import_csv(text)
        msg = f"已匯入 {res['created']} 筆" if res["created"] else None
        return _render(request, message=msg, errors=res["errors"])
    except ApiException as e:
        return json_error(e.code, e.message)


def landing(request):
    """展示入口頁。路由切換由主幹整合時處理。
    已登入的人不必再看登入框：直接帶到自己的主頁（學生錯題本／老師首頁／管理頁）。"""
    from django.shortcuts import redirect

    from accounts.views import ROLE_HOME

    try:
        user = auth.require_user(request)
    except ApiException:
        user = None
    if user is not None and getattr(user, "role", None) in ROLE_HOME:
        return redirect(ROLE_HOME[user.role])
    return render(request, "videos/landing.html", {"webchat_url": getattr(settings, "WEBCHAT_EMBED_URL", ""), "show_demo_accounts": getattr(settings, "SHOW_DEMO_ACCOUNTS", False)})

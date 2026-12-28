"""B1：實作 core.auth_api.AuthApi（身分、權限、登入權杖）。

權杖流程：登入時產生隨機權杖 → 只把它的 SHA-256 雜湊存進 AuthSession.id → 原始權杖只放在瀏覽器的
HttpOnly cookie。即使資料庫外洩，也無法拿雜湊反推出可用的權杖。
"""
import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.http import HttpRequest, HttpResponse
from django.utils import timezone

from core.auth_api import ApiException
from core.schemas.api import RoleT, SessionUser

COOKIE_NAME = "session_token"
SESSION_HOURS = 8
LOGIN_LIMIT_PER_MINUTE = 5
LOGIN_FAILED_MESSAGE = "帳號或密碼錯誤"  # 帳號不存在與密碼錯誤共用同一句，不洩漏帳號是否存在


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _to_session_user(user) -> SessionUser:
    return SessionUser(id=user.id, displayName=user.display_name, role=user.role, isDemo=user.is_demo)


def _check_rate_limit(login_id: str) -> None:
    """同一 loginId 每分鐘最多 5 次嘗試（不論成功與否、帳號是否存在）。"""
    key = "login-attempt:" + hashlib.sha256(login_id.strip().lower().encode("utf-8")).hexdigest()
    if cache.add(key, 1, timeout=60):
        return
    try:
        count = cache.incr(key)
    except ValueError:  # 剛好過期
        cache.add(key, 1, timeout=60)
        return
    if count > LOGIN_LIMIT_PER_MINUTE:
        raise ApiException("RATE_LIMITED", "嘗試次數過多，請一分鐘後再試")


# 帳號不存在時也做一次同等成本的雜湊比對，避免用回應時間猜帳號
_DUMMY_HASH = None


def _dummy_check(password: str) -> None:
    global _DUMMY_HASH
    from django.contrib.auth.hashers import check_password, make_password

    if _DUMMY_HASH is None:
        _DUMMY_HASH = make_password(secrets.token_urlsafe(8))
    check_password(password, _DUMMY_HASH)


def _demo_blocked(user) -> bool:
    """展示帳號只在展示模式（SHOW_DEMO_ACCOUNTS=true）能用；帳密是公開的，正式站一律停用。"""
    return user.is_demo and not settings.SHOW_DEMO_ACCOUNTS


def _create_session(user) -> str:
    from core.models import AuthSession

    token = secrets.token_urlsafe(32)
    AuthSession.objects.create(
        id=hash_token(token), user=user, expires_at=timezone.now() + timedelta(hours=SESSION_HOURS)
    )
    return token


def login(login_id: str, password: str) -> tuple[SessionUser, str]:
    """驗證帳密，成功回傳 (使用者, 原始權杖)。失敗丟 UNAUTHENTICATED／RATE_LIMITED。"""
    from core.models import User

    _check_rate_limit(login_id)
    user = User.objects.filter(login_id=login_id).first()
    if user is None:
        _dummy_check(password)
        raise ApiException("UNAUTHENTICATED", LOGIN_FAILED_MESSAGE)
    if not user.check_password(password) or _demo_blocked(user):
        raise ApiException("UNAUTHENTICATED", LOGIN_FAILED_MESSAGE)
    return _to_session_user(user), _create_session(user)


def login_demo(login_id: str) -> tuple[SessionUser, str]:
    """展示用快速切換，不需密碼：只在展示模式開放，只限展示學生與老師，管理者不行。"""
    from core.models import User

    user = User.objects.filter(login_id=login_id, is_demo=True).first()
    if user is None or _demo_blocked(user) or user.role not in ("STUDENT", "TEACHER"):
        raise ApiException("UNAUTHENTICATED", LOGIN_FAILED_MESSAGE)
    return _to_session_user(user), _create_session(user)


def set_session_cookie(response: HttpResponse, token: str) -> None:
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=SESSION_HOURS * 3600,
        httponly=True,
        secure=not settings.DEBUG,  # 本機 http 開發（DEBUG）時才關閉
        samesite="Lax",
        path="/",
    )


def clear_session_cookie(response: HttpResponse) -> None:
    response.delete_cookie(COOKIE_NAME, path="/", samesite="Lax")


def logout(request: HttpRequest) -> None:
    from core.models import AuthSession

    token = request.COOKIES.get(COOKIE_NAME)
    if token:
        AuthSession.objects.filter(id=hash_token(token)).delete()


def _shares_class(teacher_id: str, student_id: str) -> bool:
    from core.models import ClassStudent, ClassTeacher

    class_ids = ClassTeacher.objects.filter(teacher_id=teacher_id).values_list("klass_id", flat=True)
    return ClassStudent.objects.filter(klass_id__in=class_ids, student_id=student_id).exists()


class SessionAuth:
    def require_user(self, request: HttpRequest) -> SessionUser:
        from core.models import AuthSession

        token = request.COOKIES.get(COOKIE_NAME)
        if not token:
            raise ApiException("UNAUTHENTICATED", "請先登入")
        digest = hash_token(token)
        sess = AuthSession.objects.select_related("user").filter(id=digest).first()
        if sess is None or not secrets.compare_digest(sess.id, digest):
            raise ApiException("UNAUTHENTICATED", "請先登入")
        if sess.expires_at <= timezone.now():
            sess.delete()
            raise ApiException("UNAUTHENTICATED", "登入已逾時，請重新登入")
        if _demo_blocked(sess.user):  # 關掉展示模式後，之前登入的展示帳號也立刻失效
            sess.delete()
            raise ApiException("UNAUTHENTICATED", "請先登入")
        return _to_session_user(sess.user)

    def require_role(self, request: HttpRequest, roles: list[RoleT]) -> SessionUser:
        user = self.require_user(request)
        if user.role not in roles:
            raise ApiException("FORBIDDEN", "沒有權限")
        return user

    def assert_can_access_student(self, user: SessionUser, student_id: str) -> None:
        if user.role == "ADMIN":
            return
        if user.role == "STUDENT" and secrets.compare_digest(user.id, student_id):
            return
        if user.role == "TEACHER" and _shares_class(user.id, student_id):
            return
        raise ApiException("FORBIDDEN", "沒有權限")

    def assert_can_access_class(self, user: SessionUser, class_id: str) -> None:
        from core.models import ClassTeacher

        if user.role == "ADMIN":
            return
        if user.role == "TEACHER" and ClassTeacher.objects.filter(teacher_id=user.id, klass_id=class_id).exists():
            return
        raise ApiException("FORBIDDEN", "沒有權限")


auth = SessionAuth()

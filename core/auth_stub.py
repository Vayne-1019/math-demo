"""開發用假身分（主幹維護）：從標頭 X-Demo-User 讀 loginId。

只在 pytest 執行中，或 AI_MODE=mock 且 DEBUG=True 時可用；否則一律 UNAUTHENTICATED。
"""
import os

from django.conf import settings
from django.http import HttpRequest

from core.auth_api import ApiException
from core.schemas.api import RoleT, SessionUser


def _stub_allowed() -> bool:
    in_pytest = "PYTEST_CURRENT_TEST" in os.environ
    return in_pytest or (settings.AI_MODE == "mock" and bool(settings.DEBUG))


def _shares_class(teacher_id: str, student_id: str) -> bool:
    from core.models import ClassStudent, ClassTeacher

    class_ids = ClassTeacher.objects.filter(teacher_id=teacher_id).values_list("klass_id", flat=True)
    return ClassStudent.objects.filter(klass_id__in=class_ids, student_id=student_id).exists()


class StubAuth:
    def require_user(self, request: HttpRequest) -> SessionUser:
        from core.models import User

        login_id = request.headers.get("X-Demo-User")
        if not _stub_allowed() or not login_id:
            raise ApiException("UNAUTHENTICATED", "請先登入")
        user = User.objects.filter(login_id=login_id).first()
        if user is None:
            raise ApiException("UNAUTHENTICATED", "請先登入")
        return SessionUser(id=user.id, displayName=user.display_name, role=user.role, isDemo=user.is_demo)

    def require_role(self, request: HttpRequest, roles: list[RoleT]) -> SessionUser:
        user = self.require_user(request)
        if user.role not in roles:
            raise ApiException("FORBIDDEN", "沒有權限")
        return user

    def assert_can_access_student(self, user: SessionUser, student_id: str) -> None:
        if user.role == "ADMIN":
            return
        if user.role == "STUDENT" and user.id == student_id:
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


stub_auth = StubAuth()

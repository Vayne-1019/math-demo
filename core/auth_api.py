"""身分與權限介面（主幹維護）。對應 v2 src/contracts/auth.ts。

B1 在 accounts/services.py 實作 AuthApi；其他分支只依賴這裡的函式簽名，一律這樣匯入：
    from core.auth import auth   # B0 建立的轉接點：B1 完成前指向 core/auth_stub.py
"""
from typing import Protocol

from django.http import HttpRequest

from core.schemas.api import RoleT, SessionUser


class ApiException(Exception):
    """丟出後由 core.api_error 轉成 {"error": {"code", "message"}} 與對應 HTTP 狀態碼。"""

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code
        self.message = message or code


class AuthApi(Protocol):
    def require_user(self, request: HttpRequest) -> SessionUser:
        """未登入丟 ApiException("UNAUTHENTICATED")。"""

    def require_role(self, request: HttpRequest, roles: list[RoleT]) -> SessionUser:
        """角色不符丟 ApiException("FORBIDDEN")。"""

    def assert_can_access_student(self, user: SessionUser, student_id: str) -> None:
        """學生只能存取自己；教師只能存取有共同班級的學生；管理者允許；否則 FORBIDDEN。"""

    def assert_can_access_class(self, user: SessionUser, class_id: str) -> None:
        """教師只能存取授權班級；管理者允許；否則 FORBIDDEN。"""

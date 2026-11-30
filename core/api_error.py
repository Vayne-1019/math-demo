"""統一錯誤格式 {"error": {"code", "message"}}（主幹維護）。"""
from django.http import JsonResponse
from pydantic import ValidationError
from rest_framework import exceptions as drf_exc
from rest_framework.response import Response

from core.auth_api import ApiException
from core.schemas.api import ERROR_HTTP_STATUS


def _body(code: str, message: str) -> dict:
    return {"error": {"code": code, "message": message}}


def to_code_message(exc: Exception) -> tuple[str, str] | None:
    if isinstance(exc, ApiException):
        code = exc.code if exc.code in ERROR_HTTP_STATUS else "INTERNAL"
        return code, exc.message
    if isinstance(exc, ValidationError):
        errors = exc.errors()
        msg = str(errors[0].get("msg", "輸入格式錯誤")) if errors else "輸入格式錯誤"
        return "VALIDATION", msg.removeprefix("Value error, ")
    if isinstance(exc, (drf_exc.NotAuthenticated, drf_exc.AuthenticationFailed)):
        return "UNAUTHENTICATED", "請先登入"
    if isinstance(exc, drf_exc.PermissionDenied):
        return "FORBIDDEN", "沒有權限"
    if isinstance(exc, drf_exc.NotFound):
        return "NOT_FOUND", "找不到資料"
    if isinstance(exc, (drf_exc.ParseError, drf_exc.ValidationError)):
        return "VALIDATION", "輸入格式錯誤"
    if isinstance(exc, drf_exc.Throttled):
        return "RATE_LIMITED", "請稍後再試"
    return None


def json_error(code: str, message: str) -> JsonResponse:
    """非 DRF view 用：直接回統一錯誤格式。"""
    return JsonResponse(_body(code, message), status=ERROR_HTTP_STATUS.get(code, 500))


def exception_handler(exc, context):
    """DRF EXCEPTION_HANDLER。未知例外回 INTERNAL，不外洩內部訊息。"""
    cm = to_code_message(exc)
    code, message = cm if cm else ("INTERNAL", "系統錯誤，請稍後再試")
    return Response(_body(code, message), status=ERROR_HTTP_STATUS[code])

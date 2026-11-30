"""學生上傳題目照片／PDF（主幹整合時新增）。

流程：瀏覽器選檔 → POST /api/uploads（一次一個檔）→ 拿到 attachmentId → 送出問題時帶 attachmentIds。
檔案存在 settings.PRIVATE_UPLOAD_DIR（不公開），只能透過 GET /api/attachments/<id> 讀取，
讀取時後端檢查：本人、同班老師或管理者才看得到。
"""
import mimetypes
import uuid

from django.conf import settings
from django.http import FileResponse
from rest_framework.decorators import api_view, parser_classes
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

from core.auth import auth
from core.auth_api import ApiException
from core.models import Attachment

ALLOWED_PREFIXES = ("image/",)
ALLOWED_TYPES = ("application/pdf",)


def _mime(f) -> str:
    mt = (f.content_type or "").lower()
    if not mt or mt == "application/octet-stream":
        mt = mimetypes.guess_type(f.name)[0] or ""
    return mt


def attachment_out(a: Attachment) -> dict:
    return {"id": a.id, "filename": a.original_name or "附件", "mimeType": a.mime_type,
            "sizeBytes": a.size_bytes, "url": f"/api/attachments/{a.id}"}


@api_view(["POST"])
@parser_classes([MultiPartParser])
def upload(request):
    user = auth.require_role(request, ["STUDENT"])
    f = request.FILES.get("file")
    if f is None:
        raise ApiException("VALIDATION", "沒有收到檔案")
    mt = _mime(f)
    if not (mt.startswith(ALLOWED_PREFIXES) or mt in ALLOWED_TYPES):
        raise ApiException("VALIDATION", "只能上傳照片或 PDF")
    if f.size > settings.UPLOAD_MAX_BYTES:
        raise ApiException("VALIDATION", f"檔案太大（上限 {settings.UPLOAD_MAX_BYTES // 1024 // 1024} MB）")
    folder = settings.PRIVATE_UPLOAD_DIR / user.id
    folder.mkdir(parents=True, exist_ok=True)
    key = f"{user.id}/{uuid.uuid4().hex}"  # 存檔名不用學生原檔名，避免路徑問題
    with open(settings.PRIVATE_UPLOAD_DIR / key, "wb") as out:
        out.writelines(f.chunks())
    a = Attachment.objects.create(owner_id=user.id, storage_key=key, mime_type=mt, size_bytes=f.size,
                                  original_name=f.name[:255])
    return Response(attachment_out(a), status=201)


@api_view(["GET"])
def view_attachment(request, attachment_id):
    user = auth.require_user(request)
    a = Attachment.objects.filter(id=attachment_id).first()
    if a is None:
        raise ApiException("NOT_FOUND", "找不到檔案")
    # 尚未掛到題目前只有本人能看；掛上後依題目的學生判斷（本人／同班老師／管理者）
    auth.assert_can_access_student(user, a.problem.student_id if a.problem_id else a.owner_id)
    path = settings.PRIVATE_UPLOAD_DIR / a.storage_key
    if not path.exists():
        raise ApiException("NOT_FOUND", "檔案已不存在")
    resp = FileResponse(open(path, "rb"), content_type=a.mime_type)  # noqa: SIM115 - FileResponse 傳完會自己關檔
    resp["Content-Disposition"] = "inline"
    resp["X-Content-Type-Options"] = "nosniff"
    return resp

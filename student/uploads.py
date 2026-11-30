"""學生上傳題目照片／PDF（主幹整合時新增）。

流程：瀏覽器選檔 → POST /api/uploads（一次一個檔）→ 拿到 attachmentId → 送出問題時帶 attachmentIds。
檔案內容存在資料庫（Attachment.data），因為 Render 免費版的磁碟重啟就會清空。
照片上傳前先縮到長邊 1600 px 以內、轉成 JPEG（PNG 保留透明時維持 PNG），省空間也省 AI 費用。
只能透過 GET /api/attachments/<id> 讀取，讀取時後端檢查：本人、同班老師或管理者才看得到。
"""
import io
import mimetypes

from django.conf import settings
from django.http import HttpResponse
from PIL import Image, ImageOps, UnidentifiedImageError
from rest_framework.decorators import api_view, parser_classes
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

from core.auth import auth
from core.auth_api import ApiException
from core.models import Attachment

MAX_SIDE = 1600


def _mime(f) -> str:
    mt = (f.content_type or "").lower()
    if not mt or mt == "application/octet-stream":
        mt = mimetypes.guess_type(f.name)[0] or ""
    return mt


def shrink_image(raw: bytes) -> tuple[bytes, str]:
    """縮到長邊 MAX_SIDE 以內並修正手機照片方向。回傳（內容, MIME）。"""
    try:
        img = Image.open(io.BytesIO(raw))
        img = ImageOps.exif_transpose(img)
    except (UnidentifiedImageError, OSError):
        raise ApiException("VALIDATION", "這個檔案不是可讀取的照片") from None
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    has_alpha = img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)
    if has_alpha:
        img.save(out, "PNG", optimize=True)
        return out.getvalue(), "image/png"
    img.convert("RGB").save(out, "JPEG", quality=85, optimize=True)
    return out.getvalue(), "image/jpeg"


def read_bytes(a: Attachment) -> bytes:
    """附件內容：新資料在資料庫；舊資料（本機開發時期）可能還在磁碟。"""
    if a.data:
        return bytes(a.data)
    path = settings.PRIVATE_UPLOAD_DIR / a.storage_key
    return path.read_bytes() if a.storage_key and path.is_file() else b""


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
    if f.size > settings.UPLOAD_MAX_BYTES:
        raise ApiException("VALIDATION", f"檔案太大（上限 {settings.UPLOAD_MAX_BYTES // 1024 // 1024} MB）")
    mt = _mime(f)
    raw = f.read()
    if mt.startswith("image/"):
        data, mt = shrink_image(raw)
    elif mt == "application/pdf":
        if not raw.startswith(b"%PDF"):
            raise ApiException("VALIDATION", "這個檔案不是 PDF")
        data = raw
    else:
        raise ApiException("VALIDATION", "只能上傳照片或 PDF")
    a = Attachment.objects.create(owner_id=user.id, storage_key="", mime_type=mt, size_bytes=len(data),
                                  original_name=f.name[:255], data=data)
    return Response(attachment_out(a), status=201)


@api_view(["GET"])
def view_attachment(request, attachment_id):
    user = auth.require_user(request)
    a = Attachment.objects.filter(id=attachment_id).first()
    if a is None:
        raise ApiException("NOT_FOUND", "找不到檔案")
    # 尚未掛到題目前只有本人能看；掛上後依題目的學生判斷（本人／同班老師／管理者）
    auth.assert_can_access_student(user, a.problem.student_id if a.problem_id else a.owner_id)
    data = read_bytes(a)
    if not data:
        raise ApiException("NOT_FOUND", "檔案已不存在")
    resp = HttpResponse(data, content_type=a.mime_type)
    resp["Content-Disposition"] = "inline"
    resp["X-Content-Type-Options"] = "nosniff"
    resp["Cache-Control"] = "private, max-age=3600"
    return resp

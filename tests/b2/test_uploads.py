"""「我有問題」：上傳照片／PDF、問題闡述、附件權限（整合時主幹新增）。"""
import json

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64


@pytest.fixture(autouse=True)
def _tmp_upload(settings, tmp_path):
    settings.PRIVATE_UPLOAD_DIR = tmp_path


def _up(c, name="q.png", data=PNG, ct="image/png"):
    return c.post("/api/uploads", {"file": SimpleUploadedFile(name, data, content_type=ct)})


def _create(c, **body):
    return c.post("/api/problems", data=json.dumps(body), content_type="application/json")


def test_upload_image_and_pdf_then_create_with_description(seeded_db, client_as):
    c = client_as("student-a")
    a = _up(c).json()
    b = _up(c, "考卷.pdf", b"%PDF-1.4 x", "application/pdf").json()
    assert a["mimeType"] == "image/png" and b["filename"] == "考卷.pdf"
    r = _create(c, questionText="", description="不知道正負號怎麼決定", attachmentIds=[a["id"], b["id"]])
    assert r.status_code == 201, r.content
    p = r.json()
    assert p["questionText"] == "（題目在附件中）" and p["description"] == "不知道正負號怎麼決定"
    assert [x["id"] for x in p["attachments"]] == [a["id"], b["id"]]
    assert c.get(a["url"]).status_code == 200


def test_rejects_other_types_and_empty_submit(seeded_db, client_as):
    c = client_as("student-a")
    assert _up(c, "x.exe", b"MZ", "application/x-msdownload").status_code == 400
    assert _create(c, questionText="  ").status_code == 400


def test_attachment_permissions(seeded_db, client_as):
    a = _up(client_as("student-a")).json()
    assert client_as("student-b").get(a["url"]).status_code == 403  # 別的學生不能看
    assert Client().get(a["url"]).status_code == 401
    # 不能拿別人的檔案掛到自己的題目
    assert _create(client_as("student-b"), questionText="x", attachmentIds=[a["id"]]).status_code == 400
    _create(client_as("student-a"), questionText="計算 1+1", attachmentIds=[a["id"]])
    assert client_as("teacher-1").get(a["url"]).status_code == 200  # 同班老師可以看
    # 已掛上的檔案不能再掛到另一題
    assert _create(client_as("student-a"), questionText="y", attachmentIds=[a["id"]]).status_code == 400


def test_page_renamed(seeded_db, client_as):
    html = client_as("student-a").get("/student/problems/new").content.decode()
    assert "我有問題" in html and "新增錯題" not in html and 'multiple' in html

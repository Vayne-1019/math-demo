import re

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.template import Context, Template

from core.auth_api import ApiException
from core.models import UnitVideo
from videos.services import validate_youtube_url


def test_student_a_gets_1_2_only(seeded_db, client_as):
    res = client_as("student-a").get("/api/me/video-recommendations")
    assert res.status_code == 200
    data = res.json()
    assert [r["unitId"] for r in data] == ["7A-1-2"]
    assert "2 題錯題" in data[0]["reason"] and data[0]["isDemo"] is False and "複習影片" in data[0]["title"] and "彩蛋" not in str(data)


def test_student_b_no_1_2(seeded_db, client_as):
    assert client_as("student-b").get("/api/me/video-recommendations").json() == []


def test_self_understood_excluded(seeded_db, client_as):
    from django.utils import timezone

    from core.models import Problem

    p = Problem.objects.filter(student__login_id="student-a", unit_id="7A-1-2").first()
    p.self_understood_at = timezone.now()
    p.save()
    assert client_as("student-a").get("/api/me/video-recommendations").json() == []


def test_failed_check_triggers(seeded_db, client_as):
    import uuid

    from core.models import CheckAttempt, CheckQuestion, Problem

    p = Problem.objects.get(student__login_id="student-b", unit_id="7A-1-2")
    q = CheckQuestion.objects.create(problem=p, question_text="q", correct_answer="1", unit_id="7A-1-2", source="mock")
    CheckAttempt.objects.create(
        problem=p, check_question=q, submission_id=uuid.uuid4(), payload_hash="x", student_answer="2",
        student_reasoning="rrrr", answer_correct=False, ai_verdict="UNCLEAR", result="FAILED",
        assist_level="INDEPENDENT", basis="b",
    )
    data = client_as("student-b").get("/api/me/video-recommendations").json()
    assert [r["unitId"] for r in data] == ["7A-1-2"] and "未通過" in data[0]["reason"]


def test_recommend_requires_student(seeded_db, client, client_as):
    assert client.get("/api/me/video-recommendations").status_code == 401
    assert client_as("teacher-1").get("/api/me/video-recommendations").status_code == 403


def test_qr_contains_only_url_and_demo_label(seeded_db):
    rec = {"title": "t", "url": "https://www.youtube.com/watch?v=81ljvZaR48g", "isDemo": True, "reason": "r"}
    html = Template('{% include "videos/_recommend_card.html" with rec=rec %}').render(Context({"rec": rec}))
    assert "示範連結" in html and "<svg" in html and 'target="_blank"' in html and "觀看教學影片" in html
    # QR 只由網址產生：同網址產生相同 SVG，且卡片不含任何學生資訊欄位
    from videos.templatetags.video_tags import qr_svg

    assert qr_svg(rec["url"]) == qr_svg(rec["url"])
    assert qr_svg(rec["url"]) != qr_svg(rec["url"] + "&x=1")
    assert not re.search(r"student|王小明|login", html, re.IGNORECASE)


@pytest.mark.parametrize("bad", [
    "https://evil.com/?youtube.com", "https://youtube.com.evil.com/x", "ftp://youtube.com/x",
    "javascript:alert(1)", "https://vimeo.com/1", "",
])
def test_non_youtube_rejected(bad):
    with pytest.raises(ApiException):
        validate_youtube_url(bad)


@pytest.mark.parametrize("ok", ["https://www.youtube.com/watch?v=abc", "https://youtu.be/abc"])
def test_youtube_accepted(ok):
    assert validate_youtube_url(ok) == ok


def test_admin_only_and_create_rejects_bad_url(seeded_db, client_as):
    assert client_as("student-a").get("/admin/videos").status_code == 403
    admin = client_as("admin-1")
    assert admin.get("/admin/videos").status_code == 200
    n = UnitVideo.objects.count()
    r = admin.post("/admin/videos", {"unit_id": "7A-1-1", "title": "x", "url": "https://evil.com/a"})
    assert UnitVideo.objects.count() == n and "只接受" in r.content.decode()
    admin.post("/admin/videos", {"unit_id": "7A-1-1", "title": "x", "url": "https://youtu.be/abc"})
    assert UnitVideo.objects.count() == n + 1


def test_update_rejects_bad_url(seeded_db, client_as):
    v = UnitVideo.objects.first()
    old = v.url
    client_as("admin-1").post(f"/admin/videos/{v.id}", {"title": "x", "url": "https://evil.com"})
    v.refresh_from_db()
    assert v.url == old


def test_csv_import_all_or_nothing(seeded_db, client_as):
    admin = client_as("admin-1")
    n = UnitVideo.objects.count()
    bad = "unitId,title,url\n7A-1-1,a,https://youtu.be/a\n7A-1-1,b,https://evil.com/b\n"
    r = admin.post("/admin/videos/import", {"file": SimpleUploadedFile("v.csv", bad.encode())})
    assert UnitVideo.objects.count() == n and "第 3 列" in r.content.decode()
    good = "unitId,title,url\n7A-1-1,a,https://youtu.be/a\n7A-1-3,b,https://www.youtube.com/watch?v=b\n"
    admin.post("/admin/videos/import", {"file": SimpleUploadedFile("v.csv", good.encode())})
    assert UnitVideo.objects.count() == n + 2


def test_landing_webchat(client, settings):
    settings.WEBCHAT_EMBED_URL = ""
    from django.template.loader import render_to_string

    assert "WebChat" not in render_to_string("videos/landing.html", {"webchat_url": ""})
    html = render_to_string("videos/landing.html", {"webchat_url": "https://chat.maiagent.ai/web-chats/x", "HAS_DEMO": True})
    assert "<iframe" in html and "尚未開放" not in html and "展示資料" in html


def test_landing_inline_login_without_demo():
    from django.template.loader import render_to_string
    html = render_to_string("videos/landing.html", {"webchat_url": "", "HAS_DEMO": False})
    assert 'name="loginId"' in html and "我是學生" not in html
    html = render_to_string("videos/landing.html", {"webchat_url": "", "HAS_DEMO": True})
    assert "我是學生" in html and 'name="password"' not in html

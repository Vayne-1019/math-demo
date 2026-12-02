"""import_students：建真實帳號、錯題、重點卡；重跑不重複；登入頁無示範帳號時不顯示「展示」。"""
import json

from django.core.management import call_command
from django.test import Client

from core.models import Problem, StudyCard, User


def test_import_and_rerun(db, tmp_path):
    f = tmp_path / "s.json"
    f.write_text(json.dumps({
        "students": [{"login": "real-1", "name": "測試生"}],
        "problems": [{"student": "real-1", "questionText": "3-(-2)=?", "originalAnswer": "1"}],
        "studyCards": [{"student": "real-1", "unitId": None, "card": {"title": "負數減法"}}],
    }), encoding="utf-8")
    call_command("import_students", str(f))
    call_command("import_students", str(f))
    u = User.objects.get(login_id="real-1")
    assert not u.is_demo and u.has_usable_password()
    assert Problem.objects.filter(student=u).count() == 1
    assert StudyCard.objects.filter(student=u).count() == 1


def test_login_page_without_demo(db):
    html = Client().get("/login").content.decode()
    assert "快速進入" not in html and "展示資料" not in html and "虛構" not in html


def test_junyi_url_accepted():
    from videos.services import validate_youtube_url

    assert validate_youtube_url("https://www.junyiacademy.org/course-compare/math-junior")

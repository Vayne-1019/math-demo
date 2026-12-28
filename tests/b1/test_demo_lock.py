"""正式站（SHOW_DEMO_ACCOUNTS=false）：展示帳號就算還在資料庫，也不能用任何方式登入。"""
import pytest
from django.test import Client

from accounts import services
from core.models import AuthSession, User

DEMO = [("student-a", "demo-a-2026"), ("teacher-1", "demo-t-2026"), ("admin-1", "demo-admin-2026")]


@pytest.mark.parametrize("login_id,password", DEMO)
def test_demo_accounts_locked_on_live_site(settings, seeded_db, login_id, password):
    settings.SHOW_DEMO_ACCOUNTS = False
    c = Client()
    tries = [c.post("/login/demo", {"loginId": login_id}),
             c.post("/login", {"loginId": login_id, "password": password}),
             c.post("/api/auth/login", {"loginId": login_id, "password": password}, content_type="application/json")]
    assert [r.status_code for r in tries] == [401, 401, 401]
    assert all(services.COOKIE_NAME not in r.cookies for r in tries) and AuthSession.objects.count() == 0


@pytest.mark.parametrize("login_id", [d[0] for d in DEMO])
def test_existing_demo_session_dies_when_demo_mode_off(settings, seeded_db, client_as, login_id):
    c = client_as(login_id)
    assert c.get("/api/auth/me").status_code == 200
    settings.SHOW_DEMO_ACCOUNTS = False
    assert c.get("/api/auth/me").status_code == 401 and AuthSession.objects.count() == 0


def test_login_page_hides_demo_buttons_on_live_site(settings, seeded_db):
    settings.SHOW_DEMO_ACCOUNTS = False
    html = Client().get("/login").content.decode()
    assert "/login/demo" not in html and "student-a" not in html


def test_admin_never_passwordless_even_in_demo_mode(seeded_db):
    assert Client().post("/login/demo", {"loginId": "admin-1"}).status_code == 401


def test_real_accounts_unaffected(settings, db):
    settings.SHOW_DEMO_ACCOUNTS = False
    User.objects.create_user("real-t", "real-pass-1", "王老師", "TEACHER", is_demo=False)
    c = Client()
    r = c.post("/login", {"loginId": "real-t", "password": "real-pass-1"})
    assert r.status_code == 302 and r.url == "/teacher"
    assert c.get("/api/auth/me").status_code == 200
    assert Client().post("/login/demo", {"loginId": "real-t"}).status_code == 401

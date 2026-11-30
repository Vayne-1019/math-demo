import pytest
from django.core.cache import cache
from django.test import Client, RequestFactory

from accounts import services
from core.auth_api import ApiException
from core.models import AuthSession, Problem, UnitVideo, User


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()


PASSWORDS = {"student-a": "demo-a-2026", "student-b": "demo-b-2026", "teacher-1": "demo-t-2026", "admin-1": "demo-admin-2026"}


def login(login_id):
    c = Client()
    r = c.post("/api/auth/login", {"loginId": login_id, "password": PASSWORDS[login_id]}, content_type="application/json")
    assert r.status_code == 200, r.content
    return c, r


def req_with(client):
    r = RequestFactory().get("/")
    r.COOKIES.update({k: v.value for k, v in client.cookies.items()})
    return r


def test_login_me_logout(seeded_db):
    c, r = login("student-a")
    assert r.json()["role"] == "STUDENT"
    cookie = r.cookies[services.COOKIE_NAME]
    assert cookie["httponly"] and cookie["samesite"] == "Lax" and cookie["secure"]
    me = c.get("/api/auth/me")
    assert me.status_code == 200 and me.json()["displayName"].startswith("王小明")
    assert c.post("/api/auth/logout").status_code == 200
    assert AuthSession.objects.count() == 0
    assert Client().get("/api/auth/me").status_code == 401


def test_unauthenticated(seeded_db):
    r = Client().get("/api/auth/me")
    assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHENTICATED"
    with pytest.raises(ApiException) as e:
        services.auth.require_user(RequestFactory().get("/"))
    assert e.value.code == "UNAUTHENTICATED"


def test_wrong_password_does_not_reveal_account(seeded_db):
    a = Client().post("/api/auth/login", {"loginId": "student-a", "password": "bad"}, content_type="application/json")
    b = Client().post("/api/auth/login", {"loginId": "nobody", "password": "bad"}, content_type="application/json")
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()
    assert AuthSession.objects.count() == 0


def test_validation_error(seeded_db):
    r = Client().post("/api/auth/login", {"loginId": "x"}, content_type="application/json")
    assert r.status_code == 400 and r.json()["error"]["code"] == "VALIDATION"


def test_rate_limit(seeded_db):
    codes = [
        Client().post("/api/auth/login", {"loginId": "student-a", "password": "bad"}, content_type="application/json")
        for _ in range(6)
    ]
    assert [r.status_code for r in codes] == [401] * 5 + [429]
    assert codes[-1].json()["error"]["code"] == "RATE_LIMITED"


def test_db_stores_hash_not_token(seeded_db):
    c, r = login("student-a")
    token = r.cookies[services.COOKIE_NAME].value
    s = AuthSession.objects.get()
    assert s.id != token
    assert s.id == services.hash_token(token) and len(s.id) == 64


def test_expired_session_rejected(seeded_db):
    from datetime import timedelta

    from django.utils import timezone

    c, _ = login("student-a")
    AuthSession.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    assert c.get("/api/auth/me").status_code == 401
    assert AuthSession.objects.count() == 0


def test_expiry_is_8_hours(seeded_db):
    from django.utils import timezone

    login("student-a")
    delta = AuthSession.objects.get().expires_at - timezone.now()
    assert 7.9 * 3600 < delta.total_seconds() <= 8 * 3600


def test_must_3_10_student_a_cannot_access_student_b(seeded_db):
    c, _ = login("student-a")
    a = services.auth.require_user(req_with(c))
    b = User.objects.get(login_id="student-b")
    services.auth.assert_can_access_student(a, a.id)  # 本人可以
    with pytest.raises(ApiException) as e:
        services.auth.assert_can_access_student(a, b.id)
    assert e.value.code == "FORBIDDEN"


def test_must_11_teacher_cannot_access_class_7b(seeded_db):
    c, _ = login("teacher-1")
    t = services.auth.require_user(req_with(c))
    services.auth.assert_can_access_class(t, "class-7a")
    with pytest.raises(ApiException) as e:
        services.auth.assert_can_access_class(t, "class-7b")
    assert e.value.code == "FORBIDDEN"
    # 教師只能看有共同班級的學生
    services.auth.assert_can_access_student(t, User.objects.get(login_id="student-a").id)
    with pytest.raises(ApiException):
        services.auth.assert_can_access_student(t, User.objects.get(login_id="student-c").id)


def test_admin_and_roles(seeded_db):
    c, _ = login("admin-1")
    admin = services.auth.require_user(req_with(c))
    services.auth.assert_can_access_class(admin, "class-7b")
    services.auth.assert_can_access_student(admin, User.objects.get(login_id="student-c").id)
    with pytest.raises(ApiException) as e:
        services.auth.require_role(req_with(c), ["TEACHER"])
    assert e.value.code == "FORBIDDEN"
    assert services.auth.require_role(req_with(c), ["ADMIN"]).role == "ADMIN"


def test_seed_twice_no_duplicates(db):
    from django.core.management import call_command

    def counts():
        return (User.objects.count(), Problem.objects.count(), UnitVideo.objects.count())

    call_command("seed_demo")
    first = counts()
    assert first[0] > 0
    call_command("seed_demo")
    assert counts() == first


def test_login_page_csrf_and_demo_switch(seeded_db):
    c = Client(enforce_csrf_checks=True)
    page = c.get("/login")
    assert page.status_code == 200 and "展示資料" in page.content.decode()
    assert c.post("/login", {"loginId": "student-a", "password": "demo-a-2026"}).status_code == 403  # 無 CSRF
    token = c.cookies["csrftoken"].value
    r = c.post("/login", {"loginId": "student-a", "password": "demo-a-2026", "csrfmiddlewaretoken": token})
    assert r.status_code == 302 and services.COOKIE_NAME in r.cookies
    bad = c.post("/login", {"loginId": "student-a", "password": "x", "csrfmiddlewaretoken": token})
    assert bad.status_code == 401
    d = c.post("/login/demo", {"loginId": "teacher-1", "csrfmiddlewaretoken": token})
    assert d.status_code == 302


def test_no_demo_buttons_without_demo_users(db):
    r = Client().get("/login")
    assert r.status_code == 200 and "快速切換" not in r.content.decode()


def test_html_logout_clears_session(seeded_db, client_as):
    c = client_as("student-a")
    assert "登出" in c.get("/student/problems").content.decode()
    r = c.post("/logout")
    assert r.status_code == 302 and r.url == "/"
    assert c.get("/api/auth/me").status_code == 401


def test_unified_login_page_lists_both_groups(seeded_db):
    for url in ("/login", "/login?as=student", "/login?as=teacher"):
        html = Client().get(url).content.decode()
        assert 'name="loginId"' in html and "我是學生" in html and "我是老師" in html
        assert 'value="student-a"' in html and 'value="teacher-1"' in html
        assert 'value="admin-1"' not in html  # 管理者不放快速切換
        assert "走錯入口" not in html
    assert '<details id="teacher" open>' in Client().get("/login?as=teacher").content.decode()


@pytest.mark.parametrize("login_id,password,home", [
    ("student-a", "demo-a-2026", "/student/problems"),
    ("teacher-1", "demo-t-2026", "/teacher"),
    ("admin-1", "demo-admin-2026", "/admin/usage"),
])
@pytest.mark.parametrize("url", ["/login", "/login?as=student", "/login?as=teacher"])
def test_unified_login_redirects_by_role(seeded_db, login_id, password, home, url):
    r = Client().post(url, {"loginId": login_id, "password": password})
    assert r.status_code == 302 and r.url == home


def test_unified_login_wrong_password(seeded_db):
    for login_id in ("student-a", "teacher-1", "admin-1", "nobody"):
        r = Client().post("/login", {"loginId": login_id, "password": "wrong"})
        assert r.status_code == 401 and services.COOKIE_NAME not in r.cookies
        assert 'name="loginId"' in r.content.decode()


def test_demo_buttons_redirect_by_role(seeded_db):
    assert Client().post("/login/demo?as=student", {"loginId": "teacher-1"}).url == "/teacher"
    assert Client().post("/login/demo", {"loginId": "student-a"}).url == "/student/problems"

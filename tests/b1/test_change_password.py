import pytest
from django.test import Client

from core.models import AiConversation, AiMessage, User


def _login(login_id, password):
    c = Client()
    r = c.post("/login", {"loginId": login_id, "password": password})
    assert r.status_code in (200, 302)
    return c


@pytest.fixture
def real_student(db):
    return User.objects.create_user("real-s", "oldpass123", "真學生", "STUDENT", is_demo=False)


def test_change_password_flow(real_student):
    c = _login("real-s", "oldpass123")
    assert c.post("/account/password", {"old": "wrong", "new1": "newpass123", "new2": "newpass123"}).status_code == 400
    assert c.post("/account/password", {"old": "oldpass123", "new1": "short", "new2": "short"}).status_code == 400
    assert c.post("/account/password", {"old": "oldpass123", "new1": "newpass123", "new2": "other1234"}).status_code == 400
    r = c.post("/account/password", {"old": "oldpass123", "new1": "newpass123", "new2": "newpass123"})
    assert r.status_code == 200 and "密碼已經改好了" in r.content.decode()
    real_student.refresh_from_db()
    assert real_student.check_password("newpass123")


def test_demo_account_cannot_change(seeded_db, client_as):
    r = client_as("student-a").post("/account/password", {"old": "x", "new1": "newpass123", "new2": "newpass123"})
    assert "不能改密碼" in r.content.decode()


def test_teacher_sees_student_chats_student_cannot(seeded_db, client_as):
    s = User.objects.get(login_id="student-a")
    AiConversation.objects.create(student=s, maiagent_conversation_id="k1", mode="real")
    AiMessage.objects.create(student=s, thread_key="k1", role="user", content="為什麼負負得正")
    AiMessage.objects.create(student=s, thread_key="k1", role="assistant", content="想想看數線上的方向")
    html = client_as("admin-1").get(f"/teacher/students/{s.id}/chats").content.decode()
    assert "為什麼負負得正" in html and "想想看數線上的方向" in html
    assert client_as("student-a").get(f"/teacher/students/{s.id}/chats").status_code in (302, 403)

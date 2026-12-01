"""老師端 AI 費用報表：權限、金額換算、CSV、他班學生不出現。"""
from django.test import Client

from accounts import services as acc
from core.models import UsageLog, User


def _as(login):
    c = Client()
    c.cookies[acc.COOKIE_NAME] = acc._create_session(User.objects.get(login_id=login))
    return c


def _log(login, **kw):
    base = {"purpose": "chat", "mode": "real", "ok": True}
    base.update(kw)
    return UsageLog.objects.create(user=User.objects.get(login_id=login), **base)


def test_permissions(seeded_db):
    assert Client().get("/teacher/costs").status_code == 302
    assert _as("student-a").get("/teacher/costs").status_code == 302
    assert _as("teacher-1").get("/teacher/costs").status_code == 200


def test_amounts_and_csv(seeded_db):
    # 實算：Sonnet 讀入 1,000,000 + 寫出 100,000 = 2 + 1 = 3 美元 × 32 = 96 元
    _log("student-a", model="claude-sonnet-5-5", input_tokens=1_000_000, output_tokens=100_000)
    _log("student-a", purpose="study_card", model="maiagent-card")  # 估算 4 元
    _log("student-a", ok=False)  # 失敗不算
    _log("student-a", mode="mock")  # 模擬不算
    html = _as("teacher-1").get("/teacher/costs").content.decode()
    assert "NT$ 100.0" in html
    csv = _as("teacher-1").get("/teacher/costs?format=csv").content.decode("utf-8-sig")
    assert "實算" in csv and "估算" in csv and "96.00" in csv


def test_other_class_student_not_listed(seeded_db):
    from teacher import services

    t1 = User.objects.get(login_id="teacher-1")
    mine = {s.id for c in services.list_classes(t1.id, False) for s in services.class_students(c["id"])}
    outsider = User.objects.filter(role="STUDENT").exclude(id__in=mine).first()
    if outsider is None:
        return
    _log(outsider.login_id, model="claude-sonnet-5-5", input_tokens=1, output_tokens=1)
    html = _as("teacher-1").get("/teacher/costs").content.decode()
    assert outsider.display_name not in html

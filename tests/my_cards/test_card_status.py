"""我的錯題卡：自己選單元、沒有新錯題就不再花 AI 額度。"""
import json
from datetime import timedelta

from django.utils import timezone

from core.models import Problem, StudyCard, UsageLog, User
from student import card_status, cards


def _post(c, body):
    return c.post("/api/me/study-cards", data=json.dumps(body), content_type="application/json")


def _student(seeded_db):
    return User.objects.get(login_id="student-a")


def test_status_none_stale_fresh(seeded_db):
    sa = _student(seeded_db)
    Problem.objects.filter(student=sa).delete()
    StudyCard.objects.filter(student=sa).delete()
    p1 = Problem.objects.create(student=sa, question_text="a", unit_id="7A-1-1", tag_version="v1")
    Problem.objects.create(student=sa, question_text="b", unit_id="7A-1-2", tag_version="v1")
    k = StudyCard.objects.create(student=sa, unit_id="7A-1-1", data=cards.sanitize({"title": "t"}), source="mock")
    rows = {r["unit"].id: r for r in card_status.unit_status(sa.id)}
    assert rows["7A-1-1"]["state"] == "fresh" and rows["7A-1-1"]["label"] == "已整理"
    assert rows["7A-1-2"]["state"] == "none" and "還沒整理" in rows["7A-1-2"]["label"]
    # 新增一題 → 有新錯題
    Problem.objects.create(student=sa, question_text="c", unit_id="7A-1-1", tag_version="v1")
    r = {r["unit"].id: r for r in card_status.unit_status(sa.id)}["7A-1-1"]
    assert r["state"] == "stale" and r["new"] == 1 and r["label"] == "有 1 題新錯題"
    # 舊題被更新 → 有變動
    StudyCard.objects.filter(id=k.id).update(updated_at=timezone.now() + timedelta(hours=1))
    assert {r["unit"].id: r for r in card_status.unit_status(sa.id)}["7A-1-1"]["state"] == "fresh"
    Problem.objects.filter(id=p1.id).update(updated_at=timezone.now() + timedelta(hours=2))
    r = {r["unit"].id: r for r in card_status.unit_status(sa.id)}["7A-1-1"]
    assert r["state"] == "stale" and r["changed"] == 1 and "有更新" in r["label"]


def test_fresh_unit_skips_ai_and_quota(settings, seeded_db, client_as, monkeypatch):
    settings.AI_MODE = "mock"
    sa = _student(seeded_db)
    Problem.objects.filter(student=sa).delete()
    Problem.objects.create(student=sa, question_text="a", unit_id="7A-1-1", tag_version="v1")
    c = client_as("student-a")
    r = _post(c, {"unitId": "7A-1-1"})
    assert r.status_code == 201
    used = UsageLog.objects.count()

    def boom(*a, **k):
        raise AssertionError("沒有新錯題，不應該呼叫 AI")

    monkeypatch.setattr("student.card_views.get_ai_client", boom)
    r2 = _post(c, {"unitId": "7A-1-1"})
    assert r2.status_code == 200 and r2.json()["upToDate"] is True
    assert "最近已經整理過" in r2.json()["message"] and r2.json()["url"] == r.json()["url"]
    assert UsageLog.objects.count() == used
    # 自動挑：所有單元都整理過
    r3 = _post(c, {})
    assert r3.status_code == 200 and r3.json()["upToDate"] is True


def test_auto_pick_skips_fresh_units(seeded_db):
    sa = _student(seeded_db)
    Problem.objects.filter(student=sa).delete()
    Problem.objects.create(student=sa, question_text="a", unit_id="7A-1-1", tag_version="v1")
    Problem.objects.create(student=sa, question_text="b", unit_id="7A-1-2", tag_version="v1")
    StudyCard.objects.create(student=sa, unit_id="7A-1-1", data=cards.sanitize({"title": "t"}), source="mock")
    assert cards.pick_unit(sa.id) == "7A-1-2"


def test_page_lists_units_with_status(seeded_db, client_as):
    sa = _student(seeded_db)
    Problem.objects.filter(student=sa).delete()
    StudyCard.objects.filter(student=sa).delete()
    Problem.objects.create(student=sa, question_text="a", unit_id="7A-1-1", tag_version="v1")
    Problem.objects.create(student=sa, question_text="b", unit_id="7A-1-2", tag_version="v1")
    StudyCard.objects.create(student=sa, unit_id="7A-1-1", data=cards.sanitize({"title": "t"}), source="mock")
    html = client_as("student-a").get("/student/cards").content.decode()
    assert "已整理" in html and "還沒整理" in html and 'data-unit="7A-1-2"' in html
    assert 'class="make-unit' in html and html.count("看這張卡") == 1

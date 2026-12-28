"""老師端「學生提問與使用狀況」：權限、期間切換、內容（只顯示學生寫的）、展示資料可重跑。"""
import json
from datetime import timedelta

from django.core.management import call_command
from django.test import Client
from django.utils import timezone

from accounts import services as acc
from core.models import AiMessage, Problem, StudentQuestion, User


def _as(login):
    c = Client()
    c.cookies[acc.COOKIE_NAME] = acc._create_session(User.objects.get(login_id=login))
    return c


def test_only_own_class(seeded_db):
    assert _as("teacher-1").get("/teacher/classes/class-7a/usage").status_code == 200
    assert _as("teacher-1").get("/teacher/classes/class-7b/usage").status_code == 403  # 他班
    assert _as("student-a").get("/teacher/classes/class-7a/usage").status_code == 403  # 學生不能看
    assert Client().get("/teacher/classes/class-7a/usage").status_code == 401
    assert _as("admin-1").get("/teacher/classes/class-7b/usage").status_code == 200


def test_chat_is_recorded_and_shown_without_ai_reply(seeded_db, client_as):
    p = Problem.objects.filter(student__login_id="student-a").first()
    r = client_as("student-a").post(f"/api/problems/{p.id}/chat", content_type="application/json",
                                    data=json.dumps({"message": "為什麼不是 −8", "action": "FOLLOW_UP",
                                                     "stuckStep": "符號判斷"}))
    assert r.status_code == 200
    q = StudentQuestion.objects.get()
    assert (q.action, q.stuck_step, q.message) == ("FOLLOW_UP", "符號判斷", "為什麼不是 −8")
    html = _as("teacher-1").get("/teacher/classes/class-7a/usage").content.decode()
    assert "學生提問與使用狀況" in html and "為什麼不是 −8" in html and "我卡在：符號判斷" in html
    assert "模擬回覆" not in html  # 不顯示 AI 回覆
    AiMessage.objects.all().delete()


def test_period_week_vs_30_days_and_counts(seeded_db):
    from teacher import services

    sa = User.objects.get(login_id="student-a")
    p = Problem.objects.filter(student=sa).first()
    for action, days in [("HINT", 0), ("SOLUTION", 0), ("FOLLOW_UP", 0), ("HINT", 20)]:
        q = StudentQuestion.objects.create(student=sa, problem=p, action=action, stuck_step="符號判斷", message="m")
        StudentQuestion.objects.filter(id=q.id).update(created_at=timezone.now() - timedelta(days=days))
    week = services.class_usage(list(services.class_students("class-7a")), "week")
    row = next(r for r in week["rows"] if r["id"] == sa.id)
    assert (row["hint"], row["solution"], row["followUp"]) == (1, 1, 1)
    assert row["topStuck"] == [("符號判斷", 3)] and row["lastUsed"] is not None
    month = services.class_usage(list(services.class_students("class-7a")), "30d")
    assert next(r for r in month["rows"] if r["id"] == sa.id)["hint"] == 2
    html = _as("teacher-1").get("/teacher/classes/class-7a/usage?period=30d").content.decode()
    assert 'aria-pressed="true">近 30 天' in html
    assert _as("teacher-1").get("/teacher/classes/class-7a/usage?period=bogus").status_code == 200


def test_demo_seed_fills_usage_and_refresh_is_idempotent(db):
    from teacher import services

    call_command("seed_demo")
    n = StudentQuestion.objects.count()
    assert n >= 30
    call_command("seed_demo")
    assert StudentQuestion.objects.count() == n  # 已存在就略過
    call_command("seed_demo", "--refresh-activity")
    assert StudentQuestion.objects.count() == n  # 重新計時，不會變多
    students = [s for k in ("demo-g7", "demo-g8", "demo-g9") for s in services.class_students(k)]
    data = services.class_usage(students, "week")
    assert data["totalQuestions"] > 0 and data["topStuck"] and data["thisWeek"] > 0  # 本週一定有內容
    assert len(data["daily"]) == 14 and data["daily"][-1]["today"] and data["daily"][-1]["count"] > 0
    data30 = services.class_usage(students, "30d")
    assert data30["topStuck"][0][0] == "符號判斷" and len(data30["topUnits"]) == 5 and len(data30["rows"]) == 5
    assert data30["totalQuestions"] >= 100
    assert all(len(r["recent"]) <= 5 for r in data30["rows"])


def test_admin_usage_has_label_and_error_detail(seeded_db):
    from core.models import UsageLog

    UsageLog.objects.create(purpose="chat", mode="real", ok=False, error_code="USAGE_LIMIT",
                            error_detail="You have reached your specified API usage limits.")
    html = _as("admin-1").get("/admin/usage").content.decode()
    assert "/teacher/costs" in html and "usage limits" in html


def test_pending_checks_do_not_count_as_failed(db):
    from teacher import services

    call_command("seed_demo")
    rows = services.class_usage(list(services.class_students("demo-g8")), "30d")["rows"]
    c = next(r for r in rows if r["name"].startswith("林小芳"))
    assert c["passRate"] is None and c["pendingChecks"] == 3


def test_teacher_home_all_grades_and_filter(db):
    call_command("seed_demo")
    t = _as("teacher-1")
    home = t.get("/teacher").content.decode()
    assert '/teacher/classes/all/usage' in home
    html = t.get("/teacher/classes/all/usage").content.decode()
    assert "全部年級" in html and "七年級（展示）" in html and "九年級（展示）" in html
    assert "本週使用次數" in html and "最近 14 天" in html
    for name in ("王小明", "陳小華", "林小芳", "張家豪", "李佳穎"):
        assert name in html
    g8 = t.get("/teacher/classes/demo-g8/usage").content.decode()
    assert "張家豪" in g8 and "王小明" not in g8
    # 學生不能看「全部」
    assert _as("student-a").get("/teacher/classes/all/usage").status_code == 403

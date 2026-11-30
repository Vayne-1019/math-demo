"""面試展示版：每帳號每日 AI 上限、缺金鑰的錯誤訊息、頁尾模式標示、seed_demo 可重複執行。"""
import json
import uuid
from datetime import timedelta

from django.core.management import call_command
from django.test import Client
from django.utils import timezone

from aiclient.client import USER_LIMIT_MESSAGE
from core.models import CheckAttempt, CheckQuestion, Problem, UsageLog, User


def _chat(c, pid):
    return c.post(f"/api/problems/{pid}/chat", data=json.dumps({"message": "給我提示", "action": "HINT"}),
                  content_type="application/json")


def _prob(login="student-a"):
    return Problem.objects.filter(student__login_id=login).first()


def test_user_daily_limit_blocks_after_n_replies(settings, seeded_db, client_as):
    settings.AI_USER_DAILY_LIMIT = 2
    c, p = client_as("student-a"), _prob()
    assert _chat(c, p.id).status_code == 200
    assert _chat(c, p.id).status_code == 200
    before = UsageLog.objects.count()
    r = _chat(c, p.id)
    assert r.status_code == 429 and r.json()["error"]["message"] == USER_LIMIT_MESSAGE
    assert UsageLog.objects.count() == before  # 超過上限就不呼叫 AI，也不留紀錄
    # 出同類題也算在同一個上限
    r = c.post(f"/api/problems/{p.id}/check-question", data="{}", content_type="application/json")
    assert r.status_code == 429 and r.json()["error"]["message"] == USER_LIMIT_MESSAGE
    # 別的帳號不受影響
    assert _chat(client_as("student-b"), _prob("student-b").id).status_code == 200


def test_limit_counts_taipei_day_and_zero_means_unlimited(settings, seeded_db, client_as):
    u = User.objects.get(login_id="student-a")
    old = UsageLog.objects.create(user=u, purpose="chat", mode="mock", ok=True)
    UsageLog.objects.filter(id=old.id).update(created_at=timezone.now() - timedelta(days=1))  # 昨天的不算
    UsageLog.objects.create(user=u, purpose="chat", mode="mock", ok=False)  # 失敗的不算回覆
    settings.AI_USER_DAILY_LIMIT = 1
    c, p = client_as("student-a"), _prob()
    assert _chat(c, p.id).status_code == 200
    assert _chat(c, p.id).status_code == 429
    settings.AI_USER_DAILY_LIMIT = 0
    assert _chat(c, p.id).status_code == 200


def test_limit_still_saves_answer_as_pending_review(settings, seeded_db, client_as):
    settings.AI_USER_DAILY_LIMIT = 1
    u, p = User.objects.get(login_id="student-a"), _prob()
    UsageLog.objects.create(user=u, purpose="chat", mode="mock", ok=True)
    cq = CheckQuestion.objects.create(problem=p, question_text="計算 −4 ＋ 7", correct_answer="3", source="mock")
    r = client_as("student-a").post("/api/check-attempts", data=json.dumps({
        "submissionId": str(uuid.uuid4()), "checkQuestionId": cq.id, "answer": "3",
        "reasoning": "異號相加取絕對值大的符號"}), content_type="application/json")
    assert r.status_code in (200, 201) and r.json()["saveStatus"] == "SAVED"
    assert r.json()["result"] == "PENDING_REVIEW"  # 不呼叫 AI，答案照存，交給老師覆核
    assert CheckAttempt.objects.count() == 1


def test_claude_without_key_shows_clear_error_not_mock(settings, seeded_db, client_as):
    settings.AI_MODE, settings.ANTHROPIC_API_KEY = "claude", ""
    r = _chat(client_as("student-a"), _prob().id)
    assert r.status_code == 503 and "ANTHROPIC_API_KEY" in r.json()["error"]["message"]
    html = Client().get("/").content.decode()
    assert "AI 模式：Claude（" in html and "尚未設定金鑰" in html


def test_footer_and_demo_note(settings, seeded_db):
    settings.AI_MODE, settings.SHOW_DEMO_ACCOUNTS, settings.AI_USER_DAILY_LIMIT = "mock", True, 10
    html = Client().get("/").content.decode()
    assert "AI 模式：模擬" in html
    assert "展示期間公開測試帳號供體驗，正式上線後不會顯示。" in html
    assert "測試期間每個帳號每天最多 10 則 AI 回覆。" in html
    settings.SHOW_DEMO_ACCOUNTS = False
    assert "student-a" not in Client().get("/").content.decode()


def test_seed_demo_rerun_keeps_changed_password(seeded_db):
    u = User.objects.get(login_id="student-a")
    u.set_password("changed-123")
    u.save()
    call_command("seed_demo")
    u.refresh_from_db()
    assert u.check_password("changed-123") and User.objects.filter(login_id="student-a").count() == 1
    call_command("seed_demo", "--reset-passwords")
    u.refresh_from_db()
    assert u.check_password("demo-a-2026")


def test_demo_class_is_realistic_and_rerunnable(db):
    from collections import Counter

    from core.models import AssistEvent, CheckAttempt, ClassStudent, ClassTeacher
    from teacher import services

    call_command("seed_demo")
    first = (User.objects.count(), Problem.objects.count(), CheckAttempt.objects.count(), AssistEvent.objects.count())
    call_command("seed_demo")  # 重跑：已存在就略過，不會多出資料
    assert (User.objects.count(), Problem.objects.count(), CheckAttempt.objects.count(),
            AssistEvent.objects.count()) == first
    students = list(User.objects.filter(role="STUDENT").order_by("login_id"))
    assert [s.login_id for s in students] == [f"student-{x}" for x in "abcde"]
    assert all("（展示）" in s.display_name for s in User.objects.all())
    t = User.objects.get(login_id="teacher-1")
    klass = ClassTeacher.objects.get(teacher=t).klass_id
    assert ClassStudent.objects.filter(klass_id=klass).count() == 5  # 全部同一班、都屬於 teacher-1
    per = Counter(Problem.objects.values_list("student__login_id", flat=True))
    assert all(3 <= n <= 8 for n in per.values())
    # 時間分散在最近兩週
    ages = [(timezone.now() - p.created_at).days for p in Problem.objects.all()]
    assert max(ages) <= 14 and len(set(ages)) >= 8
    # 老師看得出全班最常錯在哪裡，也有待覆核
    summary = services.class_summary(klass)
    assert summary["tagCounts"][0]["tagId"] == "SIGN_RULE"
    pending = services.pending_reviews([s.id for s in students])
    assert pending["attempts"] and pending["problems"]
    # 陳小華卡在同一個錯因；張家豪常看詳解；李佳穎幾乎全對
    b_fail = CheckAttempt.objects.filter(problem__student__login_id="student-b", result="FAILED")
    assert b_fail.count() >= 3 and set(b_fail.values_list("matched_wrong_tag", flat=True)) == {"SIGN_RULE"}
    assert AssistEvent.objects.filter(problem__student__login_id="student-d").count() >= 8
    assert set(CheckAttempt.objects.filter(problem__student__login_id="student-e")
               .values_list("result", flat=True)) == {"PASSED"}

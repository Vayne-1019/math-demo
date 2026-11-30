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

    from core.models import AssistEvent, CheckAttempt, ClassStudent, ClassTeacher, StudentQuestion
    from teacher import services

    call_command("seed_demo")
    first = (User.objects.count(), Problem.objects.count(), CheckAttempt.objects.count(), AssistEvent.objects.count(),
             StudentQuestion.objects.count())
    call_command("seed_demo")  # 重跑：已存在就略過，不會多出資料
    assert (User.objects.count(), Problem.objects.count(), CheckAttempt.objects.count(),
            AssistEvent.objects.count(), StudentQuestion.objects.count()) == first
    students = list(User.objects.filter(role="STUDENT").order_by("login_id"))
    assert [s.login_id for s in students] == [f"student-{x}" for x in "abcde"]
    assert all("（展示）" in s.display_name for s in User.objects.all())
    # 跨年級：a、b 七年級，c、d 八年級，e 九年級；teacher-1 三個年級都看得到
    t = User.objects.get(login_id="teacher-1")
    grade = {cs.student.login_id: cs.klass_id for cs in ClassStudent.objects.select_related("student")}
    assert grade == {"student-a": "demo-g7", "student-b": "demo-g7", "student-c": "demo-g8", "student-d": "demo-g8",
                     "student-e": "demo-g9"}
    assert sorted(ClassTeacher.objects.filter(teacher=t).values_list("klass_id", flat=True)) == ["demo-g7", "demo-g8", "demo-g9"]
    # 錯題對應各自年級的單元，每人 5～10 題
    per = Counter(Problem.objects.values_list("student__login_id", flat=True))
    assert all(5 <= n <= 10 for n in per.values())
    units = {s: set(Problem.objects.filter(student__login_id=s).values_list("unit_id", flat=True)) for s in per}
    assert all(u[:2] == "7A" for s in ("student-a", "student-b") for u in units[s])
    assert all(u[:2] in ("8A", "8B") for s in ("student-c", "student-d") for u in units[s])
    assert all(u[:2] in ("9A", "9B") for u in units["student-e"])
    assert {"8A-2-3", "8B-2-1"} <= units["student-d"] and "9B-1-2" in units["student-e"]  # 幾何、函數題
    # 時間分散在最近 30 天
    ages = [(timezone.now() - p.created_at).days for p in Problem.objects.all()]
    assert max(ages) <= 30 and len(set(ages)) >= 15
    # 每人 10～40 筆 AI 使用，型態符合特徵
    uses = Counter(StudentQuestion.objects.values_list("student__login_id", flat=True))
    assert all(10 <= n <= 40 for n in uses.values()) and len(uses) == 5
    d_acts = Counter(StudentQuestion.objects.filter(student__login_id="student-d").values_list("action", flat=True))
    assert d_acts["SOLUTION"] >= d_acts["HINT"]  # 常看詳解
    c_acts = Counter(StudentQuestion.objects.filter(student__login_id="student-c").values_list("action", flat=True))
    assert c_acts["ASK"] >= len(c_acts) and c_acts["ASK"] > c_acts["HINT"]  # 只想要答案
    # 時間：平日在放學後～晚上
    for q in StudentQuestion.objects.all():
        t_ = timezone.localtime(q.created_at)
        if t_.weekday() < 5 and t_.date() != timezone.localdate():
            assert 16 <= t_.hour <= 22
    # 老師看得出全班最常錯在哪裡，也有待覆核
    pending = services.pending_reviews([s.id for s in students])
    assert pending["attempts"] and pending["problems"]
    b_fail = CheckAttempt.objects.filter(problem__student__login_id="student-b", result="FAILED")
    assert b_fail.count() >= 3 and set(b_fail.values_list("matched_wrong_tag", flat=True)) == {"SIGN_RULE"}
    assert set(CheckAttempt.objects.filter(problem__student__login_id="student-e")
               .values_list("result", flat=True)) == {"PASSED"}


def test_activity_has_weekend_and_exam_week_peaks(db):
    from collections import Counter

    from core.models import StudentQuestion
    from core.seed import EXAM_DAYS_AGO

    call_command("seed_demo")
    today = timezone.localdate()
    by_age = Counter((today - timezone.localtime(t).date()).days
                     for t in StudentQuestion.objects.values_list("created_at", flat=True))
    exam_week = sum(by_age[d] for d in range(EXAM_DAYS_AGO + 1, EXAM_DAYS_AGO + 8)) / 7
    other = sum(by_age[d] for d in range(16, 30)) / 14
    assert exam_week > other * 1.6  # 考前一週明顯比較多
    days = [today - timedelta(days=d) for d in range(16, 30)]
    we = [by_age[(today - d).days] for d in days if d.weekday() >= 5]
    wd = [by_age[(today - d).days] for d in days if d.weekday() < 5]
    assert sum(we) / len(we) > sum(wd) / len(wd)  # 週末比較多


def test_seed_upgrades_old_demo_data_but_never_touches_real_accounts(db):
    from core.models import Class, ClassStudent, ClassTeacher
    from core.seed import TEST_SEED_PATH, load_seed

    load_seed(TEST_SEED_PATH)  # 舊版展示資料：student-a～c 在 class-7a／7b、題目都是七年級
    real = User.objects.create(login_id="real-1", display_name="真實老師", role="TEACHER", is_demo=False)
    real_student = User.objects.create(login_id="real-s", display_name="真實學生", role="STUDENT", is_demo=False)
    ClassTeacher.objects.create(klass_id="class-7a", teacher=real)
    real_p = Problem.objects.create(student=real_student, question_text="真實的題目", tag_version="v")
    old_a = set(Problem.objects.filter(student__login_id="student-a").values_list("question_text", flat=True))
    call_command("seed_demo")
    new_a = set(Problem.objects.filter(student__login_id="student-a").values_list("question_text", flat=True))
    assert new_a != old_a and any("爸爸今年" in t for t in new_a)  # 展示帳號換成新版內容
    assert Problem.objects.filter(id=real_p.id).exists()  # 真實帳號的資料完全沒動
    assert ClassTeacher.objects.filter(teacher=real, klass_id="class-7a").exists()
    assert Class.objects.filter(id="class-7a").exists()  # 還有真實老師在，舊班級不刪
    assert not ClassStudent.objects.filter(student__login_id="student-a", klass_id="class-7a").exists()
    assert not Class.objects.filter(id="class-7b").exists()  # 只剩展示資料的舊班級才刪

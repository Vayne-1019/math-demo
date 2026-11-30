"""載入 fixtures/seed-data.json（全部為虛構展示資料）。可重複執行，不會重複建立。"""
import json
import uuid
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from core.models import (
    AssistEvent,
    CheckAttempt,
    CheckQuestion,
    Class,
    ClassStudent,
    ClassTeacher,
    ErrorTag,
    Problem,
    StudentQuestion,
    Unit,
    UnitVideo,
    User,
)
from core.tags import ERROR_TAGS, TAG_VERSION

SEED_PATH = Path(settings.BASE_DIR) / "fixtures" / "seed-data.json"  # seed_demo：面試展示用的完整班級
TEST_SEED_PATH = Path(settings.BASE_DIR) / "fixtures" / "test-seed.json"  # 測試用：含「他班學生」權限案例


def _ago(days: float, hour: int = 19):
    """展示資料的時間：寫死「幾天前的晚上幾點」（台北時間），不用亂數，永遠落在最近兩週。"""
    local = timezone.localtime() - timedelta(days=days)
    return local.replace(hour=hour, minute=(int(days * 7) % 50) + 5, second=0, microsecond=0)


def _seed_history(prob, p: dict) -> None:
    """錯題的提示紀錄、同類題檢核結果與時間（只在第一次建立錯題時寫入）。"""
    Problem.objects.filter(id=prob.id).update(created_at=_ago(p.get("daysAgo", 0), 18))
    if p.get("understoodDaysAgo") is not None:
        Problem.objects.filter(id=prob.id).update(self_understood_at=_ago(p["understoodDaysAgo"], 21))
    for i, a in enumerate(p.get("assists", [])):
        ev = AssistEvent.objects.create(problem=prob, kind="AFTER_HINT" if a["kind"] == "HINT" else "AFTER_SOLUTION",
                                        stuck_step=a.get("stuckStep"))
        AssistEvent.objects.filter(id=ev.id).update(created_at=_ago(a["daysAgo"], 19) + timedelta(minutes=i))
    for i, c in enumerate(p.get("checks", [])):
        cq = CheckQuestion.objects.create(problem=prob, question_text=c["questionText"],
                                          correct_answer=c["correctAnswer"], unit_id=prob.unit_id, source="mock")
        at = CheckAttempt.objects.create(
            problem=prob, check_question=cq,
            submission_id=uuid.uuid5(uuid.NAMESPACE_URL, f"seed:{prob.student_id}:{p['questionText']}:{i}"),
            payload_hash="seed", student_answer=c["answer"], student_reasoning=c["reasoning"],
            answer_correct=c["answer"] == c["correctAnswer"], ai_verdict=c["verdict"], ai_feedback=c.get("feedback"),
            matched_wrong_tag=c.get("matchedWrongTag"), result=c["result"], assist_level=c["assistLevel"],
            basis="展示資料（seed_demo 寫入）",
        )
        when = _ago(c["daysAgo"], 20) + timedelta(minutes=i)
        CheckQuestion.objects.filter(id=cq.id).update(created_at=when)
        CheckAttempt.objects.filter(id=at.id).update(created_at=when)


def _seed_questions(data: dict, users: dict, refresh: bool) -> None:
    """展示學生的提問紀錄（老師端「學生提問與使用狀況」用）。
    已經有就略過；refresh=True 時只刪掉展示學生的提問紀錄，依「現在」重新計時再建一次，讓「本週」永遠有內容。"""
    demo_ids = [u.id for u in users.values() if u.is_demo and u.role == "STUDENT"]
    existing = StudentQuestion.objects.filter(student_id__in=demo_ids)
    if existing.exists() and not refresh:
        return
    existing.delete()
    probs = {(p.student_id, p.question_text): p for p in Problem.objects.filter(student_id__in=demo_ids)}
    for p in data.get("problems", []):
        student = users.get(p["student"])
        prob = probs.get((student.id, p["questionText"])) if student else None
        if prob is None:
            continue
        for i, q in enumerate(p.get("questions", [])):
            row = StudentQuestion.objects.create(student=student, problem=prob, action=q["action"],
                                                 stuck_step=q.get("stuckStep"), message=q["message"])
            StudentQuestion.objects.filter(id=row.id).update(created_at=_ago(q["daysAgo"], 19) + timedelta(minutes=i))
    now = timezone.now()
    for q in data.get("recentQuestions", []):
        student = users.get(q["student"])
        prob = probs.get((student.id, q["problem"])) if student else None
        if prob is None:
            continue
        row = StudentQuestion.objects.create(student=student, problem=prob, action=q["action"],
                                             stuck_step=q.get("stuckStep"), message=q["message"])
        StudentQuestion.objects.filter(id=row.id).update(created_at=now - timedelta(minutes=q["minutesAgo"]))


@transaction.atomic
def load_catalog(path: Path = SEED_PATH) -> dict:
    """只載入單元目錄與錯因標籤（正式環境用，不建立任何展示帳號）。可重複執行。"""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    for t in ERROR_TAGS:
        ErrorTag.objects.update_or_create(
            id=t["id"], defaults={"version": TAG_VERSION, "label": t["label"], "description": t["description"]}
        )
    for un in data["units"]:
        Unit.objects.update_or_create(
            id=un["id"], defaults={k: un[k] for k in ("volume", "chapter", "section", "title")}
        )
    return {"units": Unit.objects.count(), "errorTags": ErrorTag.objects.count()}


@transaction.atomic
def load_seed(path: Path = SEED_PATH, reset_passwords: bool = False, refresh_activity: bool = False) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    for t in ERROR_TAGS:
        ErrorTag.objects.update_or_create(
            id=t["id"], defaults={"version": TAG_VERSION, "label": t["label"], "description": t["description"]}
        )
    users = {}
    for u in data["users"]:
        user = User.objects.filter(login_id=u["loginId"]).first()
        if user is None:  # 已存在就略過（不重設密碼，部署時每次 build 都可安全重跑）
            user = User(login_id=u["loginId"], display_name=u["displayName"], role=u["role"], is_demo=True)
            user.set_password(u["password"])
            user.save()
        elif reset_passwords:
            user.set_password(u["password"])
            user.save(update_fields=["password"])
        users[u["loginId"]] = user
    for c in data["classes"]:
        klass, _ = Class.objects.update_or_create(id=c["id"], defaults={"name": c["name"]})
        for s in c["students"]:
            ClassStudent.objects.get_or_create(klass=klass, student=users[s])
        for t in c["teachers"]:
            ClassTeacher.objects.get_or_create(klass=klass, teacher=users[t])
    for un in data["units"]:
        Unit.objects.update_or_create(
            id=un["id"], defaults={k: un[k] for k in ("volume", "chapter", "section", "title")}
        )
    for v in data["unitVideos"]:
        UnitVideo.objects.get_or_create(
            unit_id=v["unitId"], title=v["title"], defaults={"url": v["url"], "is_demo": v.get("isDemo", True)}
        )
    for p in data["problems"]:
        prob, created = Problem.objects.get_or_create(
            student=users[p["student"]],
            question_text=p["questionText"],
            defaults={
                "original_answer": p.get("originalAnswer"),
                "unit_id": p.get("unitId"),
                "tag_ids": p.get("tagIds", []),
                "tag_version": TAG_VERSION,
                "error_evidence": p.get("errorEvidence"),
                "description": p.get("description"),
                "status": p.get("status", "OPEN"),
            },
        )
        if created:
            _seed_history(prob, p)
    _seed_questions(data, users, refresh_activity)
    for c in data.get("studyCards", []):  # 寫死的範例重點卡：面試展示不用花錢就有東西看；已存在就略過
        from core.models import StudyCard
        from student.cards import sanitize

        StudyCard.objects.get_or_create(student=users[c["student"]], unit_id=c["unitId"],
                                        defaults={"data": sanitize(c["card"]), "source": "seed"})
    return {
        "users": User.objects.count(),
        "classes": Class.objects.count(),
        "units": Unit.objects.count(),
        "videos": UnitVideo.objects.count(),
        "problems": Problem.objects.count(),
        "errorTags": ErrorTag.objects.count(),
    }

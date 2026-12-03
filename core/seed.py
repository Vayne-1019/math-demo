"""載入 fixtures/seed-data.json（全部為虛構展示資料）。可重複執行，不會重複建立。"""
import json
import uuid
from datetime import datetime, time, timedelta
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


# 115 學年新版題庫把七下「統計圖表」「統計數據」合成一個單元：舊代號 → 新代號。
UNIT_ALIASES = {"7B-5-2": "7B-5-1"}


def _merge_retired_units() -> None:
    """舊代號的錯題、影片、檢核題、重點卡改指向新代號，再刪掉舊單元；沒有舊單元就什麼都不做。"""
    from core.models import StudyCard
    for old, new in UNIT_ALIASES.items():
        if not Unit.objects.filter(pk=old).exists() or not Unit.objects.filter(pk=new).exists():
            continue
        with transaction.atomic():
            for model in (Problem, CheckQuestion, UnitVideo, StudyCard):
                model.objects.filter(unit_id=old).update(unit_id=new)
            Unit.objects.filter(pk=old).delete()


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
    _merge_retired_units()
    return {"units": Unit.objects.count(), "errorTags": ErrorTag.objects.count()}


EXAM_DAYS_AGO = 8  # 展示用「段考」在 8 天前；考前一週（9～15 天前）是使用高峰
ACTION_CODE = {"H": "HINT", "S": "SOLUTION", "F": "FOLLOW_UP", "A": "ASK"}
FIXED_MESSAGE = {"HINT": "請給我提示", "SOLUTION": "我還是不會，請給我詳解"}


def _day_weights(trend: str, today) -> list:
    """最近 30 天每天的權重（寫死的規則，不用亂數）：週末 ×2、考前一週 ×2.5、進步中的學生越近越少。"""
    out = []
    for d in range(30):
        day = today - timedelta(days=d)
        w = 1.0
        if day.weekday() >= 5:
            w *= 2.0
        if EXAM_DAYS_AGO < d <= EXAM_DAYS_AGO + 7:
            w *= 2.5
        if d == EXAM_DAYS_AGO:
            w *= 0.3  # 考試當天幾乎不用
        if trend == "down":
            w *= 0.6 + d / 30  # 越早越常問，最近問得少（進步了）
        out.append(w)
    return out


def _allocate(total: int, weights: list) -> list:
    """把 total 次依權重分到每一天（最大餘數法，結果固定）；今天至少 1 次，讓「本週」一定有東西。"""
    s = sum(weights)
    raw = [total * w / s for w in weights]
    base = [int(x) for x in raw]
    rest = sorted(range(len(raw)), key=lambda i: (-(raw[i] - base[i]), i))
    for i in rest[: total - sum(base)]:
        base[i] += 1
    if total and base[0] == 0:
        j = max(range(1, len(base)), key=lambda i: (base[i], -i))
        base[j] -= 1
        base[0] += 1
    return base


def _seed_activity(data: dict, users: dict, refresh: bool) -> None:
    """展示學生最近 30 天的 AI 使用紀錄。依「今天」計算日期（時間落在平日放學後到晚上、週末白天到晚上），內容寫死。
    已經有就略過；refresh=True 時只刪掉展示學生的紀錄重建（部署時用，讓「本週」永遠有內容）。"""
    act = data.get("activity") or {}
    demo = {k: u for k, u in users.items() if k in act}
    existing = StudentQuestion.objects.filter(student_id__in=[u.id for u in demo.values()])
    if existing.exists() and not refresh:
        return
    existing.delete()
    now = timezone.localtime()
    today = now.date()
    tz = timezone.get_current_timezone()
    for login, u in demo.items():
        prof = act[login]
        probs = list(Problem.objects.filter(student=u).order_by("created_at"))
        if not probs:
            continue
        counts = _allocate(prof["total"], _day_weights(prof.get("trend", "flat"), today))
        k = 0
        for d, n in enumerate(counts):
            day = today - timedelta(days=d)
            weekend = day.weekday() >= 5
            for i in range(n):
                action = ACTION_CODE[prof["pattern"][k % len(prof["pattern"])]]
                start = 10 * 60 if weekend else 16 * 60 + 30  # 平日放學後 16:30 起，週末 10:00 起
                span = 11 * 60 if weekend else 6 * 60
                minute = start + (k * 97 + i * 41) % span
                when = datetime.combine(day, time(minute // 60, minute % 60), tzinfo=tz)
                if when > now:  # 今天還沒到的時段：往前錯開成不同時間（每位學生、每筆都不一樣），不擠在同一刻
                    when = now - timedelta(minutes=1 + (k * 37 + i * 23 + ord(login[-1]) * 53 + 30 * i) % max(now.hour * 60 + now.minute - 2, 1))
                avail = [p for p in probs if p.created_at <= when] or probs[:1]
                prob = avail[(k * 3) % len(avail)]
                stuck = None if action == "SOLUTION" else prof["stuck"][k % len(prof["stuck"])]
                msg = FIXED_MESSAGE.get(action) or prof["followUps"][k % len(prof["followUps"])]
                row = StudentQuestion.objects.create(student=u, problem=prob, action=action, stuck_step=stuck, message=msg)
                StudentQuestion.objects.filter(id=row.id).update(created_at=when)
                k += 1


def _reset_demo_problems(student: User) -> None:
    """只刪「展示帳號」自己的錯題與相關紀錄（檢核、提示、提問、範例卡），準備換成新版內容。"""
    if not student.is_demo:
        raise ValueError("只能清理展示帳號")
    CheckAttempt.objects.filter(problem__student=student).delete()
    Problem.objects.filter(student=student).delete()  # 連帶刪除同類題、提示紀錄、提問紀錄
    from core.models import StudyCard

    StudyCard.objects.filter(student=student, source="seed").delete()


@transaction.atomic
def load_seed(path: Path = SEED_PATH, reset_passwords: bool = False, refresh_activity: bool = False) -> dict:
    """載入展示資料。可重複執行；已存在的「展示帳號」資料會更新成這份檔案的版本。
    安全規則：只動 is_demo=True 的帳號與它們的資料；同名的真實帳號一律跳過、絕不修改。"""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    for t in ERROR_TAGS:
        ErrorTag.objects.update_or_create(
            id=t["id"], defaults={"version": TAG_VERSION, "label": t["label"], "description": t["description"]}
        )
    for un in data["units"]:
        Unit.objects.update_or_create(
            id=un["id"], defaults={k: un[k] for k in ("volume", "chapter", "section", "title")}
        )
    users = {}
    for u in data["users"]:
        user = User.objects.filter(login_id=u["loginId"]).first()
        if user is None:
            user = User(login_id=u["loginId"], display_name=u["displayName"], role=u["role"], is_demo=True)
            user.set_password(u["password"])
            user.save()
        elif not user.is_demo:
            continue  # 真實帳號剛好同名：不碰
        else:  # 已存在的展示帳號：更新名稱與角色；密碼只有 --reset-passwords 才改
            user.display_name, user.role = u["displayName"], u["role"]
            if reset_passwords:
                user.set_password(u["password"])
            user.save()
        users[u["loginId"]] = user
    demo_ids = [u.id for u in users.values()]
    seed_class_ids = [c["id"] for c in data["classes"]]
    # 班級：展示帳號只留在這份檔案列的班級；舊的展示班級若因此完全沒人就刪掉（有真實帳號的班級不會被刪）
    ClassStudent.objects.filter(student_id__in=demo_ids).exclude(klass_id__in=seed_class_ids).delete()
    ClassTeacher.objects.filter(teacher_id__in=demo_ids).exclude(klass_id__in=seed_class_ids).delete()
    for klass in Class.objects.exclude(id__in=seed_class_ids):
        if not ClassStudent.objects.filter(klass=klass).exists() and not ClassTeacher.objects.filter(klass=klass).exists():
            klass.delete()
    for c in data["classes"]:
        klass, _ = Class.objects.update_or_create(id=c["id"], defaults={"name": c["name"]})
        for s in c["students"]:
            if s in users:
                ClassStudent.objects.get_or_create(klass=klass, student=users[s])
        for t in c["teachers"]:
            if t in users:
                ClassTeacher.objects.get_or_create(klass=klass, teacher=users[t])
    for v in data["unitVideos"]:
        UnitVideo.objects.get_or_create(
            unit_id=v["unitId"], title=v["title"], defaults={"url": v["url"], "is_demo": v.get("isDemo", True)}
        )
    # 錯題：展示學生的題目和檔案不一致（舊版資料）就整批換新；一致就略過
    expected: dict = {}
    for p in data["problems"]:
        expected.setdefault(p["student"], []).append(p)
    rebuilt = False
    for login, plist in expected.items():
        student = users.get(login)
        if student is None:
            continue
        have = set(Problem.objects.filter(student=student).values_list("question_text", flat=True))
        if have == {p["questionText"] for p in plist}:
            continue
        _reset_demo_problems(student)
        rebuilt = True
        for p in plist:
            prob = Problem.objects.create(
                student=student, question_text=p["questionText"], original_answer=p.get("originalAnswer"),
                unit_id=p.get("unitId"), tag_ids=p.get("tagIds", []), tag_version=TAG_VERSION,
                error_evidence=p.get("errorEvidence"), description=p.get("description"), status=p.get("status", "OPEN"))
            _seed_history(prob, p)
    if data.get("activity"):
        _seed_activity(data, users, refresh_activity or rebuilt)
    else:
        _seed_questions(data, users, refresh_activity or rebuilt)
    from core.models import StudyCard
    from student.cards import sanitize

    for c in data.get("studyCards", []):  # 寫死的範例重點卡：面試展示不用花錢就有東西看
        if c["student"] not in users:
            continue
        card = StudyCard.objects.filter(student=users[c["student"]], unit_id=c["unitId"]).first()
        if card is None:
            StudyCard.objects.create(student=users[c["student"]], unit_id=c["unitId"], data=sanitize(c["card"]),
                                     source="seed")
        elif card.source == "seed":
            card.data = sanitize(c["card"])
            card.save(update_fields=["data", "updated_at"])
    return {
        "users": User.objects.count(),
        "classes": Class.objects.count(),
        "units": Unit.objects.count(),
        "videos": UnitVideo.objects.count(),
        "problems": Problem.objects.count(),
        "errorTags": ErrorTag.objects.count(),
    }

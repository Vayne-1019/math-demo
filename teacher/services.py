"""B3 教師端查詢與覆核（Django ORM）。權限檢查在 api.py / views.py 呼叫 core.auth，這裡只處理資料。

統計界線：不計算、不顯示「整體答題錯誤率」「成績提升」。
"""
from collections import Counter
from datetime import timedelta
from io import BytesIO

from django.db import transaction
from django.db.models import JSONField, Value
from django.utils import timezone

from core.auth_api import ApiException
from core.enums import AssistLevel, CheckResult, ProblemStatus, ReviewStatus
from core.models import (
    CheckAttempt,
    Class,
    ClassStudent,
    ClassTeacher,
    Problem,
    ReviewLog,
    Unit,
    UnitVideo,
    User,
)
from core.schemas.api import ClassSummary, ReviewReq
from core.tags import ERROR_TAG_IDS, ERROR_TAGS
from student.uploads import attachment_out

TAG_LABELS = {t["id"]: t["label"] for t in ERROR_TAGS}
VIDEO_MIN_PROBLEMS = 2  # D9：同單元錯題 ≥2 或檢核未通過時推薦


def _iso(dt) -> str:
    return timezone.localtime(dt).isoformat()


def _top(counter: Counter, n: int | None = None) -> list[dict]:
    items = sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))
    if n is not None:
        items = items[:n]
    return [{"tagId": k, "count": v} for k, v in items]


# ---------- 班級 ----------
def list_classes(teacher_id: str, is_admin: bool = False) -> list[dict]:
    qs = Class.objects.all() if is_admin else Class.objects.filter(
        id__in=ClassTeacher.objects.filter(teacher_id=teacher_id).values("klass_id")
    )
    return [{"id": c.id, "name": c.name} for c in qs.order_by("id")]  # 依代號排：七、八、九年級


def class_students(class_id: str) -> list[User]:
    ids = ClassStudent.objects.filter(klass_id=class_id).values("student_id")
    return list(User.objects.filter(id__in=ids).order_by("display_name"))


# ---------- 摘要 ----------
def class_summary(class_id: str) -> dict:
    students = class_students(class_id)
    student_ids = [s.id for s in students]
    problems = list(Problem.objects.filter(student_id__in=student_ids))
    attempts = CheckAttempt.objects.filter(problem__student_id__in=student_ids)

    # 標籤存在 JSONField，SQLite 不支援包含查詢（T10），所以在 Python 端統計
    tag_counter: Counter = Counter()
    per_student: Counter = Counter()
    week: Counter = Counter()
    since = timezone.now() - timedelta(days=7)
    for p in problems:
        for t in p.tag_ids or []:
            tag_counter[t] += 1
            per_student[(p.student_id, t)] += 1
            if p.created_at >= since:
                week[t] += 1

    repeated = [
        {"studentId": sid, "tagId": t, "count": c}
        for (sid, t), c in sorted(per_student.items(), key=lambda kv: (-kv[1], kv[0]))
        if c >= 2
    ]

    by_assist: Counter = Counter()
    for a in attempts.only("assist_level", "result"):
        by_assist[(a.assist_level, a.result)] += 1
    results = [{"assistLevel": al, "result": r, "count": c} for (al, r), c in sorted(by_assist.items())]

    passed_problem_ids = set(attempts.filter(result=CheckResult.PASSED).values_list("problem_id", flat=True))
    self_marked = [
        {"studentId": p.student_id, "problemId": p.id, "markedAt": _iso(p.self_understood_at)}
        for p in problems
        if p.self_understood_at is not None and p.id not in passed_problem_ids
    ]

    summary = ClassSummary(
        classId=class_id,
        problemCount=len(problems),
        pendingReviewCount=attempts.filter(result=CheckResult.PENDING_REVIEW).count(),
        tagCounts=_top(tag_counter),
        repeatedErrors=repeated,
        resultsByAssist=results,
        topTagsThisWeek=_top(week, 3),
        selfMarkedWithoutPass=self_marked,
        isDemoData=all(s.is_demo for s in students),
    )
    return summary.model_dump()


# ---------- 待覆核 ----------
def pending_reviews(student_ids: list[str]) -> dict:
    attempts = (
        CheckAttempt.objects.filter(problem__student_id__in=student_ids, result=CheckResult.PENDING_REVIEW)
        .select_related("problem", "check_question")
        .order_by("created_at")
    )
    problems = Problem.objects.filter(
        student_id__in=student_ids, review_status=ReviewStatus.UNREVIEWED
    ).order_by("created_at")
    problem_items = [
        {
            "problemId": p.id,
            "studentId": p.student_id,
            "questionText": p.question_text,
            "unitId": p.unit_id,
            "tagIds": list(p.tag_ids or []),
            "reason": "單元待確認" if p.unit_id is None else "錯因待判定",
            "description": p.description,
            "attachments": [attachment_out(f) for f in p.files.order_by("created_at")],
        }
        for p in problems
        if p.unit_id is None or not p.tag_ids
    ]
    return {
        "attempts": [
            {
                "attemptId": a.id,
                "problemId": a.problem_id,
                "studentId": a.problem.student_id,
                "questionText": a.problem.question_text,
                "checkQuestionText": a.check_question.question_text,
                "studentAnswer": a.student_answer,
                "studentReasoning": a.student_reasoning,
                "answerCorrect": a.answer_correct,
                "aiVerdict": a.ai_verdict,
                "aiFeedback": a.ai_feedback,
                "assistLevel": a.assist_level,
                "createdAt": _iso(a.created_at),
            }
            for a in attempts
        ],
        "problems": problem_items,
    }


# ---------- 覆核 ----------
def _bad(msg: str) -> ApiException:
    return ApiException("VALIDATION", msg)


@transaction.atomic
def apply_review(teacher_id: str, req: ReviewReq, can_access_student) -> dict:
    """修改 + ReviewLog 在同一個交易；任何一步失敗全部回復。

    can_access_student(student_id) 由呼叫端傳入（包 core.auth.assert_can_access_student）。
    """
    if req.target == "attempt":
        if req.field != "result":
            raise _bad("檢核紀錄只能修改檢核結果")
        att = CheckAttempt.objects.select_for_update().select_related("problem").filter(id=req.id).first()
        if att is None:
            raise ApiException("NOT_FOUND", "找不到資料")
        can_access_student(att.problem.student_id)
        if req.value not in (CheckResult.PASSED, CheckResult.FAILED):
            raise _bad("覆核結果只能是 PASSED 或 FAILED")
        if att.result != CheckResult.PENDING_REVIEW:
            raise ApiException("CONFLICT", "這筆檢核已不是待覆核狀態")
        before, after = att.result, str(req.value)
        att.result = after  # 只改結果；原檢核其他欄位與歷史保留，不刪除
        att.save(update_fields=["result"])
        problem = att.problem
        still_pending = problem.attempts.filter(result=CheckResult.PENDING_REVIEW).exists()
        has_pass = problem.attempts.filter(result=CheckResult.PASSED).exists()
        problem.status = (
            ProblemStatus.PENDING_REVIEW if still_pending
            else ProblemStatus.PASSED_ONCE if has_pass
            else ProblemStatus.OPEN
        )
        problem.review_status = ReviewStatus.REVIEWED
        problem.save(update_fields=["status", "review_status", "updated_at"])
        log = ReviewLog.objects.create(
            teacher_id=teacher_id, attempt=att, problem=problem, field="result",
            before=before, after=after, note=req.note,
        )
    else:
        if req.field == "result":
            raise _bad("錯題只能修改單元或標籤")
        problem = Problem.objects.select_for_update().filter(id=req.id).first()
        if problem is None:
            raise ApiException("NOT_FOUND", "找不到資料")
        can_access_student(problem.student_id)
        if req.field == "unitId":
            if req.value is not None and (
                not isinstance(req.value, str) or not Unit.objects.filter(id=req.value).exists()
            ):
                raise _bad("單元不存在")
            before, after = problem.unit_id, req.value
            problem.unit_id = after
        else:
            v = req.value
            if not isinstance(v, list) or any(not isinstance(t, str) or t not in ERROR_TAG_IDS for t in v):
                raise _bad("標籤不在清單內")
            before, after = list(problem.tag_ids or []), list(dict.fromkeys(v))
            problem.tag_ids = after
        problem.review_status = ReviewStatus.REVIEWED
        problem.save()
        log = ReviewLog.objects.create(
            teacher_id=teacher_id, problem=problem, field=req.field, before=_json(before), after=_json(after),
            note=req.note,
        )
        log.refresh_from_db(fields=["before", "after"])
    return {"reviewLogId": log.id, "field": log.field, "before": log.before, "after": log.after}


def _json(v):
    """ReviewLog.before/after 不可為 SQL NULL；「原本沒有單元」要存成 JSON 的 null。"""
    return Value(None, JSONField()) if v is None else v


# ---------- 家長摘要 PDF ----------
def parent_summary_data(student_id: str) -> dict:
    student = User.objects.get(id=student_id)
    problems = list(Problem.objects.filter(student_id=student_id).order_by("created_at"))
    attempts = list(
        CheckAttempt.objects.filter(problem__student_id=student_id).select_related("problem").order_by("created_at")
    )
    concepts = Counter(t for p in problems for t in (p.tag_ids or []))
    unit_count = Counter(p.unit_id for p in problems if p.unit_id)
    failed_units = {a.problem.unit_id for a in attempts if a.result == CheckResult.FAILED and a.problem.unit_id}
    rec_ids = {u for u, c in unit_count.items() if c >= VIDEO_MIN_PROBLEMS} | failed_units
    units = {u.id: u for u in Unit.objects.filter(id__in=rec_ids)}
    recs = []
    for uid in sorted(rec_ids):
        videos = list(UnitVideo.objects.filter(unit_id=uid))
        recs.append({
            "unitTitle": units[uid].title,
            "videos": [{"title": v.title, "url": v.url, "isDemo": v.is_demo} for v in videos],
        })
    return {
        "studentName": student.display_name,
        "concepts": [(TAG_LABELS.get(t, t), c) for t, c in sorted(concepts.items(), key=lambda kv: (-kv[1], kv[0]))],
        "undetermined": sum(1 for p in problems if not p.tag_ids),
        "attempts": [
            {
                "date": timezone.localtime(a.created_at).strftime("%Y-%m-%d"),
                "question": a.problem.question_text,
                "result": CheckResult(a.result).label,
                "assist": AssistLevel(a.assist_level).label,
            }
            for a in attempts
        ],
        "recommendations": recs,
    }


def render_parent_pdf(student_id: str) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    from reportlab.pdfgen import canvas

    pdfmetrics.registerFont(UnicodeCIDFont("MSung-Light"))
    data = parent_summary_data(student_id)
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    w, h = A4
    margin, bottom = 50, 60
    state = {"y": h - 60}

    def footer():
        c.setFont("MSung-Light", 9)
        stamp = timezone.localtime().strftime("%Y-%m-%d %H:%M")
        c.drawString(margin, 30, f"展示資料｜所有內容皆為虛構｜產生時間（Asia/Taipei）：{stamp}")

    def new_page():
        footer()
        c.showPage()
        state["y"] = h - 60

    def line(text, size=11, gap=18):
        step = 36 if size >= 11 else 60
        parts = [text[i:i + step] for i in range(0, len(text), step)] or [""]
        for part in parts:
            if state["y"] < bottom:
                new_page()
            c.setFont("MSung-Light", size)
            c.drawString(margin, state["y"], part)
            state["y"] -= gap

    line("家長摘要（展示資料）", 18, 30)
    line(f"學生：{data['studentName']}", 12, 24)
    line("一、目前需要注意的錯誤觀念", 13, 22)
    if data["concepts"]:
        for label, cnt in data["concepts"]:
            line(f"・{label}（出現 {cnt} 次）")
    else:
        line("・目前沒有已判定的錯誤觀念")
    if data["undetermined"]:
        line(f"・另有 {data['undetermined']} 題錯因待判定")
    line("", gap=8)
    line("二、同類題檢核紀錄（含協助程度）", 13, 22)
    if data["attempts"]:
        for a in data["attempts"]:
            line(f"・{a['date']}　{a['question']}　結果：{a['result']}　協助：{a['assist']}")
    else:
        line("・尚無檢核紀錄")
    line("", gap=8)
    line("三、建議複習單元與影片", 13, 22)
    if data["recommendations"]:
        for r in data["recommendations"]:
            line(f"・{r['unitTitle']}")
            for v in r["videos"]:
                demo = "（示範連結）" if v["isDemo"] else ""
                line(f"　{v['title']}{demo}", 10, 15)
                line(f"　{v['url']}", 9, 15)
    else:
        line("・目前沒有需要特別推薦的單元")
    footer()
    c.save()
    return buf.getvalue()


# ---------- 學生提問與使用狀況（老師看自己班） ----------
ACTION_LABEL = {"HINT": "提示", "SOLUTION": "看詳解", "FOLLOW_UP": "追問", "ASK": "追問"}
PERIODS = {"week": "本週", "30d": "近 30 天"}


def period_start(period: str):
    """本週＝台北時間這週一 00:00；近 30 天＝現在往前 30 天。"""
    from datetime import datetime, time, timedelta

    from django.utils import timezone

    now = timezone.localtime()
    if period == "30d":
        return now - timedelta(days=30)
    monday = now.date() - timedelta(days=now.weekday())
    return datetime.combine(monday, time.min, tzinfo=now.tzinfo)


def class_usage(students: list, period: str = "week") -> dict:
    """students：已通過權限檢查的本班學生。只讀學生寫的內容（我卡在…、問題文字），不含 AI 回覆。"""
    from collections import Counter

    from core.models import StudentQuestion

    start = period_start(period)
    ids = [s.id for s in students]
    qs = list(StudentQuestion.objects.filter(student_id__in=ids, created_at__gte=start)
              .select_related("problem__unit").order_by("-created_at"))
    probs = list(Problem.objects.filter(student_id__in=ids, created_at__gte=start).select_related("unit"))
    atts = list(CheckAttempt.objects.filter(problem__student_id__in=ids, created_at__gte=start)
                .select_related("problem"))
    from core.models import StudyCard

    card_map: dict = {}
    for c in StudyCard.objects.filter(student_id__in=ids).select_related("unit").order_by("-updated_at"):
        card_map.setdefault(c.student_id, []).append({"id": c.id, "title": c.data.get("title", "重點卡"),
                                                      "unit": c.unit.title if c.unit_id else ""})
    rows = []
    for s in students:
        mine = [q for q in qs if q.student_id == s.id]
        acts = Counter(ACTION_LABEL.get(q.action, "追問") for q in mine)
        my_atts = [a for a in atts if a.problem.student_id == s.id]
        passed = sum(1 for a in my_atts if a.result == CheckResult.PASSED)
        decided = sum(1 for a in my_atts if a.result in (CheckResult.PASSED, CheckResult.FAILED))
        pending = sum(1 for a in my_atts if a.result == CheckResult.PENDING_REVIEW)
        rows.append({
            "id": s.id, "name": s.display_name,
            "hint": acts.get("提示", 0), "solution": acts.get("看詳解", 0), "followUp": acts.get("追問", 0),
            "problems": sum(1 for p in probs if p.student_id == s.id),
            # 通過率只算已判定（通過／未通過）的檢核；待覆核另外列，不當成沒過
            "passRate": round(passed * 100 / decided) if decided else None,
            "checks": decided, "pendingChecks": pending,
            "topStuck": Counter(q.stuck_step for q in mine if q.stuck_step).most_common(3),
            "lastUsed": mine[0].created_at if mine else None,
            "cards": card_map.get(s.id, []),  # 學生產生過的重點卡（不分期間）
            "recent": [{"action": ACTION_LABEL.get(q.action, "追問"), "stuck": q.stuck_step, "message": q.message,
                        "problem": q.problem.question_text if q.problem_id else "", "at": q.created_at}
                       for q in mine[:5]],
        })
    rows.sort(key=lambda r: r["hint"] + r["solution"] + r["followUp"], reverse=True)
    tag_counter = Counter(t for p in probs for t in (p.tag_ids or []))
    unit_counter = Counter(q.problem.unit.title for q in qs if q.problem_id and q.problem.unit_id)
    return {
        "period": period, "periodLabel": PERIODS.get(period, "本週"), "start": start,
        "rows": rows,
        "topStuck": Counter(q.stuck_step for q in qs if q.stuck_step).most_common(5),
        "topTags": [(TAG_LABELS.get(t, t), n) for t, n in tag_counter.most_common(5)],
        "topUnits": unit_counter.most_common(5),
        "totalQuestions": len(qs),
        **activity_trend(ids),
    }


def activity_trend(ids: list) -> dict:
    """本週 vs 上週的使用次數，以及最近 14 天每天的次數（畫小長條圖用）。不受「期間」切換影響。"""
    from collections import Counter
    from datetime import timedelta

    from django.utils import timezone

    from core.models import StudentQuestion

    now = timezone.localtime()
    this_start = period_start("week")
    last_start = this_start - timedelta(days=7)
    first_day = now.date() - timedelta(days=13)
    rows = StudentQuestion.objects.filter(student_id__in=ids, created_at__gte=min(last_start, period_start("30d")))
    this_week = last_week = 0
    per_day = Counter()
    for t in rows.values_list("created_at", flat=True):
        t = timezone.localtime(t)
        if t >= this_start:
            this_week += 1
        elif t >= last_start:
            last_week += 1
        if t.date() >= first_day:
            per_day[t.date()] += 1
    days = [first_day + timedelta(days=i) for i in range(14)]
    peak = max([per_day[d] for d in days] or [0]) or 1
    week_names = "一二三四五六日"
    daily = [{"label": f"{d.month}/{d.day}", "weekday": week_names[d.weekday()], "count": per_day[d],
              "pct": round(per_day[d] * 100 / peak), "weekend": d.weekday() >= 5, "today": d == now.date()}
             for d in days]
    # 本週才過了幾天：和上週「同一段天數」比較才公平
    same_span = rows.filter(created_at__gte=last_start, created_at__lt=last_start + (now - this_start)).count()
    return {"thisWeek": this_week, "lastWeek": last_week, "lastWeekSameSpan": same_span, "daily": daily,
            "dailyPeak": peak}

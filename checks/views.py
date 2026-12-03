"""B5 API。權限一律走 core.auth；資料一律只回本人。"""
from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response

from core.auth import auth
from core.auth_api import ApiException
from core.models import Attachment, CheckAttempt, CheckQuestion, Problem, SelfMarkLog, Unit
from core.schemas.ai import AiUnavailableError
from core.schemas.api import (
    CheckQuestionRes,
    CreateProblemReq,
    ProblemSummary,
    SelfMarkReq,
    SubmissionStatusRes,
    SubmitAttemptReq,
)
from core.tags import TAG_VERSION
from student.uploads import attachment_out

from . import services
from .answer import normalize_answer
from .history import build_history


def _me(request):
    return auth.require_role(request, ["STUDENT"])


def _summary(p: Problem) -> dict:
    last = p.attempts.order_by("-created_at").first()
    return ProblemSummary(
        id=p.id, questionText=p.question_text, description=p.description,
        attachments=[attachment_out(a) for a in p.files.order_by("created_at")], unitId=p.unit_id,
        unitTitle=p.unit.title if p.unit_id else None, tagIds=list(p.tag_ids or []),
        status=p.status, lastResult=last.result if last else None,
        createdAt=p.created_at.isoformat(), selfUnderstood=p.self_understood_at is not None,
        selfUnderstoodAt=p.self_understood_at.isoformat() if p.self_understood_at else None,
    ).model_dump()


def _own_problem(user, problem_id: str) -> Problem:
    p = Problem.objects.filter(id=problem_id).first()
    if p is None:
        raise ApiException("NOT_FOUND", "找不到這道錯題")
    auth.assert_can_access_student(user, p.student_id)
    if p.student_id != user.id:
        raise ApiException("FORBIDDEN", "沒有權限")
    return p


@api_view(["GET", "POST"])
def problems(request):
    user = _me(request)
    if request.method == "POST":
        req = CreateProblemReq.model_validate(request.data)
        text = (req.confirmedOcrText or req.questionText).strip() or "（題目在附件中）"
        ids = list(dict.fromkeys(req.attachmentIds + ([req.attachmentId] if req.attachmentId else [])))
        # 只能掛自己上傳、還沒掛到別題的檔案
        files = list(Attachment.objects.filter(id__in=ids, owner_id=user.id, problem__isnull=True))
        if len(files) != len(ids):
            raise ApiException("VALIDATION", "附件不存在或不能使用，請重新上傳")
        with transaction.atomic():
            p = Problem.objects.create(
                student_id=user.id, question_text=text, original_answer=req.originalAnswer,
                description=(req.description or "").strip() or None,
                confirmed_ocr_text=req.confirmedOcrText, attachment_id=files[0].id if files else None,
                tag_ids=[], tag_version=TAG_VERSION,  # 錯因待判定
            )
            Attachment.objects.filter(id__in=[f.id for f in files]).update(problem=p)
        return Response(_summary(p), status=201)
    qs = Problem.objects.filter(student_id=user.id).select_related("unit").order_by("-created_at")
    q = request.query_params
    if q.get("unitId"):
        qs = qs.filter(unit_id=q["unitId"])
    if q.get("status"):
        qs = qs.filter(status=q["status"])
    out = [_summary(p) for p in qs]
    if q.get("tagId"):  # T10：SQLite 不支援 JSON contains，於 Python 端篩選
        out = [o for o in out if q["tagId"] in o["tagIds"]]
    return Response(out)


@api_view(["POST"])
def check_question(request, problem_id):
    user = _me(request)
    p = _own_problem(user, problem_id)
    try:
        gen, reply = services.get_ai().generate_check_question(
            student_id=user.id, problem_text=p.question_text, unit_id=p.unit_id)
    except AiUnavailableError as e:
        from aiclient.client import unavailable_message

        raise ApiException("AI_UNAVAILABLE", unavailable_message(e, "AI 暫時無法出題，請稍後再試")) from None
    except ApiException:
        raise  # 例如每日上限：原訊息直接給學生看
    except Exception:  # noqa: BLE001
        raise ApiException("AI_UNAVAILABLE", "AI 暫時無法出題，請稍後再試")
    unit_id = gen.unitId if gen.unitId and Unit.objects.filter(id=gen.unitId).exists() else p.unit_id
    cq = CheckQuestion.objects.create(
        problem=p, question_text=gen.questionText, correct_answer=normalize_answer(gen.correctAnswer),
        wrong_answers=[w.model_dump() for w in gen.wrongAnswers], unit_id=unit_id, source=reply.mode,
    )
    return Response(CheckQuestionRes(checkQuestionId=cq.id, questionText=cq.question_text, mode=reply.mode).model_dump())


@api_view(["POST"])
def check_attempts(request):
    user = _me(request)
    req = SubmitAttemptReq.model_validate(request.data)
    res = services.submit_attempt(req, user.id)
    return Response(res.model_dump(), status=200 if res.duplicated else 201)


@api_view(["GET"])
def by_submission(request, submission_id):
    user = _me(request)
    a = CheckAttempt.objects.select_related("problem").filter(submission_id=submission_id).first()
    if a is None or a.problem.student_id != user.id:
        return Response(SubmissionStatusRes(found=False, attempt=None).model_dump())
    return Response(SubmissionStatusRes(found=True, attempt=services.to_res(a, False)).model_dump())


@api_view(["GET"])
def my_history(request):
    user = _me(request)
    return Response([i.model_dump() for i in build_history(user.id, request.query_params.get("unitId"))])


@api_view(["POST"])
def understood(request, problem_id):
    user = _me(request)
    req = SelfMarkReq.model_validate(request.data)
    with transaction.atomic():
        p = _own_problem(user, problem_id)
        p = Problem.objects.select_for_update().get(id=p.id)
        p.self_understood_at = timezone.now() if req.understood else None
        p.save(update_fields=["self_understood_at", "updated_at"])
        SelfMarkLog.objects.create(problem=p, action="MARK" if req.understood else "UNMARK")
    return Response(_summary(p))


@api_view(["POST"])
def delete_problem(request, problem_id):
    """學生刪除自己的一道錯題（含照片、對話、檢核紀錄）。只有本人能刪；刪了不能復原。"""
    from core.models import AiConversation, AiMessage

    user = _me(request)
    p = _own_problem(user, problem_id)
    with transaction.atomic():
        keys = [k for k in AiConversation.objects.filter(problem_id=p.id)
                .values_list("maiagent_conversation_id", flat=True) if k]
        AiMessage.objects.filter(student_id=user.id, thread_key__in=keys).delete()
        CheckAttempt.objects.filter(problem_id=p.id).delete()  # 先刪作答（它擋著檢核題）
        p.delete()
    return Response({"deleted": problem_id})

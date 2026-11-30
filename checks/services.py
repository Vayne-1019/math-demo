"""B5 核心：檢核提交（D4）。AI 呼叫在交易外；只有交易成功才回 SAVED。"""
import hashlib
import logging
import time

from django.db import IntegrityError, transaction

from core.auth_api import ApiException
from core.enums import AiVerdict, AssistLevel, CheckResult, ProblemStatus, SaveStatus
from core.models import AssistEvent, CheckAttempt, CheckQuestion, Problem
from core.schemas.ai import AiUnavailableError
from core.schemas.api import SubmitAttemptReq, SubmitAttemptRes

from .answer import normalize_answer, same_answer

log = logging.getLogger(__name__)


def get_ai():
    """B4 完成後由 aiclient.client.get_ai_client() 提供；測試可 patch 這裡。"""
    from aiclient.client import get_ai_client

    return get_ai_client()


def decide_result(answer_correct: bool | None, verdict: str) -> str:
    """D4 判定表。verdict 可為 SOUND/FLAWED/UNCLEAR/AI_ERROR。"""
    if answer_correct is None:
        return CheckResult.UNDETERMINED
    if not answer_correct:
        return CheckResult.FAILED
    if verdict == AiVerdict.SOUND:
        return CheckResult.PASSED
    return CheckResult.PENDING_REVIEW  # FLAWED / UNCLEAR / AI_ERROR


def payload_hash(check_question_id: str, answer: str, reasoning: str) -> str:
    raw = f"{check_question_id}\n{normalize_answer(answer)}\n{reasoning}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def assist_level_for(problem_id: str) -> str:
    kinds = set(AssistEvent.objects.filter(problem_id=problem_id).values_list("kind", flat=True))
    if AssistLevel.AFTER_SOLUTION in kinds:
        return AssistLevel.AFTER_SOLUTION
    if AssistLevel.AFTER_HINT in kinds:
        return AssistLevel.AFTER_HINT
    return AssistLevel.INDEPENDENT


def to_res(a: CheckAttempt, duplicated: bool) -> SubmitAttemptRes:
    return SubmitAttemptRes(
        attemptId=a.id, submissionId=str(a.submission_id), result=a.result, assistLevel=a.assist_level,
        feedback=a.ai_feedback, matchedWrongTag=a.matched_wrong_tag,
        saveStatus=a.save_status, duplicated=duplicated,
    )


def _existing(req: SubmitAttemptReq, student_id: str, phash: str) -> SubmitAttemptRes | None:
    a = CheckAttempt.objects.select_related("problem").filter(submission_id=req.submissionId).first()
    if a is None:
        return None
    if a.problem.student_id != student_id or a.payload_hash != phash:
        raise ApiException("CONFLICT", "這個提交編號已用於不同內容，請重新整理後再送出")
    return to_res(a, True)


def submit_attempt(req: SubmitAttemptReq, student_id: str) -> SubmitAttemptRes:
    cq = CheckQuestion.objects.select_related("problem").filter(id=req.checkQuestionId).first()
    if cq is None or cq.problem.student_id != student_id:
        raise ApiException("NOT_FOUND", "找不到這道檢核題")
    phash = payload_hash(cq.id, req.answer, req.reasoning)
    dup = _existing(req, student_id, phash)
    if dup:
        return dup

    # 程式比對（AI 不能決定答案對錯）
    answer_correct = same_answer(req.answer, cq.correct_answer)
    matched_tag = None
    if not answer_correct:
        for w in cq.wrong_answers or []:
            if same_answer(req.answer, w.get("answer", "")):
                matched_tag = w.get("tagId")
                break

    # AI 評估放在交易外
    verdict, feedback, suggested = AiVerdict.AI_ERROR, None, []
    ai_note = "AI 呼叫失敗"
    try:
        ev, _reply = get_ai().evaluate_reasoning(
            student_id=student_id, question_text=cq.question_text,
            student_answer=normalize_answer(req.answer), reasoning=req.reasoning,
        )
        verdict, feedback, suggested = ev.verdict, ev.feedback, list(ev.suggestedTagIds)
        ai_note = f"AI 評估說明：{verdict}"
    except AiUnavailableError as e:
        ai_note = f"AI 呼叫失敗（{e.code}），待教師覆核"
    except Exception:  # noqa: BLE001 — AI 任何失敗都依 D4 記待覆核，不假裝成功
        log.exception("evaluate_reasoning failed")
        ai_note = "AI 呼叫失敗（未知原因），待教師覆核"

    result = decide_result(answer_correct, verdict)
    ans = normalize_answer(req.answer)
    if answer_correct:
        basis = f"答案正確（{ans}＝{normalize_answer(cq.correct_answer)}）；{ai_note}"
    else:
        basis = f"答案錯誤（學生答 {ans}）；{ai_note}"
    level = assist_level_for(cq.problem_id)

    try:
        with transaction.atomic():
            problem = Problem.objects.select_for_update().get(id=cq.problem_id)
            attempt = CheckAttempt.objects.create(
                problem=problem, check_question=cq, submission_id=req.submissionId, payload_hash=phash,
                student_answer=ans, student_reasoning=req.reasoning, answer_correct=answer_correct,
                ai_verdict=verdict, ai_feedback=feedback, matched_wrong_tag=matched_tag,
                result=result, assist_level=level, basis=basis, save_status=SaveStatus.SAVED,
            )
            if result == CheckResult.PASSED:
                problem.status = ProblemStatus.PASSED_ONCE
                problem.save(update_fields=["status", "updated_at"])
            elif result == CheckResult.PENDING_REVIEW and problem.status != ProblemStatus.PASSED_ONCE:
                problem.status = ProblemStatus.PENDING_REVIEW
                problem.save(update_fields=["status", "updated_at"])
    except IntegrityError:
        # 並發重送：另一個請求已寫入，改回查既有紀錄
        dup = _existing(req, student_id, phash)
        if dup:
            return dup
        raise ApiException("INTERNAL", "保存失敗，請稍後再試")
    except ApiException:
        raise
    except Exception:  # noqa: BLE001
        log.exception("save attempt failed")
        # SQLite 並發會報 database is locked：若其實另一個請求已寫入，回既有紀錄；否則誠實回失敗
        for _ in range(20):
            try:
                dup = _existing(req, student_id, phash)
            except ApiException:
                raise
            except Exception:  # noqa: BLE001
                dup = None
            if dup:
                return dup
            time.sleep(0.1)
        raise ApiException("INTERNAL", "保存失敗，尚未保存，請重試")
    return to_res(attempt, False)

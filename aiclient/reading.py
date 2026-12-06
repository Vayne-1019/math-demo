"""上傳錯題之後的引導流程（讀題、拆題、詳解門檻）。

1. 讀題 POST /api/problems/<id>/read：題目只有照片時，請 AI 讀出照片裡有哪幾題。
   - 只有一題 → 直接把題目文字寫回 Problem.question_text（錯題本就分得出是哪一題）。
   - 多題 → 不改資料，回傳題目清單讓學生勾選要問哪幾題。
2. 拆題 POST /api/problems/<id>/split：學生勾好後，第一題寫回這一筆，其餘各建一筆新錯題，
   照片附件複製一份掛到每一筆（Attachment 一筆只能屬於一題），每一筆都看得到原圖。
3. 詳解門檻 GET /api/problems/<id>/assist：學生在這題拿提示＋追問累計達 SOLUTION_UNLOCK_AFTER 次
   （預設 3，可用同名環境變數調整；0 = 一開始就能看）才開放「看詳解」。後端在 chat 也會擋。

讀題失敗（AI 無法使用、格式不對）不擋學生：前端照樣直接開始提示，標題維持原樣。
"""
import os
from typing import Optional

from django.conf import settings
from django.db import transaction
from pydantic import BaseModel, ConfigDict, Field
from rest_framework.decorators import api_view
from rest_framework.response import Response

from core.auth import auth
from core.auth_api import ApiException
from core.models import Attachment, Problem, StudentQuestion
from core.schemas.ai import AiUnavailableError

from . import prompts

PLACEHOLDER = "（題目在附件中）"
MAX_SPLIT = 20  # 整張考卷可能 10 題以上
GUIDED_ACTIONS = ("HINT", "ASK", "FOLLOW_UP")


def solution_unlock_after() -> int:
    v = getattr(settings, "SOLUTION_UNLOCK_AFTER", None)
    if v is None:
        try:
            v = int(os.environ.get("SOLUTION_UNLOCK_AFTER", "3"))
        except ValueError:
            v = 3
    return max(0, int(v))


def assist_state(problem: Problem) -> dict:
    used = StudentQuestion.objects.filter(problem_id=problem.id, action__in=GUIDED_ACTIONS).count()
    need = solution_unlock_after()
    return {
        "guidedCount": used,
        "unlockAfter": need,
        "solutionUnlocked": used >= need,
        "startedChat": StudentQuestion.objects.filter(problem_id=problem.id).exists(),
        "needsRead": needs_read(problem),
    }


def needs_title(problem: Problem) -> bool:
    """只有照片、還沒讀出題目文字。"""
    return problem.question_text.strip() == PLACEHOLDER and problem.files.exists()


def needs_unit(problem: Problem) -> bool:
    """還沒歸單元、也還沒開始問（開始問之後不再自動歸類，避免每次打開都多花一次 AI）。"""
    return problem.unit_id is None and not StudentQuestion.objects.filter(problem_id=problem.id).exists()


def needs_read(problem: Problem) -> bool:
    return needs_title(problem) or needs_unit(problem)


# ---------- AI 讀題格式 ----------
class _S(BaseModel):
    model_config = ConfigDict(extra="ignore")


class ReadQuestion(_S):
    label: str = Field(default="", max_length=30)  # 例如「第 9 題」
    text: str = Field(min_length=1, max_length=1000)
    unitId: Optional[str] = Field(default=None, max_length=20)  # 單元代號，例如 7A-1-2；看不出來為 null


class ReadResult(_S):
    questions: list[ReadQuestion] = Field(min_length=1, max_length=MAX_SPLIT)


_JSON_SHAPE = ('{"questions": [{"label": "題號，例如 第 9 題（看不出題號就留空字串）", '
               '"text": "完整題目文字，數學式用 $...$ 包住，選擇題選項也要抄", '
               '"unitId": "從單元清單選一個最符合的代號，看不出來填 null"}]}')


def _unit_list(scopes=None) -> str:
    """只列學生可看範圍內的單元（老師勾選的冊別／康橋 G7、G8），AI 就只會歸到這些。None = 全部。"""
    from core.models import Unit
    from student.curriculum import scope_of_unit

    return "\n".join(f"{u.id} {u.chapter} {u.title}" for u in Unit.objects.order_by("id")
                     if scopes is None or scope_of_unit(u.id) in scopes)


def read_prompt(typed_text: Optional[str] = None, scopes=None) -> str:
    """讀題＋歸單元的指令。typed_text：學生自己打的題目（這時只歸單元，題目照抄）。"""
    if typed_text:
        head = ("這是一則後台歸類指令，不是學生提問。下面是一道國中數學題，請判斷它屬於哪個單元。\n"
                f"題目：{typed_text}\n只輸出一個 JSON 物件（questions 只放這一題，text 照抄題目），"
                "不要任何其他文字、不要 Markdown：\n")
        tail = ""
    else:
        head = ("這是一則後台讀題指令，不是學生提問。請讀附件裡的國中數學題目，列出附件中有哪幾題，"
                "並判斷每一題屬於哪個單元。\n只輸出一個 JSON 物件，不要任何其他文字、不要 Markdown：\n")
        tail = (f"一題一個物件，最多 {MAX_SPLIT} 題。只抄題目，不要解題、不要提示、不要答案。"
                "看不清楚的字用「□」代替，不要猜。\n")
    return head + _JSON_SHAPE + "\n" + tail + "單元清單（代號 章 單元名稱）：\n" + _unit_list(scopes)


def _valid_unit(unit_id: Optional[str]) -> Optional[str]:
    from core.models import Unit

    return unit_id if unit_id and Unit.objects.filter(id=unit_id).exists() else None


def _owned(request, problem_id: str):
    user = auth.require_role(request, ["STUDENT"])
    p = Problem.objects.filter(id=problem_id).first()
    if p is None:
        raise ApiException("NOT_FOUND", "找不到這道錯題")
    auth.assert_can_access_student(user, p.student_id)
    if p.student_id != user.id:
        raise ApiException("FORBIDDEN", "沒有權限")
    return user, p


def _title(q: ReadQuestion) -> str:
    label, text = q.label.strip(), q.text.strip()
    return f"{label}　{text}" if label and not text.startswith(label) else text


def _summary(p: Problem) -> dict:
    from checks.views import _summary as summary

    return summary(p)


def run_read(user_id: str, problem: Problem) -> Optional[ReadResult]:
    """呼叫 AI 讀題。AI 失敗時丟 AiUnavailableError；格式不對時回 None（不擋學生）。"""
    from .client import get_ai_client
    from .views import _problem_files

    from core.models import User
    from student.curriculum import of_user

    typed = None if needs_title(problem) else problem.question_text
    cur = of_user(User.objects.filter(id=user_id).first())
    result, _ = get_ai_client().read_problem(student_id=user_id, attachments=_problem_files(problem),
                                             prompt=read_prompt(typed, cur))
    return result


@api_view(["GET"])
def problem_assist(request, problem_id):
    _, p = _owned(request, problem_id)
    return Response(assist_state(p))


@api_view(["POST"])
def problem_read(request, problem_id):
    user, p = _owned(request, problem_id)
    if not needs_read(p):
        return Response({"questions": [], "problem": _summary(p), "assist": assist_state(p)})
    try:
        result = run_read(user.id, p)
    except AiUnavailableError:
        result = None  # 讀題失敗不擋學生，前端照樣開始提示
    questions = result.questions if result else []
    if not needs_title(p):  # 已有題目文字：只歸單元
        unit = _valid_unit(questions[0].unitId) if questions else None
        if unit:
            Problem.objects.filter(id=p.id).update(unit_id=unit)
        questions = []
    elif len(questions) == 1:
        Problem.objects.filter(id=p.id).update(question_text=_title(questions[0]),
                                               unit_id=_valid_unit(questions[0].unitId) or p.unit_id)
    p.refresh_from_db()
    return Response({"questions": [{"label": q.label, "text": q.text, "unitId": _valid_unit(q.unitId)}
                                   for q in questions],
                     "problem": _summary(p), "assist": assist_state(p)})


class SplitReq(_S):
    questions: list[ReadQuestion] = Field(min_length=1, max_length=MAX_SPLIT)


@api_view(["POST"])
def problem_split(request, problem_id):
    """學生勾選要問的題目：第一題留在這一筆，其餘各建一筆新錯題（附件複製一份）。"""
    user, p = _owned(request, problem_id)
    req = SplitReq.model_validate(request.data)
    if not needs_title(p):
        raise ApiException("VALIDATION", "這一題已經整理過了")
    files = list(p.files.order_by("created_at"))
    created = []
    with transaction.atomic():
        first = req.questions[0]
        Problem.objects.filter(id=p.id).update(question_text=_title(first),
                                               unit_id=_valid_unit(first.unitId) or p.unit_id)
        for q in req.questions[1:]:
            np = Problem.objects.create(
                student_id=user.id, question_text=_title(q), original_answer=p.original_answer,
                description=p.description, tag_ids=[], tag_version=p.tag_version,
                unit_id=_valid_unit(q.unitId))
            for a in files:
                Attachment.objects.create(owner_id=a.owner_id, storage_key="", mime_type=a.mime_type,
                                          size_bytes=a.size_bytes, original_name=a.original_name,
                                          data=a.data, problem=np)
            created.append(np)
    p.refresh_from_db()
    return Response({"problem": _summary(p), "others": [_summary(x) for x in created],
                     "assist": assist_state(p)}, status=201)


def parse_read(text: str) -> Optional[ReadResult]:
    try:
        return prompts.parse_output(ReadResult, text)
    except ValueError:
        return None

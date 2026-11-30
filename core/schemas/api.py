"""API 請求／回應格式（主幹維護）。對應 v2 src/contracts/api.ts。

JSON 欄位名稱維持 camelCase，與 v2 相同。DRF view 用法：
    req = ChatReq.model_validate(request.data)       # 失敗 → core.api_error 轉成 VALIDATION
    return Response(ChatRes(...).model_dump())
"""
from typing import Any, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

from core.tags import ERROR_TAG_IDS

from .answer import AnswerInput, ReasoningInput

RoleT = Literal["STUDENT", "TEACHER", "ADMIN"]
CheckResultT = Literal["PASSED", "FAILED", "UNDETERMINED", "PENDING_REVIEW"]
AssistLevelT = Literal["INDEPENDENT", "AFTER_HINT", "AFTER_SOLUTION"]
SaveStatusT = Literal["PENDING", "SAVED", "FAILED"]
ProblemStatusT = Literal["OPEN", "PASSED_ONCE", "PENDING_REVIEW"]
ModeT = Literal["real", "mock"]
ErrorTagId = Literal[ERROR_TAG_IDS]  # type: ignore[valid-type]


class S(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------- 統一錯誤回應 ----------
ErrorCode = Literal[
    "UNAUTHENTICATED", "FORBIDDEN", "NOT_FOUND", "VALIDATION", "CONFLICT",
    "AI_UNAVAILABLE", "RATE_LIMITED", "INTERNAL",
]
ERROR_HTTP_STATUS = {
    "UNAUTHENTICATED": 401, "FORBIDDEN": 403, "NOT_FOUND": 404, "VALIDATION": 400,
    "CONFLICT": 409, "AI_UNAVAILABLE": 503, "RATE_LIMITED": 429, "INTERNAL": 500,
}


class ApiErrorBody(S):
    code: ErrorCode
    message: str


class ApiError(S):
    error: ApiErrorBody


# ---------- 身分 ----------
# POST /api/auth/login
class LoginReq(S):
    loginId: str
    password: str


# GET /api/auth/me
class SessionUser(S):
    id: str
    displayName: str
    role: RoleT
    isDemo: bool


# ---------- 錯題 ----------
# GET /api/problems?unitId=&tagId=&status=   （只回本人）
class AttachmentOut(S):
    id: str
    filename: str
    mimeType: str
    sizeBytes: int
    url: str  # /api/attachments/<id>，讀取時後端再檢查權限


class ProblemSummary(S):
    id: str
    questionText: str
    description: Optional[str] = None  # 問題闡述
    attachments: list[AttachmentOut] = []
    unitId: Optional[str]
    unitTitle: Optional[str]
    tagIds: list[str]
    status: ProblemStatusT
    lastResult: Optional[CheckResultT]
    createdAt: str
    selfUnderstood: bool  # D14：true 時卡片灰階顯示「已理解・曾錯過」，不從列表移除
    selfUnderstoodAt: Optional[str]


# POST /api/problems/<id>/understood
class SelfMarkReq(S):
    understood: bool


# POST /api/problems
class CreateProblemReq(S):
    questionText: str = Field(default="", max_length=500)  # 可空白，但此時必須有附件
    description: Optional[str] = Field(default=None, max_length=2000)  # 問題闡述
    originalAnswer: Optional[str] = Field(default=None, max_length=200)
    attachmentId: Optional[str] = None  # 舊欄位，保留相容
    attachmentIds: list[str] = Field(default=[], max_length=30)  # 先用 POST /api/uploads 上傳取得
    confirmedOcrText: Optional[str] = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _text_or_files(self):
        if not self.questionText.strip() and not (self.confirmedOcrText or "").strip() and not self.attachmentIds and not self.attachmentId:
            raise ValueError("請輸入題目，或上傳題目照片／PDF")
        return self


# ---------- 對話 ----------
# POST /api/problems/<id>/chat
class ChatReq(S):
    message: str = Field(min_length=1, max_length=1000)
    action: Literal["ASK", "HINT", "SOLUTION", "FOLLOW_UP"]
    stuckStep: Optional[str] = Field(default=None, max_length=100)


class CitationOut(S):
    title: str
    ref: Optional[str] = None


class ChatRes(S):
    html: str  # 已清理
    citations: list[CitationOut]
    mode: ModeT


# ---------- 檢核 ----------
# POST /api/problems/<id>/check-question   → 只回題目，不含答案
class CheckQuestionRes(S):
    checkQuestionId: str
    questionText: str
    mode: ModeT


# POST /api/check-attempts
class SubmitAttemptReq(S):
    submissionId: UUID  # 前端產生；重送時沿用
    checkQuestionId: str
    answer: AnswerInput
    reasoning: ReasoningInput


class SubmitAttemptRes(S):
    attemptId: str
    submissionId: str
    result: CheckResultT
    assistLevel: AssistLevelT
    feedback: Optional[str]  # AI 回饋或錯誤答案對應說明
    matchedWrongTag: Optional[ErrorTagId]
    saveStatus: SaveStatusT  # 只有寫入成功才會是 SAVED
    duplicated: bool  # true = 同一提交重送，回傳既有紀錄


# GET /api/check-attempts/by-submission/<submissionId>  → 逾時後先查狀態
class SubmissionStatusRes(S):
    found: bool
    attempt: Optional[SubmitAttemptRes]


# ---------- 本人歷史 ----------
# GET /api/me/history?unitId=
class HistoryItem(S):
    unitId: Optional[str]
    tagId: Optional[str]
    count: int
    lastDate: str
    lastResult: Optional[CheckResultT]
    lastAssistLevel: Optional[AssistLevelT]
    problemIds: list[str] = Field(max_length=5)


# ---------- 影片推薦 ----------
# GET /api/me/video-recommendations
class VideoRecommendation(S):
    unitId: str
    unitTitle: str
    title: str
    url: HttpUrl
    isDemo: bool
    isEgg: bool = False
    reason: str


VIDEO_TRIGGER = {"min_problems_in_unit": 2, "on_failed_check": True, "exclude_self_understood": True}


# ---------- 教師 ----------
class TagCount(S):
    tagId: str
    count: int


class RepeatedError(S):
    studentId: str
    tagId: str
    count: int


class ResultByAssist(S):
    assistLevel: AssistLevelT
    result: CheckResultT
    count: int


class SelfMarkedWithoutPass(S):
    studentId: str
    problemId: str
    markedAt: str


# GET /api/teacher/classes/<classId>/summary
class ClassSummary(S):
    classId: str
    problemCount: int
    pendingReviewCount: int
    tagCounts: list[TagCount]
    repeatedErrors: list[RepeatedError]
    resultsByAssist: list[ResultByAssist]
    topTagsThisWeek: list[TagCount] = Field(max_length=3)
    # D14：自評已理解，但沒有任何一次 PASSED 檢核 → 提醒老師關心
    selfMarkedWithoutPass: list[SelfMarkedWithoutPass]
    isDemoData: bool


# POST /api/teacher/reviews
class ReviewReq(S):
    target: Literal["problem", "attempt"]
    id: str
    field: Literal["unitId", "tagIds", "result"]
    value: Any
    note: Optional[str] = Field(default=None, max_length=200)


# GET /api/teacher/students/<studentId>/parent-summary.pdf
# ---------- 管理 ----------
# GET /api/admin/usage?from=&to=   用量 None 時前端顯示「未取得」

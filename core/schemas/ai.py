"""AI 結構化輸出與 AI 用戶端介面（主幹維護）。對應 v2 src/contracts/ai.ts。"""
from dataclasses import dataclass, field
from typing import Literal, Optional, Protocol

from pydantic import BaseModel, ConfigDict, Field

from core.tags import ERROR_TAG_IDS

from .answer import AnswerInput

ErrorTagId = Literal[ERROR_TAG_IDS]  # type: ignore[valid-type]


class _Camel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class WrongAnswer(_Camel):
    answer: AnswerInput
    tagId: ErrorTagId
    explanation: str = Field(max_length=120)  # 例：「把 −4＋7 當成同號相加」


class GeneratedCheckQuestion(_Camel):
    """後端隱藏呼叫：請 AI 出一題同類題（D3）。AI 必須只輸出此 JSON。"""

    questionText: str = Field(min_length=1, max_length=300)
    correctAnswer: AnswerInput
    unitId: Optional[str]
    wrongAnswers: list[WrongAnswer] = Field(max_length=5)


class ReasoningEvaluation(_Camel):
    """後端隱藏呼叫：請 AI 評估學生的一句話說明（D4）。AI 必須只輸出此 JSON。"""

    verdict: Literal["SOUND", "FLAWED", "UNCLEAR"]
    feedback: str = Field(max_length=200)  # 給學生看，不得包含新題答案
    suggestedTagIds: list[ErrorTagId] = Field(max_length=3)


# ---------- AI 用戶端統一介面（B4 實作 real 與 mock 兩版） ----------
@dataclass
class Citation:
    title: str
    ref: Optional[str] = None


@dataclass
class Usage:
    # 平台沒給就是 None，不得填 0
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    credits: Optional[float] = None
    model: Optional[str] = None


@dataclass
class AiReply:
    text: str  # 未清理的原文；顯示前必須清理 HTML
    latency_ms: int
    mode: Literal["real", "mock"]
    citations: list[Citation] = field(default_factory=list)  # 平台未提供時為空清單
    usage: Usage = field(default_factory=Usage)
    conversation_id: Optional[str] = None  # chat() 才有；MaiAgent 回應的 conversationId


class AiClient(Protocol):
    def chat(self, *, student_id: str, conversation_id: Optional[str], message: str,
             context: Optional[str] = None) -> AiReply: ...

    def generate_check_question(self, *, student_id: str, problem_text: str,
                                unit_id: Optional[str]) -> tuple[GeneratedCheckQuestion, AiReply]: ...

    def evaluate_reasoning(self, *, student_id: str, question_text: str, student_answer: str,
                           reasoning: str) -> tuple[ReasoningEvaluation, AiReply]: ...


class AiUnavailableError(Exception):
    """AI 失敗時丟出，呼叫端依 D4 處理（待覆核），不得假裝成功。"""

    def __init__(self, code: str, message: str, detail: Optional[str] = None):
        super().__init__(message)
        self.code = code  # 例：TIMEOUT、HTTP_5XX、BAD_OUTPUT、NO_API_KEY
        self.detail = detail  # 平台回的錯誤原文（例如 usage limits），只寫進管理者用量紀錄，不給學生看

"""提示詞（隱藏呼叫與聊天）與 AI 輸出解析。"""
import json
import re
from typing import Optional, TypeVar

from pydantic import BaseModel, ValidationError

from core.schemas.ai import AiUnavailableError
from core.tags import ERROR_TAGS

T = TypeVar("T", bound=BaseModel)

_TAG_LIST = "、".join(f"{t['id']}（{t['label']}）" for t in ERROR_TAGS)

ACTION_INSTRUCTIONS = {
    "ASK": "請先釐清學生卡在哪裡，不要直接給答案。",
    "HINT": "請只給「提示」：引導思考方向，**不得直接說出最終答案**，也不要寫出完整算式結果。",
    "SOLUTION": "請給完整詳解，可用數線說明，數學式請用 $...$ 包住（根號寫 $\\sqrt{5}$，不要寫 \\sqrt(5)）。",
    "FOLLOW_UP": "請針對學生的追問回答，仍以引導為主，不要主動公布與本題無關的答案。",
}


MATH_INPUT_NOTE = ("學生是國中生，數學式可能用鍵盤寫法或中文念法，例如 2^7（2 的 7 次方）、-1/7 或「負七分之一」、"
                   "(-7)^3、3*4 或 3x4（乘）、sqrt(2) 或 √2、2 1/3（帶分數）。請照意思理解，不要糾正或要求改寫格式；"
                   "真的看不出意思時才簡短確認。"
                   "你自己回覆時，數學式一律用 $...$ 包住的 LaTeX，例如 $\\sqrt{5}$、$2^{7}$、$-\\frac{1}{7}$，"
                   "不要寫成 \\sqrt(5) 或 sqrt(5)。")


def chat_message(action: str, message: str, stuck_step: Optional[str]) -> str:
    parts = [ACTION_INSTRUCTIONS.get(action, "")]
    if action in ("ASK", "FOLLOW_UP"):
        parts.append(MATH_INPUT_NOTE)
    if stuck_step:
        parts.append(f"學生表示卡在：{stuck_step}")
    parts.append(f"學生訊息：{message}")
    return "\n".join(p for p in parts if p)


def chat_context(problem_text: str, history_summary: str, description: Optional[str] = None,
                 has_files: bool = False) -> str:
    ctx = f"【本題】{problem_text}"
    if has_files and "題目在附件中" not in problem_text:
        ctx += "\n（附件照片裡可能還有別的題目，只討論【本題】這一題）"
    if description:
        ctx += f"\n【學生說自己卡在】{description}"
    if history_summary:
        ctx += f"\n【此學生過去紀錄摘要】{history_summary}"
    return ctx


def generate_check_prompt(problem_text: str, unit_id: Optional[str]) -> str:
    return (
        "你是國中數學出題助手。請依下列原題，出一題「同單元、同觀念、不同數字」的新題。\n"
        f"原題：{problem_text}\n單元：{unit_id or '未知'}\n"
        "只輸出一個 JSON 物件，不要任何其他文字，欄位如下：\n"
        '{"questionText": "題目", "correctAnswer": "整數或分數，如 -3 或 5/2", '
        '"unitId": "單元代號或 null", "wrongAnswers": [{"answer": "常見錯誤答案", '
        '"tagId": "錯因標籤", "explanation": "一句話說明錯因（120 字內）"}]}\n'
        "wrongAnswers 請提供 2～3 個常見錯誤答案，tagId 只能從以下清單選：" + _TAG_LIST + "。"
    )


def evaluate_prompt(question_text: str, student_answer: str, reasoning: str) -> str:
    return (
        "你是國中數學老師助手。請評估學生對下題的「一句話說明」是否合理。\n"
        f"題目：{question_text}\n學生答案：{student_answer}\n學生說明：{reasoning}\n"
        "只輸出一個 JSON 物件，不要任何其他文字：\n"
        '{"verdict": "SOUND|FLAWED|UNCLEAR", "feedback": "給學生的回饋（200 字內）", '
        '"suggestedTagIds": []}\n'
        "feedback 不得透露本題以外的新題答案。suggestedTagIds 最多 3 個，只能從以下清單選：" + _TAG_LIST + "。"
    )


_FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL | re.IGNORECASE)


def strip_fence(text: str) -> str:
    m = _FENCE.match(text)
    return m.group(1) if m else text.strip()


def parse_output(model: type[T], text: str) -> T:
    """不合格丟 ValueError（呼叫端決定是否重試）。"""
    try:
        return model.model_validate_json(strip_fence(text))
    except (ValidationError, json.JSONDecodeError) as e:
        raise ValueError(str(e)) from e


def call_with_retry(model: type[T], ask):
    """ask() → AiReply。輸出不合格重試 1 次（同步），仍失敗丟 BAD_OUTPUT。"""
    last = None
    for _ in range(2):
        reply = ask()
        try:
            return parse_output(model, reply.text), reply
        except ValueError as e:
            last = e
    raise AiUnavailableError("BAD_OUTPUT", f"AI 輸出格式不符（已重試 1 次）：{str(last)[:120]}")

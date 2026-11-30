"""D5：作答格式 — 整數、負數、分數。例：-3、5、5/2、-7/4。（主幹維護）

實作要求（B5 負責 checks/answer.py，並寫單元測試）：
  normalize_answer("10/4") == normalize_answer("5/2") == "5/2"
  normalize_answer("-6/3") == "-2"；分母為 0 拒絕（丟 ValueError）
"""
import re
from typing import Annotated

from pydantic import AfterValidator, StringConstraints

# 注意：用 [0-9] 而不是 \d，因為 Python 的 \d 會接受全形數字等 Unicode 數字。
ANSWER_PATTERN = re.compile(r"^-?[0-9]{1,6}(/[1-9][0-9]{0,5})?$")
ANSWER_MESSAGE = "請輸入整數或分數，例如 -3 或 5/2"
REASONING_MESSAGE = "請用一句話說明你的想法（至少 4 個字）"


def _check_answer(v: str) -> str:
    if not ANSWER_PATTERN.match(v):
        raise ValueError(ANSWER_MESSAGE)
    return v


def _check_reasoning(v: str) -> str:
    if len(v) < 4:
        raise ValueError(REASONING_MESSAGE)
    return v


AnswerInput = Annotated[str, StringConstraints(strip_whitespace=True), AfterValidator(_check_answer)]
ReasoningInput = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=200), AfterValidator(_check_reasoning)
]

NormalizedAnswer = str

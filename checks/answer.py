"""D5 答案正規化：整數、負數、分數；約分、符號統一、分母 0 拒絕。"""
from fractions import Fraction

from core.schemas.answer import ANSWER_PATTERN


def normalize_answer(raw: str) -> str:
    """'10/4' → '5/2'；'-6/3' → '-2'；'3/0' 或格式不合 → ValueError。"""
    s = (raw or "").strip()
    if "/" in s:
        _, _, den = s.partition("/")
        if den.strip("0") == "" or not den.isascii():
            raise ValueError("分母不可為 0")
    if not ANSWER_PATTERN.match(s):
        raise ValueError("請輸入整數或分數，例如 -3 或 5/2")
    f = Fraction(s)  # 自動約分，負號只留在分子
    return str(f.numerator) if f.denominator == 1 else f"{f.numerator}/{f.denominator}"


def same_answer(a: str, b: str) -> bool:
    try:
        return normalize_answer(a) == normalize_answer(b)
    except ValueError:
        return False

"""重點卡走 MaiAgent（CARD_MODE=maiagent）——面試展示期間省 Claude 額度。

- 送到另一個 MaiAgent 助理「重點卡助理」（MAIAGENT_CARD_CHATBOT_ID），和對話助理共用 MAIAGENT_API_KEY。
  角色指令在平台上設定，內容見 docs/maiagent_card_agent_prompt.md。
- 送的資料和 Claude 版相同（student.cards.build_prompt：錯題、錯因、卡住點、提問），每次開新對話。
- 回覆先去掉 ```json 包裝與前後文字，再檢查結構；不合格重試 1 次，仍失敗丟 BAD_OUTPUT。
  之後照舊由 student.cards.sanitize 截斷長度、限 6 格、圖形只收白名單參數（不合法改文字）。
- 失敗時預設「不」改用 Claude（使用者要省 Claude 額度）；CARD_FALLBACK_CLAUDE=true 才會退回 Claude。

設定讀取：config/settings.py 屬主幹不可改，這三個值先從 settings（若主幹日後加上）或環境變數讀。
"""
import json
import os
from typing import Optional

from django.conf import settings

from core.schemas.ai import AiReply, AiUnavailableError

from .real import RealAiClient

CARD_REMINDER = "\n\n（請只輸出一個 JSON 物件，格式依你的角色指令，不要任何其他文字。）"


def _cfg(name: str, default: str = "") -> str:
    v = getattr(settings, name, None)
    return str(v) if v is not None else os.environ.get(name, default)


def card_mode() -> str:
    return _cfg("CARD_MODE", "claude").strip().lower() or "claude"


def fallback_to_claude() -> bool:
    return _cfg("CARD_FALLBACK_CLAUDE", "false").strip().lower() in ("1", "true", "yes", "on")


def extract_json_object(text: str) -> dict:
    """去掉 ```json 包裝與前後說明文字，取出第一個完整的 JSON 物件；取不到丟 ValueError。"""
    t = (text or "").strip()
    if "```" in t:
        parts = t.split("```")
        if len(parts) >= 3:
            t = parts[1]
            if t[:4].lower() == "json":
                t = t[4:]
    start = t.find("{")
    if start < 0:
        raise ValueError("沒有 JSON 物件")
    obj, _ = json.JSONDecoder().raw_decode(t[start:])
    if not isinstance(obj, dict):
        raise ValueError("不是 JSON 物件")
    return obj


def check_card(obj: dict) -> None:
    """最低限度的結構檢查（違反就算不合格，觸發重試）；細節長度、圖形交給 cards.sanitize。"""
    if not isinstance(obj.get("title"), str) or not obj["title"].strip():
        raise ValueError("缺 title")
    secs = obj.get("sections")
    if not isinstance(secs, list) or not secs:
        raise ValueError("sections 必須是非空陣列")
    ok = [s for s in secs if isinstance(s, dict) and s.get("type") in ("rule", "compare", "figure")]
    if not ok:
        raise ValueError("sections 沒有合法的 type（rule／compare／figure）")
    for key in ("banner", "pitfalls"):
        if key in obj and not isinstance(obj[key], list):
            raise ValueError(f"{key} 必須是陣列")


class MaiAgentCardClient(RealAiClient):
    mode = "real"

    def __init__(self, api_key: Optional[str] = None, chatbot_id: Optional[str] = None, **kwargs):
        cid = chatbot_id if chatbot_id is not None else _cfg("MAIAGENT_CARD_CHATBOT_ID")
        if not cid:
            raise AiUnavailableError("NO_API_KEY", "CARD_MODE=maiagent 但 MAIAGENT_CARD_CHATBOT_ID 未設定")
        super().__init__(api_key=api_key, chatbot_id=cid, **kwargs)

    def make_card(self, *, student_id: str, prompt: str):
        last = None
        for _ in range(2):
            reply: AiReply = self._post(prompt + CARD_REMINDER, None)
            try:
                obj = extract_json_object(reply.text)
                check_card(obj)
            except ValueError as e:
                last = e
                continue
            reply.usage.model = reply.usage.model or "maiagent-card"
            return obj, reply
        raise AiUnavailableError("BAD_OUTPUT", f"重點卡助理的輸出格式不符（已重試 1 次）：{str(last)[:120]}")


def make_card(inner, *, student_id: str, prompt: str, card_client=None):
    """依 CARD_MODE 決定重點卡給誰做。inner＝目前 AI_MODE 的 client（claude 模式就是 Claude）。"""
    if card_mode() != "maiagent":
        return inner.make_card(student_id=student_id, prompt=prompt)
    try:
        c = card_client or MaiAgentCardClient()
        return c.make_card(student_id=student_id, prompt=prompt)
    except AiUnavailableError:
        if fallback_to_claude() and settings.ANTHROPIC_API_KEY:
            from .claude import ClaudeAiClient

            return ClaudeAiClient().make_card(student_id=student_id, prompt=prompt)
        raise

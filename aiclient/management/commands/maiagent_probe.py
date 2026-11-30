"""手動指令：送一則測試訊息給 MaiAgent，只印出回應的「欄位名稱結構」（不含金鑰、不含完整內容）。

用法：AI_MODE=real 並在 .env 填好金鑰後執行  uv run python manage.py maiagent_probe
"""
import httpx
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from aiclient.real import TIMEOUT_SECONDS


def shape(v, depth=0):
    """只回傳結構與型別，不回傳內容值。"""
    if isinstance(v, dict):
        return {k: shape(x, depth + 1) for k, x in v.items()} if depth < 4 else "dict"
    if isinstance(v, list):
        return [shape(v[0], depth + 1)] if v and depth < 4 else f"list[{len(v)}]"
    return type(v).__name__


class Command(BaseCommand):
    help = "送一則測試訊息給 MaiAgent，印出回應欄位結構（不印金鑰與完整內容）"

    def handle(self, *args, **opts):
        if not settings.MAIAGENT_API_KEY or not settings.MAIAGENT_CHATBOT_ID:
            raise CommandError("MAIAGENT_API_KEY 或 MAIAGENT_CHATBOT_ID 未設定")
        url = f"{settings.MAIAGENT_BASE_URL.rstrip('/')}/chatbots/{settings.MAIAGENT_CHATBOT_ID}/completions/"
        body = {"conversation": None,
                "message": {"content": "你好，請回覆「收到」。", "attachments": [],
                            "metadata": {"timezone": "Asia/Taipei"}, "queryMetadata": {}},
                "isStreaming": False}
        try:
            r = httpx.post(url, json=body, timeout=TIMEOUT_SECONDS,
                           headers={"Authorization": f"Api-Key {settings.MAIAGENT_API_KEY}"})
        except httpx.HTTPError as e:
            raise CommandError(f"連線失敗：{type(e).__name__}")
        self.stdout.write(f"HTTP {r.status_code}")
        try:
            self.stdout.write(str(shape(r.json())))
        except ValueError:
            self.stdout.write("回應不是 JSON")
        self.stdout.write("請把上面的欄位結構貼進 docs/maiagent-integration-notes.md（附日期）。")

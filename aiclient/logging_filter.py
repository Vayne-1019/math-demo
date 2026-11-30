"""日誌遮蔽：任何日誌訊息中的 MaiAgent 金鑰與 Authorization 內容都換成 ***。"""
import logging
import re

_AUTH_RE = re.compile(r"(?i)(authorization['\"]?\s*[:=]\s*['\"]?)(api-key\s+)?[^\s'\",}]+")
_APIKEY_RE = re.compile(r"(?i)(api-key\s+)[^\s'\",}]+")


def redact(text: str, secrets: list[str]) -> str:
    for s in secrets:
        if s:
            text = text.replace(s, "***")
    text = _AUTH_RE.sub(r"\1***", text)
    return _APIKEY_RE.sub(r"\1***", text)


class RedactSecretsFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        from django.conf import settings

        secrets = [settings.MAIAGENT_API_KEY, settings.MAIAGENT_CHATBOT_ID]
        record.msg = redact(record.getMessage(), secrets)
        record.args = None
        return True

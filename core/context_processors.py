from django.conf import settings


def flags(request):
    """模板共用旗標。只放非機密值；金鑰與 chatbot_id 不得進模板。"""
    return {"AI_MODE": settings.AI_MODE, "IS_MOCK": settings.AI_MODE == "mock", "CURRENT_USER": _current_user(request),
            "AI_MODE_LABEL": _mode_label(), "AI_USER_DAILY_LIMIT": settings.AI_USER_DAILY_LIMIT,
            "HAS_DEMO": _has_demo()}


def _mode_label() -> str:
    """頁尾小字：目前 AI 模式（面試時方便說明）。只顯示模型名稱，不含任何金鑰。"""
    mode = settings.AI_MODE
    if mode == "claude":
        return f"Claude（{settings.CLAUDE_MODEL}）" + ("" if settings.ANTHROPIC_API_KEY else "・尚未設定金鑰")
    if mode in ("real", "maiagent"):
        return "MaiAgent" + ("" if settings.MAIAGENT_API_KEY else "・尚未設定金鑰")
    return "模擬（不是真的 AI）"


def _current_user(request):
    """頁首顯示「誰登入中＋登出」用；未登入回 None。"""
    from core.auth import auth
    from core.auth_api import ApiException

    try:
        return auth.require_user(request)
    except ApiException:
        return None


def _has_demo() -> bool:
    """有示範帳號（正式展示站／showcase）才顯示「展示資料」標籤；真實學生的教學站不顯示。"""
    from core.models import User

    return User.objects.filter(is_demo=True).exists()

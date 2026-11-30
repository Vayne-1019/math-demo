from django.conf import settings


def flags(request):
    """模板共用旗標。只放非機密值；金鑰與 chatbot_id 不得進模板。"""
    return {"AI_MODE": settings.AI_MODE, "IS_MOCK": settings.AI_MODE != "real", "CURRENT_USER": _current_user(request)}


def _current_user(request):
    """頁首顯示「誰登入中＋登出」用；未登入回 None。"""
    from core.auth import auth
    from core.auth_api import ApiException

    try:
        return auth.require_user(request)
    except ApiException:
        return None

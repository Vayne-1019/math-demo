from django.conf import settings


def flags(request):
    """模板共用旗標。只放非機密值；金鑰與 chatbot_id 不得進模板。"""
    return {"AI_MODE": settings.AI_MODE, "IS_MOCK": settings.AI_MODE != "real"}

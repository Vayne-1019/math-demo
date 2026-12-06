"""錯題卡的 API 與頁面。權限：學生只能看自己的；老師只能看自己班學生的；管理者都可以。"""
from django.shortcuts import redirect, render
from rest_framework.decorators import api_view
from rest_framework.response import Response

from aiclient.client import get_ai_client, unavailable_message
from core.auth import auth
from core.auth_api import ApiException
from core.models import Problem, StudyCard, Unit
from core.schemas.ai import AiUnavailableError

from . import card_status, cards


@api_view(["POST"])
def generate_card(request):
    """POST /api/me/study-cards {unitId?}：依這位學生的錯題與提問產生（或重新產生）一張錯題卡。計入每日 AI 上限。"""
    user = auth.require_role(request, ["STUDENT"])
    unit_id = (request.data or {}).get("unitId") or None
    if unit_id and not Problem.objects.filter(student_id=user.id, unit_id=unit_id).exists():
        raise ApiException("VALIDATION", "這個單元你還沒有錯題，先問幾題再來整理")
    status = {r["unit"].id: r for r in card_status.unit_status(user.id)}
    if unit_id and status.get(unit_id, {}).get("state") == "fresh":  # 沒有新錯題：不呼叫 AI、不扣額度
        k = status[unit_id]["card"]
        return Response({"upToDate": True, "id": k.id, "url": f"/cards/{k.id}", "message": card_status.FRESH_MESSAGE})
    unit_id = unit_id or cards.pick_unit(user.id)
    if not unit_id and any(r["state"] == "fresh" for r in status.values()):
        return Response({"upToDate": True, "url": "/student/cards", "message": card_status.ALL_FRESH_MESSAGE})
    if not unit_id or not Unit.objects.filter(id=unit_id).exists():
        raise ApiException("VALIDATION", "還沒有可以整理的錯題（錯題要先有單元）。先問幾題再來整理錯題卡吧")
    prompt = cards.build_prompt(user.id, unit_id)
    try:
        raw, reply = get_ai_client().make_card(student_id=user.id, prompt=prompt)
    except AiUnavailableError as e:
        raise ApiException("AI_UNAVAILABLE", unavailable_message(e, "AI 暫時無法整理錯題卡，請稍後再試")) from None
    data = cards.sanitize(raw)
    if not data["sections"]:
        raise ApiException("AI_UNAVAILABLE", "AI 這次整理得不完整，請再按一次")
    card, _ = StudyCard.objects.update_or_create(
        student_id=user.id, unit_id=unit_id,
        defaults={"data": data, "source": "mock" if reply.mode == "mock" else
                  ("maiagent" if (reply.usage.model or "").startswith("maiagent") else "claude"),
                  "model": reply.usage.model or ""})
    return Response({"id": card.id, "url": f"/cards/{card.id}"}, status=201)


def _viewer(request):
    try:
        return auth.require_user(request), None
    except ApiException:
        return None, redirect("/login")


def card_page(request, card_id):
    user, resp = _viewer(request)
    if resp:
        return resp
    card = StudyCard.objects.select_related("student", "unit").filter(id=card_id).first()
    if card is None:
        return render(request, "student/card_missing.html", status=404)
    try:
        auth.assert_can_access_student(user, card.student_id)  # 本人／同班老師／管理者
    except ApiException:
        return render(request, "student/card_missing.html", status=403)
    return render(request, "student/card.html", {
        "card": card, "c": cards.for_template(card.data), "is_owner": user.id == card.student_id})


def my_cards_page(request):
    user, resp = _viewer(request)
    if resp:
        return resp
    if user.role != "STUDENT":
        return redirect("/login?as=student")
    from .views import _ctx

    mine = StudyCard.objects.filter(student_id=user.id).select_related("unit").order_by("-updated_at")
    return render(request, "student/cards.html", _ctx(unit_user=user, cards=mine, unit_rows=card_status.unit_status(user.id)))

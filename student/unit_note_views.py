"""「單元重點」頁面：任何登入的人都能看（內容是通用的，沒有學生資料）。不呼叫 AI。"""
from django.shortcuts import redirect, render

from core.auth import auth
from core.auth_api import ApiException

from . import cards, unit_notes_data as data


def _viewer(request):
    try:
        return auth.require_user(request), None
    except ApiException:
        return None, redirect("/login")


def unit_notes_index(request):
    user, resp = _viewer(request)
    if resp:
        return resp
    from .curriculum import CURRICULA, of_user
    from .views import _ctx

    # 學生只看到老師勾選的範圍（沒勾 = 全部）；老師可用 ?c=G7 切換三套
    if user.role == "STUDENT":
        cat, tabs = data.catalog(scopes=of_user(user)), []
    else:
        cur = request.GET.get("c") if request.GET.get("c") in dict(CURRICULA) else "TW"
        cat = data.catalog(cur)
        tabs = [{"id": k, "label": v, "on": k == cur} for k, v in CURRICULA]
    return render(request, "student/unit_notes.html", _ctx(catalog=cat, tabs=tabs))


def unit_note_page(request, unit_id):
    user, resp = _viewer(request)
    if resp:
        return resp
    note = data.notes().get(unit_id)
    if note is None:
        return render(request, "student/unit_note_missing.html", status=404)
    from .views import _ctx

    from .curriculum import of_unit

    ids = data.ordered_ids_in(of_unit(unit_id))
    i = ids.index(unit_id)
    nb = lambda j: ({"id": ids[j], "title": data.notes()[ids[j]]["title"]} if 0 <= j < len(ids) else None)  # noqa: E731
    total = len(note["cards"])
    rendered = [{"c": cards.for_template(c), "dom_id": f"study-card-{k}", "n": k, "total": total}
                for k, c in enumerate(note["cards"], 1)]
    return render(request, "student/unit_note.html", _ctx(note=note, cards=rendered, related=data.related(note), prev=nb(i - 1), next=nb(i + 1)))

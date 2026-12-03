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
    from .views import _ctx

    return render(request, "student/unit_notes.html", _ctx(catalog=data.catalog()))


def unit_note_page(request, unit_id):
    user, resp = _viewer(request)
    if resp:
        return resp
    note = data.notes().get(unit_id)
    if note is None:
        return render(request, "student/unit_note_missing.html", status=404)
    from .views import _ctx

    ids = data.ordered_ids()
    i = ids.index(unit_id)
    nb = lambda j: ({"id": ids[j], "title": data.notes()[ids[j]]["title"]} if 0 <= j < len(ids) else None)  # noqa: E731
    total = len(note["cards"])
    rendered = [{"c": cards.for_template(c), "dom_id": f"study-card-{k}", "n": k, "total": total}
                for k, c in enumerate(note["cards"], 1)]
    return render(request, "student/unit_note.html", _ctx(note=note, cards=rendered, prev=nb(i - 1), next=nb(i + 1)))

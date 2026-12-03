"""「我的錯題卡」每個單元的狀態：還沒整理／有新錯題／已整理。
比對這位學生在該單元的錯題「建立、更新時間」和那張卡的生成時間；沒有新東西就不必再花 AI 額度。"""
from core.models import Problem, StudyCard

FRESH_MESSAGE = "這個單元最近已經整理過，沒有新的錯題喔"
ALL_FRESH_MESSAGE = "每個有錯題的單元都已經整理過，沒有新的錯題喔"


def unit_status(student_id: str) -> list:
    """回傳每個「有錯題」的單元：
    {unit, total, new, changed, state("none"|"stale"|"fresh"), card, label}
    new＝卡片生成後才新增的錯題；changed＝卡片生成後才被更新的舊錯題。排序：需要整理的在前。"""
    cards = {c.unit_id: c for c in StudyCard.objects.filter(student_id=student_id)}
    rows = {}
    for p in Problem.objects.filter(student_id=student_id, unit__isnull=False).select_related("unit"):
        r = rows.setdefault(p.unit_id, {"unit": p.unit, "total": 0, "new": 0, "changed": 0, "card": cards.get(p.unit_id)})
        r["total"] += 1
        card = r["card"]
        if card is None:
            continue
        if p.created_at > card.updated_at:
            r["new"] += 1
        elif p.updated_at > card.updated_at:
            r["changed"] += 1
    out = []
    for r in rows.values():
        if r["card"] is None:
            r["state"], r["label"] = "none", f"還沒整理（{r['total']} 題錯題）"
        elif r["new"] or r["changed"]:
            r["state"] = "stale"
            parts = ([f"{r['new']} 題新錯題"] if r["new"] else []) + ([f"{r['changed']} 題錯題有更新"] if r["changed"] else [])
            r["label"] = "有 " + "、".join(parts)
        else:
            r["state"], r["label"] = "fresh", "已整理"
        out.append(r)
    order = {"stale": 0, "none": 1, "fresh": 2}
    out.sort(key=lambda r: (order[r["state"]], -(r["new"] + r["changed"] or r["total"]), r["unit"].id))
    return out

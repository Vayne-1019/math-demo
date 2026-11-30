"""本人歷史彙總（B5）。summary_text 提供 B4 當對話背景。"""
from core.models import CheckAttempt, Problem
from core.schemas.api import HistoryItem
from core.tags import ERROR_TAGS, UNDETERMINED_LABEL

_TAG_LABEL = {t["id"]: t["label"] for t in ERROR_TAGS}


def build_history(student_id: str, unit_id: str | None = None) -> list[HistoryItem]:
    problems = Problem.objects.filter(student_id=student_id).order_by("-created_at")
    if unit_id:
        problems = problems.filter(unit_id=unit_id)
    groups: dict[tuple, list[Problem]] = {}
    for p in problems:
        for tag in (p.tag_ids or [None]):
            groups.setdefault((p.unit_id, tag), []).append(p)
    items = []
    for (uid, tag), plist in groups.items():
        ids = [p.id for p in plist]
        last = CheckAttempt.objects.filter(problem_id__in=ids).order_by("-created_at").first()
        last_date = max([p.created_at for p in plist] + ([last.created_at] if last else []))
        items.append(HistoryItem(
            unitId=uid, tagId=tag, count=len(plist), lastDate=last_date.isoformat(),
            lastResult=last.result if last else None,
            lastAssistLevel=last.assist_level if last else None,
            problemIds=ids[:5],
        ))
    items.sort(key=lambda i: i.lastDate, reverse=True)
    return items


def summary_text(student_id: str) -> str:
    items = build_history(student_id)
    if not items:
        return "這位學生目前沒有錯題紀錄。"
    lines = []
    for i in items[:10]:
        tag = _TAG_LABEL.get(i.tagId, UNDETERMINED_LABEL) if i.tagId else UNDETERMINED_LABEL
        res = f"，最近檢核：{i.lastResult}" if i.lastResult else ""
        lines.append(f"- 單元 {i.unitId or '待確認'}／{tag}：{i.count} 題{res}")
    return "學生過去錯題摘要：\n" + "\n".join(lines)

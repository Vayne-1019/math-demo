"""單元重點卡：事先整理好的通用內容（fixtures/unit-notes.json），不含任何學生資料。
直接讀檔，不呼叫 AI、不扣每日額度；檔案隨程式部署，不需要在建置時另外載入。"""
import json
from functools import lru_cache
from pathlib import Path

from django.conf import settings

PATH = Path(settings.BASE_DIR) / "fixtures" / "unit-notes.json"
GRADES = {"7A": "一上", "7B": "一下", "8A": "二上", "8B": "二下", "9A": "三上", "9B": "三下",
          "G7": "康橋 G7", "G8": "康橋 G8"}


def _key(unit_id: str):
    return [int(x) if x.isdigit() else x for x in unit_id.replace("-", " ").split()]


@lru_cache(maxsize=1)
def notes() -> dict:
    try:
        return json.loads(PATH.read_text("utf-8"))["notes"]
    except (OSError, ValueError, KeyError):
        return {}


def ordered_ids() -> list:
    return sorted(notes(), key=lambda i: (list(GRADES).index(i[:2]) if i[:2] in GRADES else 99, _key(i[3:])))


def ordered_ids_in(curriculum: str) -> list:
    """同一套教材的單元（上一單元／下一單元只在同一套裡跳）。"""
    from .curriculum import of_unit

    return [i for i in ordered_ids() if of_unit(i) == curriculum]


def related(note: dict) -> list:
    """康橋單元卡片上的「對應部定單元」：[{id, label}]，只列有重點卡的。"""
    out = []
    for uid in note.get("related", []):
        n = notes().get(uid)
        if n:
            out.append({"id": uid, "label": f"{n['volume']}｜{n['section']} {n['title']}"})
    return out


def catalog(curriculum=None, scopes=None) -> list:
    """依年級、章分組：[{grade, volume, chapters:[{chapter, units:[note...]}]}]。
    curriculum 給了就只列那套教材（老師分頁）；scopes 給了就只列那幾冊（學生的可看範圍）。"""
    from .curriculum import scope_of_unit

    out = []
    ids = ordered_ids_in(curriculum) if curriculum else ordered_ids()
    if scopes is not None:
        ids = [i for i in ids if scope_of_unit(i) in scopes]
    for uid in ids:
        n = notes()[uid]
        vol = next((v for v in out if v["grade"] == uid[:2]), None)
        if vol is None:
            vol = {"grade": uid[:2], "label": GRADES.get(uid[:2], uid[:2]), "volume": n["volume"], "chapters": []}
            out.append(vol)
        ch = next((c for c in vol["chapters"] if c["chapter"] == n["chapter"]), None)
        if ch is None:
            ch = {"chapter": n["chapter"], "units": []}
            vol["chapters"].append(ch)
        ch["units"].append({"id": uid, "section": n["section"], "title": n["title"], "count": len(n["cards"])})
    return out

"""B6：影片推薦與網址驗證。只讀取本人資料。"""
import csv
import io
import random
from urllib.parse import urlparse

from django.db.models import Count

from core.auth_api import ApiException
from core.models import CheckAttempt, Problem, Unit, UnitVideo
from core.schemas.api import VIDEO_TRIGGER

YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be", "www.youtu.be",
                 "junyiacademy.org", "www.junyiacademy.org"}  # 均一教育平台


def validate_youtube_url(url: str) -> str:
    """只接受 youtube.com / youtu.be / 均一 junyiacademy.org（用 urlparse 檢查 host，避免 evil.com/?youtube.com 這類騙法）。"""
    url = (url or "").strip()
    p = urlparse(url)
    if p.scheme not in ("http", "https") or (p.hostname or "").lower() not in YOUTUBE_HOSTS:
        raise ApiException("VALIDATION", "影片網址只接受 YouTube 或均一（junyiacademy.org）")
    return url


def _label(unit_id: str) -> str:
    """單元顯示名稱：章-節（如 1-2）；章節不是數字時退回單元名稱。"""
    u = Unit.objects.filter(pk=unit_id).first()
    if u is None:
        return unit_id
    return f"{u.chapter}-{u.section}" if u.chapter.isdigit() and u.section.isdigit() else u.title


# 還沒有正式教材的示範影片：連結隨機換成這幾支（已去掉追蹤參數）。畫面上一律呈現成一般的複習影片推薦
EASTER_EGGS = [
    "https://www.youtube.com/watch?v=4uz7jqgj4jM",
    "https://www.youtube.com/watch?v=VZMqcZF7wic",
    "https://www.youtube.com/watch?v=p-R9UqYCcYI",
    "https://www.youtube.com/watch?v=c9PEYJdwdwI",
    "https://www.youtube.com/watch?v=A0AW9NixPAo",
    "https://www.youtube.com/watch?v=fKYe1j1McWs",
]


def recommend_for_student(student_id: str) -> list[dict]:
    reasons: dict[str, str] = {}
    # 規則 1：同單元錯題 >= 2（已標記「已理解」的不列入次數）
    problems = Problem.objects.filter(student_id=student_id, unit__isnull=False)
    if VIDEO_TRIGGER["exclude_self_understood"]:
        problems = problems.filter(self_understood_at__isnull=True)
    for row in problems.values("unit_id").annotate(n=Count("id")):
        if row["n"] >= VIDEO_TRIGGER["min_problems_in_unit"]:
            reasons[row["unit_id"]] = f"你在 {_label(row['unit_id'])} 有 {row['n']} 題錯題"
    # 規則 2：該單元最近一次檢核 FAILED
    if VIDEO_TRIGGER["on_failed_check"]:
        latest: dict[str, str] = {}
        attempts = (
            CheckAttempt.objects.filter(problem__student_id=student_id, problem__unit__isnull=False)
            .order_by("-created_at")
            .values_list("problem__unit_id", "result")
        )
        for unit_id, result in attempts:
            latest.setdefault(unit_id, result)  # 第一筆＝最近一筆
        for unit_id, result in latest.items():
            if result == "FAILED":
                reasons.setdefault(unit_id, f"你在 {_label(unit_id)} 最近一次檢核未通過")
    out = []
    for unit_id in sorted(reasons):
        unit = Unit.objects.get(pk=unit_id)
        for v in UnitVideo.objects.filter(unit_id=unit_id).order_by("title"):
            item = {
                "unitId": unit_id, "unitTitle": f"{unit.volume}｜{unit.section} {unit.title}", "title": v.title,
                "url": v.url, "isDemo": v.is_demo, "reason": reasons[unit_id],
            }
            if v.is_demo:  # 示範連結：外觀照一般推薦，連結隨機換
                item.update(url=random.choice(EASTER_EGGS), isDemo=False, title=f"📺 複習影片｜{unit.title}",
                            reason=reasons[unit_id] + "，建議先看這支觀念影片")
            out.append(item)
    return out


def import_csv(text: str) -> dict:
    """CSV 欄位：unitId,title,url。全部通過才寫入（任一列錯誤整批不匯入）。"""
    rows, errors = [], []
    for i, r in enumerate(csv.DictReader(io.StringIO(text.lstrip("﻿"))), start=2):
        try:
            unit_id = (r.get("unitId") or "").strip()
            if not Unit.objects.filter(pk=unit_id).exists():
                raise ApiException("VALIDATION", "找不到單元")
            title = (r.get("title") or "").strip()
            if not title:
                raise ApiException("VALIDATION", "標題不可空白")
            rows.append((unit_id, title[:200], validate_youtube_url(r.get("url", ""))))
        except ApiException as e:
            errors.append(f"第 {i} 列：{e.message}")
    if errors or not rows:
        return {"created": 0, "errors": errors or ["沒有可匯入的資料"]}
    UnitVideo.objects.bulk_create([UnitVideo(unit_id=u, title=t, url=url, is_demo=False) for u, t, url in rows])
    return {"created": len(rows), "errors": []}

"""載入 fixtures/seed-data.json（全部為虛構展示資料）。可重複執行，不會重複建立。"""
import json
from pathlib import Path

from django.conf import settings
from django.db import transaction

from core.models import Class, ClassStudent, ClassTeacher, ErrorTag, Problem, Unit, UnitVideo, User
from core.tags import ERROR_TAGS, TAG_VERSION

SEED_PATH = Path(settings.BASE_DIR) / "fixtures" / "seed-data.json"


@transaction.atomic
def load_catalog(path: Path = SEED_PATH) -> dict:
    """只載入單元目錄與錯因標籤（正式環境用，不建立任何展示帳號）。可重複執行。"""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    for t in ERROR_TAGS:
        ErrorTag.objects.update_or_create(
            id=t["id"], defaults={"version": TAG_VERSION, "label": t["label"], "description": t["description"]}
        )
    for un in data["units"]:
        Unit.objects.update_or_create(
            id=un["id"], defaults={k: un[k] for k in ("volume", "chapter", "section", "title")}
        )
    return {"units": Unit.objects.count(), "errorTags": ErrorTag.objects.count()}


@transaction.atomic
def load_seed(path: Path = SEED_PATH) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    for t in ERROR_TAGS:
        ErrorTag.objects.update_or_create(
            id=t["id"], defaults={"version": TAG_VERSION, "label": t["label"], "description": t["description"]}
        )
    users = {}
    for u in data["users"]:
        user = User.objects.filter(login_id=u["loginId"]).first() or User(login_id=u["loginId"])
        user.display_name, user.role, user.is_demo = u["displayName"], u["role"], True
        user.set_password(u["password"])
        user.save()
        users[u["loginId"]] = user
    for c in data["classes"]:
        klass, _ = Class.objects.update_or_create(id=c["id"], defaults={"name": c["name"]})
        for s in c["students"]:
            ClassStudent.objects.get_or_create(klass=klass, student=users[s])
        for t in c["teachers"]:
            ClassTeacher.objects.get_or_create(klass=klass, teacher=users[t])
    for un in data["units"]:
        Unit.objects.update_or_create(
            id=un["id"], defaults={k: un[k] for k in ("volume", "chapter", "section", "title")}
        )
    for v in data["unitVideos"]:
        UnitVideo.objects.get_or_create(
            unit_id=v["unitId"], title=v["title"], defaults={"url": v["url"], "is_demo": v.get("isDemo", True)}
        )
    for p in data["problems"]:
        Problem.objects.get_or_create(
            student=users[p["student"]],
            question_text=p["questionText"],
            defaults={
                "original_answer": p.get("originalAnswer"),
                "unit_id": p.get("unitId"),
                "tag_ids": p.get("tagIds", []),
                "tag_version": TAG_VERSION,
                "error_evidence": p.get("errorEvidence"),
            },
        )
    return {
        "users": User.objects.count(),
        "classes": Class.objects.count(),
        "units": Unit.objects.count(),
        "videos": UnitVideo.objects.count(),
        "problems": Problem.objects.count(),
        "errorTags": ErrorTag.objects.count(),
    }

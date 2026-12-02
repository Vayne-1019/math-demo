"""把真實學生的帳號、錯題、重點卡從一個 JSON 檔匯入（教學站用）。可重複執行，不會重複建立。

  uv run python manage.py import_students 路徑/學生資料.json

學生資料不要放進這個 repo（repo 是公開的）；JSON 檔留在自己電腦。
新帳號會產生隨機密碼，只在畫面印一次，請抄下來交給家長。已存在的帳號不改密碼。

JSON 格式（欄位與 fixtures/seed-data.json 相同）：
{
  "class": "家教班",
  "teacher": {"login": "teacher", "name": "老師"},            // 選填
  "students": [{"login": "ruoxin", "name": "王若馨"}],
  "problems": [{"student": "ruoxin", "questionText": "...", "unitId": "7A-1-1",
                "originalAnswer": "...", "description": "...", "tagIds": ["SIGN_RULE"],
                "errorEvidence": "...", "status": "OPEN"}],
  "studyCards": [{"student": "ruoxin", "unitId": "7A-1-1", "card": { ...重點卡內容... }}]
}
"""
import json
import secrets
import string
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.models import Class, ClassStudent, ClassTeacher, Problem, StudyCard, Unit, User
from core.tags import TAG_VERSION
from student.cards import sanitize

_ALPHABET = string.ascii_lowercase + string.digits  # 好抄：不用大寫、去掉易混字
_ALPHABET = "".join(c for c in _ALPHABET if c not in "l1o0")


def _password() -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(10))


class Command(BaseCommand):
    help = "匯入真實學生（帳號＋錯題＋重點卡）"

    def add_arguments(self, parser):
        parser.add_argument("path")

    @transaction.atomic
    def handle(self, path, **opts):
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise CommandError(f"讀不到 JSON：{e}")
        units = set(Unit.objects.values_list("id", flat=True))
        klass = Class.objects.filter(name=data.get("class") or "家教班").first() \
            or Class.objects.create(name=data.get("class") or "家教班")
        new_pw = []

        def account(login, name, role):
            u = User.objects.filter(login_id=login).first()
            if u is None:
                u = User(login_id=login, display_name=name, role=role, is_demo=False)
                pw = _password()
                u.set_password(pw)
                u.save()
                new_pw.append((name, login, pw))
            elif u.is_demo:
                raise CommandError(f"{login} 是示範帳號，不能拿來當真實學生")
            return u

        if data.get("teacher"):
            t = data["teacher"]
            ClassTeacher.objects.get_or_create(klass=klass, teacher=account(t["login"], t["name"], "TEACHER"))
        users = {}
        for s in data.get("students", []):
            users[s["login"]] = account(s["login"], s["name"], "STUDENT")
            ClassStudent.objects.get_or_create(klass=klass, student=users[s["login"]])

        added = 0
        for p in data.get("problems", []):
            u = users.get(p["student"])
            if u is None:
                raise CommandError(f"錯題指到不存在的學生 {p['student']}")
            unit = p.get("unitId") if p.get("unitId") in units else None
            if Problem.objects.filter(student=u, question_text=p["questionText"]).exists():
                continue
            Problem.objects.create(
                student=u, question_text=p["questionText"], original_answer=p.get("originalAnswer"),
                unit_id=unit, tag_ids=p.get("tagIds", []), tag_version=TAG_VERSION,
                error_evidence=p.get("errorEvidence"), description=p.get("description"),
                status=p.get("status", "OPEN"))
            added += 1

        cards = 0
        for c in data.get("studyCards", []):
            u = users.get(c["student"])
            if u is None:
                raise CommandError(f"重點卡指到不存在的學生 {c['student']}")
            unit = c.get("unitId") if c.get("unitId") in units else None
            card = StudyCard.objects.filter(student=u, unit_id=unit, source="teacher").first()
            if card is None:
                StudyCard.objects.create(student=u, unit_id=unit, data=sanitize(c["card"]), source="teacher")
            else:
                card.data = sanitize(c["card"])
                card.save(update_fields=["data", "updated_at"])
            cards += 1

        self.stdout.write(self.style.SUCCESS(
            f"班級「{klass.name}」：學生 {len(users)} 位、新增錯題 {added} 題、重點卡 {cards} 張"))
        if new_pw:
            self.stdout.write("新帳號密碼（只顯示這一次，請抄下來）：")
            for name, login, pw in new_pw:
                self.stdout.write(f"  {name}\t帳號 {login}\t密碼 {pw}")

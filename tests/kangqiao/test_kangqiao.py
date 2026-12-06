"""康橋 G7／G8 課程：單元目錄、重點卡、學生教材設定、依教材歸單元。"""
import json
from pathlib import Path

from core.models import Unit, User
from core.seed import SEED_PATH, load_catalog

NOTES = json.loads((Path(SEED_PATH).parent / "unit-notes.json").read_text("utf-8"))["notes"]


def test_catalog_has_kangqiao_modules(db):
    load_catalog()
    assert Unit.objects.filter(id__startswith="G7-").count() == 18
    assert Unit.objects.filter(id__startswith="G8-").count() == 20
    u = Unit.objects.get(id="G8-15")
    assert (u.volume, u.section, u.title) == ("康橋 G8", "M15", "畢氏定理")


def test_kangqiao_cards_link_only_to_existing_tw_units():
    for uid, n in NOTES.items():
        if uid[:2] in ("G7", "G8"):
            assert n["cards"], uid
            for rel in n.get("related", []):
                assert rel in NOTES and rel[:2] not in ("G7", "G8"), (uid, rel)


def test_new_student_defaults_to_tw(seeded_db):
    assert User.objects.get(login_id="student-a").curriculum == "TW"


def test_unit_notes_index_follows_student_curriculum(seeded_db, client_as):
    c = client_as("student-a")
    html = c.get("/student/unit-notes").content.decode()
    assert "平方根的意義" in html and "康橋 G7" not in html
    User.objects.filter(login_id="student-a").update(curriculum="G7")
    html = c.get("/student/unit-notes").content.decode()
    assert "有理數概念" in html and "平方根的意義" not in html
    assert html.count('href="/student/unit-notes/') == 18


def test_kangqiao_note_page_shows_tw_counterpart_and_stays_in_book(seeded_db, client_as):
    html = client_as("student-a").get("/student/unit-notes/G8-15").content.decode()
    assert "對應部定課本" in html and "/student/unit-notes/8A-2-3" in html
    assert "/student/unit-notes/G8-14" in html and "/student/unit-notes/G8-16" in html


def test_teacher_sees_three_curriculum_tabs(seeded_db, client_as):
    html = client_as("teacher-1").get("/student/unit-notes?c=G8").content.decode()
    assert "部定課本" in html and "康橋 G7" in html and "二元一次聯立方程式" in html


def test_teacher_sets_curriculum_for_own_student(seeded_db, client_as):
    stu = User.objects.get(login_id="student-a")
    r = client_as("teacher-1").post(f"/teacher/students/{stu.id}/curriculum",
                                    {"classId": "class-7a", "curriculum": "G8"})
    assert r.status_code == 200 and "學生教材" in r.content.decode()
    stu.refresh_from_db()
    assert stu.curriculum == "G8"


def test_teacher_cannot_set_other_class_or_bad_value(seeded_db, client_as):
    t = client_as("teacher-1")
    other = User.objects.get(login_id="student-c")
    r = t.post(f"/teacher/students/{other.id}/curriculum", {"classId": "class-7b", "curriculum": "G7"})
    assert r.status_code == 403
    r = t.post(f"/teacher/students/{other.id}/curriculum", {"classId": "class-7a", "curriculum": "G7"})
    assert r.status_code == 403
    other.refresh_from_db()
    assert other.curriculum == "TW"
    mine = User.objects.get(login_id="student-a")
    r = t.post(f"/teacher/students/{mine.id}/curriculum", {"classId": "class-7a", "curriculum": "XX"})
    assert r.status_code == 400


def test_student_cannot_set_curriculum(seeded_db, client_as):
    stu = User.objects.get(login_id="student-a")
    r = client_as("student-a").post(f"/teacher/students/{stu.id}/curriculum",
                                    {"classId": "class-7a", "curriculum": "G7"})
    assert r.status_code == 403


def test_auto_unit_prompt_lists_only_students_curriculum(db):
    from aiclient.reading import read_prompt

    load_catalog()
    tw, g7 = read_prompt("x", "TW"), read_prompt("x", "G7")
    assert "7A-1-1" in tw and "G7-1 " not in tw
    assert "G7-1 " in g7 and "7A-1-1" not in g7 and "G8-1 " not in g7


def test_student_unit_menu_keeps_old_problem_units(seeded_db):
    from core.models import Problem
    from student.views import _units

    load_catalog()
    stu = User.objects.get(login_id="student-a")
    used = set(Problem.objects.filter(student=stu).exclude(unit_id=None).values_list("unit_id", flat=True))
    User.objects.filter(id=stu.id).update(curriculum="G7")
    stu.refresh_from_db()
    ids = {u["id"] for u in _units(stu)}
    assert {i for i in ids if i.startswith("G7-")} == {f"G7-{n}" for n in range(1, 19)}
    assert used <= ids
    assert not any(i.startswith("G8-") for i in ids)

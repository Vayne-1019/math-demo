"""康橋 G7／G8 課程與「學生可看範圍」：單元目錄、重點卡、老師勾選、依範圍歸單元。"""
import json
from pathlib import Path

from core.models import Unit, User
from core.seed import SEED_PATH, load_catalog

NOTES = json.loads((Path(SEED_PATH).parent / "unit-notes.json").read_text("utf-8"))["notes"]


def _set(login_id, scopes):
    User.objects.filter(login_id=login_id).update(scopes=scopes)


def test_catalog_has_kangqiao_modules(db):
    load_catalog()
    assert Unit.objects.filter(id__startswith="G7-").count() == 18
    assert Unit.objects.filter(id__startswith="G8-").count() == 21
    u = Unit.objects.get(id="G8-15")
    assert (u.volume, u.section, u.title) == ("康橋 G8", "M15", "畢氏定理")


def test_kangqiao_cards_link_only_to_existing_tw_units():
    for uid, n in NOTES.items():
        if uid[:2] in ("G7", "G8"):
            assert n["cards"], uid
            for rel in n.get("related", []):
                assert rel in NOTES and rel[:2] not in ("G7", "G8"), (uid, rel)


def test_unset_student_sees_everything(seeded_db, client_as):
    assert User.objects.get(login_id="student-a").scopes == []
    html = client_as("student-a").get("/student/unit-notes").content.decode()
    assert "平方根的意義" in html and "有理數概念" in html
    assert html.count('href="/student/unit-notes/') == 99


def test_unit_notes_follow_checked_scopes(seeded_db, client_as):
    _set("student-a", ["7A", "8A"])
    html = client_as("student-a").get("/student/unit-notes").content.decode()
    assert "正數與負數" in html and "平方根的意義" in html
    assert "二元一次方程式" not in html and "有理數概念" not in html
    _set("student-a", ["G7"])
    html = client_as("student-a").get("/student/unit-notes").content.decode()
    assert html.count('href="/student/unit-notes/') == 18


def test_kangqiao_note_page_shows_tw_counterpart_and_stays_in_book(seeded_db, client_as):
    html = client_as("student-a").get("/student/unit-notes/G8-15").content.decode()
    assert "對應部定課本" in html and "/student/unit-notes/8A-2-3" in html
    assert "/student/unit-notes/G8-14" in html and "/student/unit-notes/G8-16" in html


def test_teacher_sees_three_curriculum_tabs(seeded_db, client_as):
    html = client_as("teacher-1").get("/student/unit-notes?c=G8").content.decode()
    assert "部定課本" in html and "康橋 G7" in html and "二元一次聯立方程式" in html


def test_teacher_panel_warns_unset_students(seeded_db, client_as):
    html = client_as("teacher-1").get("/teacher/classes/class-7a/panel").content.decode()
    assert "學生可看範圍" in html and "還沒設定範圍" in html


def test_teacher_checks_scopes_for_own_student(seeded_db, client_as):
    stu = User.objects.get(login_id="student-a")
    t = client_as("teacher-1")
    r = t.post(f"/teacher/students/{stu.id}/scopes", {"classId": "class-7a", "scopes": ["8A", "7A", "G8"]})
    assert r.status_code == 200
    stu.refresh_from_db()
    assert stu.scopes == ["7A", "8A", "G8"]
    r = t.post(f"/teacher/students/{stu.id}/scopes", {"classId": "class-7a"})  # 全部取消 = 全部看得到
    stu.refresh_from_db()
    assert r.status_code == 200 and stu.scopes == []


def test_teacher_cannot_set_other_class_or_bad_value(seeded_db, client_as):
    t = client_as("teacher-1")
    other = User.objects.get(login_id="student-c")
    assert t.post(f"/teacher/students/{other.id}/scopes", {"classId": "class-7b", "scopes": "G7"}).status_code == 403
    assert t.post(f"/teacher/students/{other.id}/scopes", {"classId": "class-7a", "scopes": "G7"}).status_code == 403
    other.refresh_from_db()
    assert other.scopes == []
    mine = User.objects.get(login_id="student-a")
    r = t.post(f"/teacher/students/{mine.id}/scopes", {"classId": "class-7a", "scopes": ["7A", "XX"]})
    assert r.status_code == 400


def test_student_cannot_set_scopes(seeded_db, client_as):
    stu = User.objects.get(login_id="student-a")
    r = client_as("student-a").post(f"/teacher/students/{stu.id}/scopes", {"classId": "class-7a", "scopes": "G7"})
    assert r.status_code == 403


def test_auto_unit_prompt_lists_only_scopes(db):
    from aiclient.reading import read_prompt

    load_catalog()
    p = read_prompt("x", ["7B", "G8"])
    assert "7B-1-1" in p and "G8-1 " in p
    assert "7A-1-1" not in p and "G7-1 " not in p
    assert "7A-1-1" in read_prompt("x") and "G7-1 " in read_prompt("x")


def test_student_unit_menu_keeps_old_problem_units(seeded_db):
    from core.models import Problem
    from student.views import _units

    load_catalog()
    stu = User.objects.get(login_id="student-a")
    used = set(Problem.objects.filter(student=stu).exclude(unit_id=None).values_list("unit_id", flat=True))
    _set("student-a", ["G7"])
    ids = {u["id"] for u in _units(stu)}
    assert {i for i in ids if i.startswith("G7-")} == {f"G7-{n}" for n in range(1, 19)}
    assert used <= ids
    assert not any(i.startswith("G8-") for i in ids)


def test_g8_sets_unit(db):
    """Pre-honor 範圍有「集合與文氏圖」（Set），放在康橋 G8 裡。"""
    load_catalog()
    u = Unit.objects.get(id="G8-21")
    assert (u.volume, u.section, u.title) == ("康橋 G8", "Set", "集合與文氏圖")
    assert NOTES["G8-21"]["cards"]

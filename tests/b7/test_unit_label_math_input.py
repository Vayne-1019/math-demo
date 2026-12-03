"""單元標籤用課本寫法（第一冊｜2-4 指數律）、輸入框教學生打算式、AI 看得懂非正式寫法。"""
from core.models import Problem, User
from aiclient import prompts


def test_units_carry_volume_and_section(seeded_db):
    from student.views import _units

    u = next(x for x in _units() if x["id"] == "7A-2-4")
    assert u["volume"] == "第一冊" and u["section"] == "2-4" and u["title"] == "指數律"


def test_detail_page_has_math_help(client_as, seeded_db):
    a = User.objects.get(login_id="student-a")
    p = Problem.objects.create(student=a, question_text="2^7=?", tag_version="v0.1-draft")
    html = client_as("student-a").get(f"/student/problems/{p.id}").content.decode()
    for s in ('id="math-help"', 'id="b-mathhelp"', ">次方<", ">分數<", ">根號<", ">負號<", ">括號<",
              'id="mini-pow"', 'id="mini-frac"', 'id="mini-sqrt"', "用念的打出來就好"):
        assert s in html


def test_ask_prompt_accepts_informal_math():
    m = prompts.chat_message("ASK", "2^7 怎麼算", None)
    assert "2^7" in m and "不要糾正" in m
    assert "不要糾正" in prompts.chat_message("FOLLOW_UP", "x", None)
    assert "不要糾正" not in prompts.chat_message("HINT", "請給我提示", None)


def test_prompt_asks_latex_sqrt():
    assert r"$\sqrt{5}$" in prompts.chat_message("ASK", "x", None)
    assert r"$\sqrt{5}$" in prompts.ACTION_INSTRUCTIONS["SOLUTION"]

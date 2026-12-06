"""單元重點卡：資料檔格式、三視圖圖形、舊單元代號合併。"""
import json
from pathlib import Path

import pytest

from core.models import Problem, Unit, User
from core.seed import SEED_PATH, load_catalog
from student.cards import for_template, render_figure, sanitize

NOTES = json.loads((Path(SEED_PATH).parent / "unit-notes.json").read_text("utf-8"))["notes"]
UNITS = json.loads(Path(SEED_PATH).read_text("utf-8"))["units"]


def test_every_unit_has_at_least_one_card():
    assert {u["id"] for u in UNITS} == set(NOTES)
    assert all(len(n["cards"]) >= 1 for n in NOTES.values())


def test_cards_survive_sanitize_and_figures_render():
    for uid, n in NOTES.items():
        for c in n["cards"]:
            d = for_template(c)
            assert d["sections"], uid
            for s in d["sections"]:
                if s["type"] == "figure":
                    assert s["svg"], f"{uid} 的圖畫不出來"


def test_blocks_figure_views():
    svg = render_figure({"kind": "blocks", "grid": [[1, 2], [1, 0]]})
    assert svg and "正視" in svg and "俯視" in svg and "右視" in svg
    assert svg.count("<rect") == 3 + 3 + 3  # 正視 1+2 格、俯視 3 格、右視 2+1 格


@pytest.mark.parametrize("bad", [[], [[1, 2], [1]], [[9]], [[0, 0]], [[1.5]], "x"])
def test_blocks_rejects_bad_grid(bad):
    assert render_figure({"kind": "blocks", "grid": bad}) is None


def test_new_units_in_catalog(db):
    load_catalog()
    assert Unit.objects.count() == 98
    assert Unit.objects.get(id="7B-6-1").title == "線對稱與三視圖"
    assert Unit.objects.get(id="7B-5-1").title == "統計圖表與統計數據"
    assert not Unit.objects.filter(id="7B-5-2").exists()


def test_retired_unit_id_is_merged_without_losing_problems(db):
    load_catalog()
    Unit.objects.create(id="7B-5-2", volume="第二冊", chapter="第5章 統計圖表與統計數據", section="5-2", title="統計數據")
    stu = User.objects.create(login_id="s1", display_name="學生", role="STUDENT")
    p = Problem.objects.create(student=stu, question_text="舊題", unit_id="7B-5-2", tag_version="v1")
    load_catalog()
    p.refresh_from_db()
    assert p.unit_id == "7B-5-1"
    assert not Unit.objects.filter(id="7B-5-2").exists()


# ---------- 網站頁面 ----------
def test_pages_need_login(client):
    for url in ("/student/unit-notes", "/student/unit-notes/7B-6-1"):
        r = client.get(url)
        assert r.status_code == 302 and r["Location"].startswith("/login")


def test_index_lists_all_units_by_grade(seeded_db, client_as):
    r = client_as("student-a").get("/student/unit-notes")
    assert r.status_code == 200
    html = r.content.decode()
    for text in ("一上", "三下", "線對稱與三視圖", "統計圖表與統計數據", "平方根的意義"):
        assert text in html
    assert html.count('href="/student/unit-notes/') == 98  # 沒勾範圍 = 部定 60＋康橋 38


def test_unit_page_shows_every_card_without_ai_or_quota(seeded_db, client_as, monkeypatch):
    from core.models import UsageLog

    def boom(*a, **k):
        raise AssertionError("單元重點不應該呼叫 AI")

    monkeypatch.setattr("aiclient.client.get_ai_client", boom)
    before = UsageLog.objects.count()
    r = client_as("student-a").get("/student/unit-notes/7B-6-1")
    html = r.content.decode()
    assert r.status_code == 200
    assert "線對稱圖形" in html and "三視圖" in html and "第 2 張，共 2 張" in html
    assert "不是 AI 現場產生" in html
    assert UsageLog.objects.count() == before


def test_unit_page_unknown_unit_is_404(seeded_db, client_as):
    assert client_as("student-a").get("/student/unit-notes/nope").status_code == 404


def test_my_cards_wording_renamed(seeded_db, client_as):
    html = client_as("student-a").get("/student/cards").content.decode()
    assert "我的錯題卡" in html and "重點卡" not in html

"""AI 客製化重點卡：結構化輸出的清理、圖形參數驗證、權限、每日上限、seed、Claude 呼叫格式（全部 mock）。"""
import json

from django.core.management import call_command
from django.test import Client

from core.models import Problem, StudyCard, UsageLog, User
from student import cards

LONG = "超長" * 200


def _sec_rule(i):
    return {"type": "rule", "heading": f"規則{i}", "rule": "$a^m\\times a^n=a^{m+n}$", "example": "例", "tag": "相加"}


def test_sanitize_truncates_and_limits_counts():
    raw = {"title": LONG, "subtitle": LONG, "banner": [LONG] * 9, "footer": LONG, "pitfalls": [LONG] * 9,
           "sections": [_sec_rule(i) for i in range(10)] + [{"type": "evil", "html": "<script>"}]}
    raw["sections"][0].update(rule=LONG, example=LONG)
    d = cards.sanitize(raw)
    assert len(d["sections"]) == cards.MAX_SECTIONS and len(d["pitfalls"]) == cards.MAX_PITFALLS
    assert len(d["banner"]) == 3
    assert len(d["title"]) <= cards.LIMITS["title"] and d["title"].endswith("…")
    assert len(d["sections"][0]["rule"]) <= cards.LIMITS["rule"]
    assert all(s["type"] in ("rule", "compare", "figure") for s in d["sections"])


def test_figures_whitelist_and_fallback():
    ok_fn = {"kind": "function", "fn": "quadratic", "a": 1, "h": 0, "k": -2, "xmin": -4, "xmax": 4, "ymin": -3, "ymax": 8,
             "points": [{"x": 0, "y": -2, "label": "頂點"}]}
    svg = cards.render_figure(ok_fn)
    assert svg.startswith("<svg") and 'width="320" height="220"' in svg and "頂點" in svg
    assert cards.render_figure({"kind": "function", "fn": "exp", "a": 1, "xmin": 0, "xmax": 1, "ymin": 0, "ymax": 1}) is None
    assert cards.render_figure({"kind": "function", "fn": "linear", "a": 1, "xmin": 5, "xmax": 1, "ymin": 0, "ymax": 1}) is None
    assert cards.render_figure({"kind": "numberline", "xmin": -8, "xmax": 4, "points": [{"x": -7, "label": "<b>x</b>"}],
                                "arrows": [{"from": -7, "to": 2}]}).count("<b>") == 0  # 標籤會跳脫，不會變成真的標籤
    assert cards.render_figure({"kind": "numberline", "xmin": 0, "xmax": 1000}) is None
    geo = {"kind": "geometry", "elements": [{"type": "segment", "x1": 0, "y1": 0, "x2": 10, "y2": 0},
                                            {"type": "angle", "x1": 10, "y1": 0, "x2": 0, "y2": 0, "x3": 5, "y3": 8}]}
    assert cards.render_figure(geo).startswith("<svg")
    assert cards.render_figure({"kind": "geometry", "elements": [{"type": "point", "x1": 50, "y1": 0}]}) is None
    assert cards.render_figure({"kind": "geometry", "elements": [{"type": "point", "x1": 1, "y1": 1}] * 16}) is None
    assert cards.render_figure({"kind": "geometry", "elements": [{"type": "path", "d": "M0 0"}]}) is None
    assert cards.render_figure("nope") is None


def test_generate_with_mock_counts_limit_and_keeps_latest(settings, seeded_db, client_as):
    settings.AI_MODE, settings.AI_USER_DAILY_LIMIT = "mock", 2
    c = client_as("student-a")
    r = c.post("/api/me/study-cards", data="{}", content_type="application/json")
    assert r.status_code == 201, r.content
    card = StudyCard.objects.get(id=r.json()["id"])
    assert card.source == "mock" and card.unit_id and card.data["sections"]
    assert UsageLog.objects.filter(purpose="study_card", ok=True).count() == 1
    # 同單元沒有新錯題：不呼叫 AI、不扣額度，直接指到原本那張
    r2 = c.post("/api/me/study-cards", data=json.dumps({"unitId": card.unit_id}), content_type="application/json")
    assert r2.status_code == 200 and r2.json()["upToDate"] and r2.json()["id"] == card.id
    assert UsageLog.objects.filter(purpose="study_card").count() == 1
    # 有新錯題才重新產生；同單元仍只留最新一張
    Problem.objects.create(student_id=card.student_id, question_text="新題", unit_id=card.unit_id, tag_version="v1")
    r2b = c.post("/api/me/study-cards", data=json.dumps({"unitId": card.unit_id}), content_type="application/json")
    assert r2b.status_code == 201 and r2b.json()["id"] == card.id and StudyCard.objects.count() == 1
    Problem.objects.create(student_id=card.student_id, question_text="又一題", unit_id=card.unit_id, tag_version="v1")
    r3 = c.post("/api/me/study-cards", data="{}", content_type="application/json")
    assert r3.status_code == 429  # 計入每日上限
    page = c.get(r.json()["url"]).content.decode()
    assert 'id="study-card"' in page and "下載成圖片" in page


def test_card_page_permissions(seeded_db, client_as):
    sa = User.objects.get(login_id="student-a")
    card = StudyCard.objects.create(student=sa, unit_id="7A-1-2", data=cards.sanitize({"title": "t",
                                    "sections": [_sec_rule(1)]}), source="seed")
    url = f"/cards/{card.id}"
    assert client_as("student-a").get(url).status_code == 200
    assert client_as("student-b").get(url).status_code == 403
    assert client_as("teacher-1").get(url).status_code == 200  # 同班老師
    assert client_as("admin-1").get(url).status_code == 200
    assert Client().get(url).status_code == 302
    sc = User.objects.get(login_id="student-c")  # 他班學生
    other = StudyCard.objects.create(student=sc, unit_id="7A-1-3", data=card.data, source="seed")
    assert client_as("teacher-1").get(f"/cards/{other.id}").status_code == 403


def test_seed_has_two_example_cards_and_teacher_sees_them(db):
    from teacher import services

    call_command("seed_demo")
    call_command("seed_demo")
    assert sorted(StudyCard.objects.values_list("student__login_id", flat=True)) == ["student-b", "student-d"]
    rows = services.class_usage(list(services.class_students("demo-g7")), "30d")["rows"]
    assert {r["name"][:3]: len(r["cards"]) for r in rows}["陳小華"] == 1
    d = StudyCard.objects.get(student__login_id="student-d")
    assert d.unit_id == "8A-2-3" and cards.render_figure(d.data["sections"][0]["figure"])  # 幾何圖能畫出來


def test_claude_card_call_uses_card_model_schema_and_effort(settings, seeded_db):
    from types import SimpleNamespace

    from aiclient.claude import ClaudeAiClient

    settings.CARD_MODEL, settings.CARD_EFFORT = "claude-opus-5-5", "medium"
    body = json.dumps({"title": "x", "sections": [_sec_rule(1)]})
    calls = []

    def create(**kw):
        calls.append(kw)
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=body)], stop_reason="end_turn",
                               model="claude-opus-5-5", usage=SimpleNamespace(input_tokens=1, output_tokens=1))

    sdk = SimpleNamespace(messages=SimpleNamespace(create=create), beta=SimpleNamespace(messages=SimpleNamespace(create=create)))
    data, _reply = ClaudeAiClient(client=sdk).make_card(student_id="s", prompt="p")
    kw = calls[0]
    assert kw["model"] == "claude-opus-5-5" and kw["fallbacks"] == "default"
    assert kw["output_config"]["effort"] == "medium"
    assert kw["output_config"]["format"] == {"type": "json_schema", "schema": cards.CARD_SCHEMA}
    assert "不能出現他原題的答案" in kw["system"][0]["text"] and data["title"] == "x"


def test_prompt_uses_students_own_mistakes(db):
    call_command("seed_demo")
    sb = User.objects.get(login_id="student-b")
    StudyCard.objects.filter(student=sb).delete()  # 展示資料已有一張該單元的卡；這裡測的是「挑單元」的計分
    assert cards.pick_unit(sb.id) == "7A-1-2"
    p = cards.build_prompt(sb.id, "7A-1-2")
    assert "計算 $(-9)+4$" in p and "符號判斷" in p and "他問過的問題" in p
    asked = p.split("他問過的問題：")[1].split("請做一張")[0].strip().splitlines()
    assert len(asked) == len(set(asked))  # 同一個問題不重複列


def test_truncation_never_leaves_half_a_formula():
    t = cards._cut("看這個 $" + "+".join(f"x_{i}" for i in range(80)) + "$ 結束", "rule")
    assert t.count("$") % 2 == 0 and t.endswith("…")

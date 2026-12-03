"""上線前修正：已登入回首頁導向、卡片手機版、單元名稱帶冊別。"""
import pytest


@pytest.mark.django_db
def test_home_shows_login_when_logged_out(seeded_db, client):
    r = client.get("/")
    assert r.status_code == 200


@pytest.mark.django_db
def test_home_redirects_logged_in_student(seeded_db, client_as):
    r = client_as("student-a").get("/")
    assert r.status_code == 302 and r["Location"] == "/student/problems"


@pytest.mark.django_db
def test_card_template_is_responsive_on_mobile(seeded_db, client_as):
    from core.models import StudyCard, User
    from student import cards

    sa = User.objects.get(login_id="student-a")
    k = StudyCard.objects.create(student=sa, unit_id="7A-1-1", data=cards.sanitize({"title": "t"}), source="mock")
    html = client_as("student-a").get(f"/cards/{k.id}").content.decode()
    assert "@media (max-width:760px)" in html
    assert "scale(" not in html  # 不再整張等比例縮小


@pytest.mark.django_db
def test_cards_page_unit_has_volume(seeded_db, client_as):
    from student import card_status
    from core.models import User

    u = User.objects.get(login_id="student-a")
    rows = card_status.unit_status(u.id)
    html = client_as("student-a").get("/student/cards").content.decode()
    for r in rows:
        assert f"{r['unit'].volume}｜{r['unit'].section} {r['unit'].title}" in html


@pytest.mark.django_db
def test_tag_filter_not_hardcoded(seeded_db, client_as):
    html = client_as("student-a").get("/student/problems").content.decode()
    assert 'value="SIGN_RULE"' not in html  # 標籤選項改由瀏覽器依本人錯題產生

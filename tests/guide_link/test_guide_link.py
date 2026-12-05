"""GUIDE_VIDEO_URL：有設定才在登入頁、學生頁顯示「使用說明（影片）」，新分頁打開。"""
import pytest

URL = "https://youtu.be/demo123"
TEXT = "使用說明（影片）".encode()


@pytest.fixture(autouse=True)
def _db(db):
    pass


def test_login_hidden_without_env(client, monkeypatch):
    monkeypatch.delenv("GUIDE_VIDEO_URL", raising=False)
    assert TEXT not in client.get("/login").content


def test_login_shows_link(client, monkeypatch):
    monkeypatch.setenv("GUIDE_VIDEO_URL", URL)
    html = client.get("/login").content
    assert TEXT in html and URL.encode() in html and b'target="_blank"' in html


def test_student_nav(seeded_db, client_as, monkeypatch):
    monkeypatch.setenv("GUIDE_VIDEO_URL", URL)
    assert TEXT in client_as("student-a").get("/student/problems").content
    monkeypatch.delenv("GUIDE_VIDEO_URL")
    assert TEXT not in client_as("student-a").get("/student/problems").content


def test_rejects_non_http(client, monkeypatch):
    monkeypatch.setenv("GUIDE_VIDEO_URL", "javascript:alert(1)")
    assert TEXT not in client.get("/login").content

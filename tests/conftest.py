"""共用 fixtures（主幹維護）。"""
import pytest
from django.test import Client


@pytest.fixture
def seeded_db(db):
    """載入 fixtures/seed-data.json 的展示資料。"""
    from core.seed import load_seed

    return load_seed()


@pytest.fixture
def client_as(db):
    """client_as("student-a") → 以 X-Demo-User 標頭模擬登入的 Client（搭配 core.auth_stub）。"""

    def make(login_id: str) -> Client:
        return Client(headers={"X-Demo-User": login_id})

    return make

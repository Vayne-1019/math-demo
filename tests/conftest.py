"""共用 fixtures（主幹維護）。"""
import pytest
from django.test import Client


@pytest.fixture(autouse=True)
def _demo_mode(settings):
    """測試都用展示帳號，所以預設開啟展示模式；要測正式站時在測試裡改成 False。"""
    settings.SHOW_DEMO_ACCOUNTS = True


@pytest.fixture
def seeded_db(db):
    """載入 fixtures/seed-data.json 的展示資料。"""
    from core.seed import TEST_SEED_PATH, load_seed

    return load_seed(TEST_SEED_PATH)


@pytest.fixture
def client_as(db):
    """client_as("student-a") → 已用 B1 真實登入權杖（session cookie）登入的 Client。帳號不存在時回未登入 Client。"""
    from accounts import services
    from core.models import User

    def make(login_id: str) -> Client:
        c = Client()
        user = User.objects.filter(login_id=login_id).first()
        if user is not None:
            c.cookies[services.COOKIE_NAME] = services._create_session(user)
        return c

    return make

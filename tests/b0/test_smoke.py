import pytest
from pydantic import TypeAdapter, ValidationError

from core.schemas.answer import AnswerInput


def test_home_200(client, seeded_db):  # 有示範帳號才顯示「展示資料」
    res = client.get("/")
    assert res.status_code == 200
    assert "展示資料".encode() in res.content


def test_schemas_importable():
    import core.schemas as s

    assert s.SubmitAttemptReq and s.GeneratedCheckQuestion


@pytest.mark.parametrize("bad", ["1.5", "５", "abc", "1/0"])
def test_answer_input_rejects(bad):
    with pytest.raises(ValidationError):
        TypeAdapter(AnswerInput).validate_python(bad)


@pytest.mark.parametrize("ok", ["-3", "5", "5/2", " -7/4 "])
def test_answer_input_accepts(ok):
    TypeAdapter(AnswerInput).validate_python(ok)


def test_seed_and_real_auth(seeded_db, client_as, rf):
    from core.auth import auth
    from core.auth_api import ApiException

    assert seeded_db["users"] == 5
    from accounts import services
    from core.models import User

    req = rf.get("/")
    req.COOKIES[services.COOKIE_NAME] = services._create_session(User.objects.get(login_id="teacher-1"))
    teacher = auth.require_role(req, ["TEACHER"])
    auth.assert_can_access_class(teacher, "class-7a")
    with pytest.raises(ApiException):
        auth.assert_can_access_class(teacher, "class-7b")
    with pytest.raises(ApiException):
        auth.require_user(rf.get("/"))

import pytest
from core.models import UsageLog, User


@pytest.mark.django_db
def test_usage_page_groups_by_student(seeded_db, client_as):
    a = User.objects.get(login_id="student-a")
    UsageLog.objects.create(user=a, purpose="chat", mode="real", ok=True, input_tokens=100, output_tokens=20)
    UsageLog.objects.create(user=a, purpose="read_problem", mode="real", ok=True, input_tokens=50, output_tokens=5)
    UsageLog.objects.create(user=None, purpose="study_card", mode="real", ok=True, input_tokens=7, output_tokens=7)
    html = client_as("admin-1").get("/admin/usage").content.decode()
    assert a.display_name in html and "150" in html and "25" in html
    assert "對不到使用者" in html
    assert client_as("admin-1").get("/admin/usage?period=all").status_code == 200

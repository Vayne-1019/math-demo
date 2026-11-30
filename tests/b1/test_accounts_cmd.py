"""正式部署用的指令：load_catalog、create_account。"""
import pytest
from django.core.management import CommandError, call_command

from core.models import ClassStudent, ClassTeacher, ErrorTag, Unit, User


@pytest.mark.django_db
def test_load_catalog_has_no_demo_users():
    call_command("load_catalog")
    assert Unit.objects.count() == 60 and ErrorTag.objects.count() > 0
    assert not User.objects.exists()


@pytest.mark.django_db
def test_create_teacher_and_student_in_same_class():
    call_command("create_account", "t1", name="王老師", role="TEACHER", klass="七年三班", password="abcd1234")
    call_command("create_account", "s1", name="小明", role="STUDENT", klass="七年三班", password="abcd1234")
    t, s = User.objects.get(login_id="t1"), User.objects.get(login_id="s1")
    assert not t.is_demo and t.check_password("abcd1234")
    assert ClassTeacher.objects.get(teacher=t).klass_id == ClassStudent.objects.get(student=s).klass_id
    with pytest.raises(CommandError):
        call_command("create_account", "s1", name="x", role="STUDENT", password="abcd1234")
    with pytest.raises(CommandError):
        call_command("create_account", "s2", name="x", role="STUDENT", password="short")

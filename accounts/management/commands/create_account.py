"""建立正式帳號（非展示）。密碼用互動方式輸入，不會出現在指令紀錄。

  uv run python manage.py create_account teacher-wang --name "王老師" --role TEACHER --class "七年三班"
  uv run python manage.py create_account s001 --name "小明" --role STUDENT --class "七年三班"

--class 不存在時會自動建立；同一個班級名稱的老師與學生就會連在一起（老師只看得到自己班）。
"""
import getpass

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.models import Class, ClassStudent, ClassTeacher, User


class Command(BaseCommand):
    help = "建立老師／學生／管理者帳號，並可加入班級"

    def add_arguments(self, parser):
        parser.add_argument("login_id")
        parser.add_argument("--name", required=True, help="顯示名稱")
        parser.add_argument("--role", required=True, choices=["STUDENT", "TEACHER", "ADMIN"])
        parser.add_argument("--class", dest="klass", default=None, help="班級名稱（不存在就建立）")
        parser.add_argument("--password", default=None, help="不建議：會留在指令紀錄。省略時會詢問")

    @transaction.atomic
    def handle(self, login_id, name, role, klass, password, **opts):
        if User.objects.filter(login_id=login_id).exists():
            raise CommandError(f"帳號 {login_id} 已存在")
        if not password:
            password = getpass.getpass("設定密碼（至少 8 碼）：")
            if password != getpass.getpass("再輸入一次："):
                raise CommandError("兩次密碼不一樣")
        if len(password) < 8:
            raise CommandError("密碼至少 8 碼")
        user = User(login_id=login_id, display_name=name, role=role, is_demo=False)
        user.set_password(password)
        user.save()
        msg = f"已建立 {role} 帳號 {login_id}（{name}）"
        if klass:
            c = Class.objects.filter(name=klass).first() or Class.objects.create(name=klass)
            if role == "STUDENT":
                ClassStudent.objects.get_or_create(klass=c, student=user)
            elif role == "TEACHER":
                ClassTeacher.objects.get_or_create(klass=c, teacher=user)
            msg += f"，加入班級「{klass}」"
        self.stdout.write(self.style.SUCCESS(msg))

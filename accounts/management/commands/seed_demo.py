"""uv run python manage.py seed_demo：載入虛構展示資料，可重複執行不會產生重複資料。"""
from django.core.management.base import BaseCommand

from core.seed import load_seed


class Command(BaseCommand):
    help = "載入展示用虛構資料（使用者、班級、單元、標籤、影片、錯題）；可重複執行"

    def add_arguments(self, parser):
        parser.add_argument("--reset-passwords", action="store_true", help="把已存在的展示帳號密碼改回預設值")

    def handle(self, *args, **options):
        counts = load_seed(reset_passwords=options["reset_passwords"])
        self.stdout.write(self.style.SUCCESS("展示資料已載入：" + "、".join(f"{k}={v}" for k, v in counts.items())))

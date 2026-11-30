"""uv run python manage.py seed_demo：載入虛構展示資料，可重複執行不會產生重複資料。"""
from django.core.management.base import BaseCommand

from core.seed import load_seed


class Command(BaseCommand):
    help = "載入展示用虛構資料（使用者、班級、單元、標籤、影片、錯題）；可重複執行"

    def handle(self, *args, **options):
        counts = load_seed()
        self.stdout.write(self.style.SUCCESS("展示資料已載入：" + "、".join(f"{k}={v}" for k, v in counts.items())))

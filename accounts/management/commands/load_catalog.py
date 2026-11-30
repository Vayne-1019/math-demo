"""uv run python manage.py load_catalog：載入單元目錄與錯因標籤（不建立展示帳號）。部署時自動執行。"""
from django.core.management.base import BaseCommand

from core.seed import load_catalog


class Command(BaseCommand):
    help = "載入單元目錄（一上～三下）與錯因標籤；可重複執行"

    def handle(self, *args, **options):
        counts = load_catalog()
        self.stdout.write(self.style.SUCCESS(f"單元 {counts['units']} 個、錯因標籤 {counts['errorTags']} 個"))

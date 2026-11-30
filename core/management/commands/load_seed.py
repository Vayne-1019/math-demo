from django.core.management.base import BaseCommand

from core.seed import load_seed


class Command(BaseCommand):
    help = "載入 fixtures/seed-data.json（展示資料）"

    def handle(self, *args, **opts):
        self.stdout.write(f"已載入展示資料：{load_seed()}")

"""產生「單元重點」通用卡（需要自己設好環境變數 ANTHROPIC_API_KEY）。

  uv run python manage.py generate_unit_notes            # 只做還沒做的單元，失敗的下次重跑
  uv run python manage.py generate_unit_notes --only 7A-1-1 --force

輸出：fixtures/unit-notes.json（通用教材，沒有學生資料）。每做完一張就存檔。
"""
import json
import os
from pathlib import Path

import anthropic
from django.core.management.base import BaseCommand, CommandError

from core.models import Unit
from core.seed import load_catalog
from student.cards import CARD_SCHEMA, sanitize
from student.unit_notes import UNIT_NOTE_SYSTEM, build_unit_prompt

MODEL = "claude-sonnet-5-5"
USD_IN, USD_OUT = 2.0, 10.0  # 每百萬 token 美元（Sonnet 5.5）
OUT = Path(__file__).resolve().parents[3] / "fixtures" / "unit-notes.json"


class Command(BaseCommand):
    help = "預先生成 44 個單元的通用「單元重點」卡，存成 fixtures/unit-notes.json"

    def add_arguments(self, p):
        p.add_argument("--only", nargs="*", help="只做這些單元 id")
        p.add_argument("--force", action="store_true", help="已生成的也重做")
        p.add_argument("--twd-rate", type=float, default=32.0, help="美元換台幣匯率（估算用，預設 32）")

    def handle(self, *a, only=None, force=False, twd_rate=32.0, **o):
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise CommandError("請先在終端機設定 ANTHROPIC_API_KEY（例如 $env:ANTHROPIC_API_KEY='sk-ant-...'）")
        if not Unit.objects.exists():
            load_catalog()
        data = json.loads(OUT.read_text("utf-8")) if OUT.exists() else {"model": MODEL, "notes": {}}
        notes = data["notes"]
        client = anthropic.Anthropic(timeout=180.0, max_retries=2)
        units = Unit.objects.order_by("id")
        if only:
            units = units.filter(id__in=only)
        todo = [u for u in units if force or u.id not in notes]
        self.stdout.write(f"共 {units.count()} 個單元，已完成 {units.count() - len(todo)}，這次要做 {len(todo)}")
        t_in = t_out = 0
        failed = []
        for u in todo:
            try:
                r = client.messages.create(
                    model=MODEL, max_tokens=8000,
                    system=UNIT_NOTE_SYSTEM,
                    messages=[{"role": "user", "content": build_unit_prompt(u)}],
                    output_config={"effort": "medium", "format": {"type": "json_schema", "schema": CARD_SCHEMA}},
                )
                if r.stop_reason in ("refusal", "max_tokens"):
                    raise RuntimeError(f"stop_reason={r.stop_reason}")
                text = "".join(b.text for b in r.content if b.type == "text")
                card = sanitize(json.loads(text))
                if not card["sections"]:
                    raise RuntimeError("沒有任何段落")
            except Exception as e:  # 失敗就記下來，下次重跑會再做
                failed.append(u.id)
                self.stderr.write(f"✗ {u.id} {u.title}：{type(e).__name__} {str(e)[:120]}")
                continue
            ti, to = r.usage.input_tokens, r.usage.output_tokens
            t_in += ti
            t_out += to
            notes[u.id] = {"unitId": u.id, "volume": u.volume, "chapter": u.chapter, "section": u.section,
                           "title": u.title, "cards": [card], "usage": {"in": ti, "out": to}}
            OUT.parent.mkdir(exist_ok=True)
            OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")
            self.stdout.write(f"✓ {u.id} {u.title}（{ti}+{to} tokens）")
        usd = (t_in * USD_IN + t_out * USD_OUT) / 1e6
        self.stdout.write(f"\n這次用量：輸入 {t_in}、輸出 {t_out} tokens，約 US${usd:.3f} ≈ NT${usd * twd_rate:.1f}"
                          f"（匯率 {twd_rate}，估算）")
        self.stdout.write(f"目前 {len(notes)} 張完成；失敗 {len(failed)}：{' '.join(failed) or '無'}")

"""把 fixtures/unit-notes.json 排成一個本機 HTML 預覽（用現有卡片模板）。"""
from pathlib import Path

from django.core.management.base import BaseCommand
from django.template.loader import render_to_string

from student.cards import for_template

import json

SRC = Path(__file__).resolve().parents[3] / "fixtures" / "unit-notes.json"


class Command(BaseCommand):
    help = "輸出 44 張單元重點卡的預覽 HTML"

    def add_arguments(self, p):
        p.add_argument("--out", default="unit-notes-preview.html")

    def handle(self, *a, out, **o):
        notes = json.loads(SRC.read_text("utf-8"))["notes"]
        parts = []
        for uid in sorted(notes):
            n = notes[uid]
            html = render_to_string("student/_card.html", {"c": for_template(n["card"])})
            parts.append(f'<section><h3>{n["volume"]} {n["section"]} {n["title"]}（{uid}）</h3>{html}</section>')
        page = ("<!doctype html><meta charset=utf-8><title>單元重點預覽（展示資料）</title>"
                '<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css">'
                "<style>body{background:#e9e4d6;font-family:sans-serif;padding:20px}section{margin:0 auto 40px;width:720px}"
                "h3{margin:0 0 6px}</style>"
                + "".join(parts) +
                '<script src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js"></script>'
                '<script src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/contrib/auto-render.min.js"></script>'
                '<script>renderMathInElement(document.body,{delimiters:[{left:"$$",right:"$$",display:true},'
                '{left:"$",right:"$",display:false}]})</script>')
        Path(out).write_text(page, "utf-8")
        self.stdout.write(f"已輸出 {len(notes)} 張 → {out}")

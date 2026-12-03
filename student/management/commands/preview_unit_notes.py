"""把 fixtures/unit-notes.json 排成一個本機 HTML 預覽（用現有卡片模板）。"""
from pathlib import Path

from django.core.management.base import BaseCommand
from django.template.loader import render_to_string

from student.cards import for_template

import json

SRC = Path(__file__).resolve().parents[3] / "fixtures" / "unit-notes.json"


class Command(BaseCommand):
    help = "輸出單元重點卡的預覽 HTML"

    def add_arguments(self, p):
        p.add_argument("--out", default="unit-notes-preview.html")

    def handle(self, *a, out, **o):
        notes = json.loads(SRC.read_text("utf-8"))["notes"]
        parts = []
        for uid in sorted(notes):
            n = notes[uid]
            cards = n["cards"]
            html = "".join(
                f'<div class="one"><div class="k">第 {i} 張／共 {len(cards)} 張</div>'
                + render_to_string("student/_card.html", {"c": for_template(c)}) + "</div>"
                for i, c in enumerate(cards, 1))
            parts.append(f'<section><h3>{n["volume"]} {n["section"]} {n["title"]}（{uid}）</h3>{html}</section>')
        css = ('<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css">'
               "<style>body{background:#e9e4d6;font-family:sans-serif;padding:12px;margin:0}"
               "section{margin:0 auto 32px;max-width:720px}h3{margin:0 0 6px}.k{font-size:12px;color:#7a7468;margin:8px 0 2px}</style>")
        js = ('<script src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js"></script>'
              '<script src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/contrib/auto-render.min.js"></script>'
              "<script>(function(){var n=0;function go(){"
              "if(!window.renderMathInElement){if(n++<50)return setTimeout(go,200);"
              "document.title='（公式工具沒載入）'+document.title;return;}"
              "renderMathInElement(document.body,{throwOnError:false,delimiters:[{left:'$$',right:'$$',display:true},"
              "{left:'$',right:'$',display:false}]});fit();}"
              "function fit(){document.querySelectorAll('.sc-fit').forEach(function(b){var c=b.querySelector('.sc');"
              "c.style.transform='';b.style.height='';var s=Math.min(1,b.clientWidth/720);"
              "if(s<1){c.style.transform='scale('+s+')';b.style.height=(c.offsetHeight*s)+'px';}});}"
              "window.addEventListener('resize',fit);window.addEventListener('load',go);})()</script>")
        page = ('<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">'
                "<title>單元重點預覽（展示資料）</title>" + css + "".join(parts) + js)
        Path(out).write_text(page, "utf-8")
        self.stdout.write(f"已輸出 {len(notes)} 個單元、{sum(len(n['cards']) for n in notes.values())} 張 → {out}")

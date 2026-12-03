"""AI 客製化重點卡（主幹整合時新增）。

設計：AI 只輸出「受限的結構化 JSON」（output_config.format，見 CARD_SCHEMA），
我們在後端截斷長度、限制數量、驗證圖形參數，再由模板排成固定 720px 的卡片。
AI 不產生 HTML 或 SVG：圖形由 render_figure() 依參數自己畫，參數不合法就改成一行文字。
"""
import re
import math
from html import escape
from typing import Optional

# ---------- 長度與數量上限（後端強制，不靠 AI 自律） ----------
MAX_SECTIONS = 6
MAX_PITFALLS = 3
LIMITS = {"title": 24, "subtitle": 40, "banner": 60, "heading": 30, "rule": 60, "example": 60, "tag": 12,
          "expr": 60, "note": 50, "reason": 50, "caption": 80, "pitfall": 60, "footer": 60}
FIG_W, FIG_H = 320, 220

# ---------- 給 Claude 的 JSON schema（structured outputs 不支援 maxLength，所以長度在後端截） ----------
_num = {"type": "number"}
_str = {"type": "string"}


def _obj(props: dict) -> dict:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


CARD_SCHEMA = _obj({
    "unitTitle": _str,
    "title": _str,
    "subtitle": _str,
    "banner": {"type": "array", "items": _str},
    "sections": {"type": "array", "items": _obj({
        "type": {"type": "string", "enum": ["rule", "compare", "figure"]},
        "heading": _str,
        "rule": _str, "example": _str, "tag": _str,
        "left": _obj({"expr": _str, "note": _str}),
        "right": _obj({"expr": _str, "note": _str}),
        "reason": _str,
        "figure": _obj({
            "kind": {"type": "string", "enum": ["none", "function", "numberline", "geometry"]},
            "fn": {"type": "string", "enum": ["linear", "quadratic", "inverse"]},
            "a": _num, "b": _num, "h": _num, "k": _num,
            "xmin": _num, "xmax": _num, "ymin": _num, "ymax": _num,
            "points": {"type": "array", "items": _obj({"x": _num, "y": _num, "label": _str})},
            "arrows": {"type": "array", "items": _obj({"from": _num, "to": _num})},
            "elements": {"type": "array", "items": _obj({
                "type": {"type": "string", "enum": ["point", "segment", "circle", "angle", "label"]},
                "x1": _num, "y1": _num, "x2": _num, "y2": _num, "x3": _num, "y3": _num, "r": _num, "text": _str,
            })},
        }),
        "caption": _str,
    })},
    "pitfalls": {"type": "array", "items": _str},
    "footer": _str,
})


def _cut(text, key: str) -> str:
    t = " ".join(str(text or "").split())
    n = LIMITS[key]
    if len(t) <= n:
        return t
    t = t[: n - 1]
    cut = max(t.rfind(c) for c in "。！？；")  # 優先在句尾斷，不要切在句子中間
    if cut >= n // 2:
        return t[: cut + 1]
    cut = max(t.rfind(c) for c in "，、")
    if cut >= n // 2:
        t = t[:cut]
    if t.count("$") % 2:  # 截斷在公式中間：整段沒收尾的公式拿掉，免得 KaTeX 顯示半截原始碼
        t = t[: t.rfind("$")].rstrip()
    return t + "…"


_SUP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ", "0123456789+-=()ni")
_SUP_RE = re.compile("[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ]+")


def _lbl(text) -> str:
    """圖上標籤：英文字母斜體（像 KaTeX 變數）、² ³ 或 ^n 改成真正的上標，字型大小一致。"""
    t = _cut(text, "tag")
    t = _SUP_RE.sub(lambda m: "^{" + m.group(0).translate(_SUP) + "}", t)
    out = ""
    for m in re.finditer(r"\^(\{[^}]*\}|-?\w)|[A-Za-z]+|[^A-Za-z^]+|\^", t):
        g = m.group(0)
        if g.startswith("^") and len(g) > 1:
            sup = g[1:].strip("{}")
            out += f'<tspan baseline-shift="super" font-size="70%">{escape(sup)}</tspan>'
        elif g.isascii() and g.isalpha():
            out += f'<tspan class="v">{escape(g)}</tspan>'
        else:
            out += escape(g)
    return out


def _clamp(x, y, text, anchor="start"):
    w = len(str(text or "")) * 9
    lo = 4 + (w / 2 if anchor == "middle" else 0)
    hi = FIG_W - 4 - (w / 2 if anchor == "middle" else w)
    return min(max(x, lo), max(lo, hi)), min(max(y, 18), FIG_H - 6)


def _text(x, y, text, anchor="start") -> str:
    x, y = _clamp(x, y, text, anchor)
    mid = ' text-anchor="middle" dominant-baseline="central"' if anchor == "middle" else ""
    return f'<text x="{x:.1f}" y="{y:.1f}" class="lbl"{mid}>{_lbl(text)}</text>'


def _f(v) -> Optional[float]:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) and abs(x) <= 1000 else None


# ---------- 圖形：只接受白名單參數，自己畫固定大小的 SVG ----------
def _svg(body: str) -> str:
    return (f'<svg viewBox="0 0 {FIG_W} {FIG_H}" width="{FIG_W}" height="{FIG_H}" xmlns="http://www.w3.org/2000/svg" '
            f'role="img" class="card-fig">{body}</svg>')


def _fig_function(f: dict) -> Optional[str]:
    fn = f.get("fn")
    a, b, h, k = (_f(f.get(x)) for x in ("a", "b", "h", "k"))
    x0, x1, y0, y1 = (_f(f.get(x)) for x in ("xmin", "xmax", "ymin", "ymax"))
    if fn not in ("linear", "quadratic", "inverse") or None in (a, x0, x1, y0, y1) or a == 0:
        return None
    if not (x0 < x1 and y0 < y1 and x1 - x0 <= 40 and y1 - y0 <= 200):
        return None
    b, h, k = b or 0.0, h or 0.0, k or 0.0
    pad = 20

    def sx(x):
        return pad + (x - x0) / (x1 - x0) * (FIG_W - 2 * pad)

    def sy(y):
        return FIG_H - pad - (y - y0) / (y1 - y0) * (FIG_H - 2 * pad)

    def fx(x):
        if fn == "linear":
            return a * x + b
        if fn == "quadratic":
            return a * (x - h) ** 2 + k
        return None if abs(x) < 1e-9 else a / x

    parts, seg = [], []
    for i in range(201):  # 自己取樣，不讓 AI 給路徑
        x = x0 + (x1 - x0) * i / 200
        y = fx(x)
        if y is None or not (y0 <= y <= y1):
            if len(seg) > 1:
                parts.append(seg)
            seg = []
            continue
        seg.append(f"{sx(x):.1f},{sy(y):.1f}")
    if len(seg) > 1:
        parts.append(seg)
    if not parts:
        return None
    body = ""
    if x0 <= 0 <= x1:
        body += f'<line x1="{sx(0):.1f}" y1="{pad}" x2="{sx(0):.1f}" y2="{FIG_H - pad}" class="axis"/>'
    if y0 <= 0 <= y1:
        body += f'<line x1="{pad}" y1="{sy(0):.1f}" x2="{FIG_W - pad}" y2="{sy(0):.1f}" class="axis"/>'
    body += "".join(f'<polyline points="{" ".join(s)}" class="curve"/>' for s in parts)
    for p in (f.get("points") or [])[:3]:
        px, py = _f(p.get("x")), _f(p.get("y"))
        if px is None or py is None or not (x0 <= px <= x1 and y0 <= py <= y1):
            continue
        body += (f'<circle cx="{sx(px):.1f}" cy="{sy(py):.1f}" r="4" class="dot"/>' +
                 _text(sx(px) + 6, sy(py) - 6, p.get("label")))
    return _svg(body)


def _fig_numberline(f: dict) -> Optional[str]:
    lo, hi = _f(f.get("xmin")), _f(f.get("xmax"))
    if lo is None or hi is None or not (lo < hi and hi - lo <= 40):
        return None
    pad, y = 24, FIG_H / 2

    def sx(x):
        return pad + (x - lo) / (hi - lo) * (FIG_W - 2 * pad)

    body = ('<defs><marker id="ah" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" '
            'orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#c2412b"/></marker></defs>')
    body += f'<line x1="{pad - 10}" y1="{y}" x2="{FIG_W - pad + 10}" y2="{y}" class="axis"/>'
    step = 1 if hi - lo <= 20 else 5
    t = math.ceil(lo / step) * step
    while t <= hi:
        body += (f'<line x1="{sx(t):.1f}" y1="{y - 5}" x2="{sx(t):.1f}" y2="{y + 5}" class="axis"/>'
                 f'<text x="{sx(t):.1f}" y="{y + 22}" class="tick">{str(int(t) if t == int(t) else t).replace("-", "−")}</text>')
        t += step
    for ar in (f.get("arrows") or [])[:3]:
        a, b = _f(ar.get("from")), _f(ar.get("to"))
        if a is None or b is None or not (lo <= a <= hi and lo <= b <= hi) or a == b:
            continue
        mid = (sx(a) + sx(b)) / 2
        body += (f'<path d="M{sx(a):.1f},{y - 8} Q{mid:.1f},{y - 60} {sx(b):.1f},{y - 8}" class="arrow" '
                 f'marker-end="url(#ah)"/>')
    for p in (f.get("points") or [])[:6]:
        px = _f(p.get("x"))
        if px is None or not (lo <= px <= hi):
            continue
        body += (f'<circle cx="{sx(px):.1f}" cy="{y}" r="5" class="dot"/>' +
                 _text(sx(px), y + 40, p.get("label"), "middle"))
    return _svg(body)


def _fig_blocks(f: dict) -> Optional[str]:
    """三視圖：用「每一格疊幾個方塊」畫出立體圖＋正視、俯視、右視。
    grid[0] 是最前面一排，每排由左到右；每格 0～3。show 可選 iso/front/top/right（預設全顯示）。"""
    grid = f.get("grid")
    if not isinstance(grid, list) or not (1 <= len(grid) <= 3):
        return None
    cols = len(grid[0]) if isinstance(grid[0], list) else 0
    if not (1 <= cols <= 4):
        return None
    g = []
    for row in grid:
        if not isinstance(row, list) or len(row) != cols:
            return None
        vals = [_f(v) for v in row]
        if any(v is None or v < 0 or v > 3 or v != int(v) for v in vals):
            return None
        g.append([int(v) for v in vals])
    if not any(any(r) for r in g):
        return None
    shows = f.get("show") or ["iso", "front", "top", "right"]
    rows = len(g)
    front = [max(g[r][c] for r in range(rows)) for c in range(cols)]   # 由左到右
    right = [max(g[r]) for r in range(rows)]                           # 前排在左、後排在右
    body = ""
    if "iso" in shows:
        s, d = 28, 12  # 方塊邊長、每往後一排的位移
        ox, oy = 12, FIG_H - 34
        for r in range(rows - 1, -1, -1):
            for c in range(cols):
                for z in range(g[r][c]):
                    x = ox + c * s + r * d
                    y = oy - z * s - r * d
                    body += (f'<polygon points="{x},{y} {x + s},{y} {x + s},{y - s} {x},{y - s}" class="blk"/>'
                             f'<polygon points="{x},{y - s} {x + s},{y - s} {x + s + d},{y - s - d} {x + d},{y - s - d}" class="blk top"/>'
                             f'<polygon points="{x + s},{y} {x + s + d},{y - d} {x + s + d},{y - s - d} {x + s},{y - s}" class="blk side"/>')
        body += _text(ox, FIG_H - 8, "立體圖")
    cell = 18
    vx = 170

    def draw(heights, label, y_top):
        out = ""
        base = y_top + 3 * cell
        for i, h in enumerate(heights):
            for z in range(h):
                out += f'<rect x="{vx + i * cell}" y="{base - (z + 1) * cell}" width="{cell}" height="{cell}" class="blk"/>'
        return out + _text(vx + len(heights) * cell + 10, base - cell, label)

    names = {"front": "正視", "right": "右視"}
    y = 6
    for key in ("front", "top", "right"):
        if key not in shows:
            continue
        if key == "top":
            for r in range(rows):
                for c in range(cols):
                    if g[r][c]:
                        # 俯視：最前排畫在最下面
                        body += (f'<rect x="{vx + c * cell}" y="{y + 3 * cell - (r + 1) * cell}" width="{cell}" '
                                 f'height="{cell}" class="blk"/>')
            body += _text(vx + cols * cell + 10, y + 2 * cell, "俯視")
        else:
            body += draw(front if key == "front" else right, names[key], y)
        y += 3 * cell + 9
    return _svg(body)


def _fig_geometry(f: dict) -> Optional[str]:
    els = f.get("elements") or []
    if not els or len(els) > 15:
        return None
    pad = 20
    scale = (FIG_H - 2 * pad) / 10

    def P(x, y):
        return pad + 50 + x * scale, FIG_H - pad - y * scale

    body = ""
    for e in els:
        c = {k: _f(e.get(k)) for k in ("x1", "y1", "x2", "y2", "x3", "y3", "r")}
        need = {"point": ("x1", "y1"), "label": ("x1", "y1"), "segment": ("x1", "y1", "x2", "y2"),
                "circle": ("x1", "y1", "r"), "angle": ("x1", "y1", "x2", "y2", "x3", "y3")}.get(e.get("type"))
        if not need or any(c[k] is None or not (0 <= c[k] <= 10) for k in need):
            return None  # 任何一個元素不合法：整格圖不畫
        if e["type"] == "point":
            x, y = P(c["x1"], c["y1"])
            body += f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" class="dot"/>'
            if e.get("text"):
                body += _text(x + 6, y - 6, e["text"])
        elif e["type"] == "label":
            x, y = P(c["x1"], c["y1"])
            body += _text(x, y, e.get("text"), "middle")
        elif e["type"] == "segment":
            (ax, ay), (bx, by) = P(c["x1"], c["y1"]), P(c["x2"], c["y2"])
            cls = "curve dash" if e.get("dash") else "curve"
            body += f'<line x1="{ax:.1f}" y1="{ay:.1f}" x2="{bx:.1f}" y2="{by:.1f}" class="{cls}"/>'
        elif e["type"] == "circle":
            x, y = P(c["x1"], c["y1"])
            body += f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{c["r"] * scale:.1f}" class="ring"/>'
        else:  # angle：頂點 (x2,y2)，兩邊指向 (x1,y1)、(x3,y3)
            vx, vy = P(c["x2"], c["y2"])
            ux, uy = P(c["x1"], c["y1"])
            wx, wy = P(c["x3"], c["y3"])
            a1, a2 = math.atan2(uy - vy, ux - vx), math.atan2(wy - vy, wx - vx)
            r = 18
            sx1, sy1 = vx + r * math.cos(a1), vy + r * math.sin(a1)
            sx2, sy2 = vx + r * math.cos(a2), vy + r * math.sin(a2)
            sweep = 1 if (a2 - a1) % (2 * math.pi) < math.pi else 0
            body += f'<path d="M{sx1:.1f},{sy1:.1f} A{r},{r} 0 0 {sweep} {sx2:.1f},{sy2:.1f}" class="arc"/>'
            if e.get("text"):
                body += _text(vx + 22, vy - 8, e["text"])
    return _svg(body)


def render_figure(f: dict) -> Optional[str]:
    """回傳安全的 SVG 字串；參數不合法回 None（模板改顯示文字說明）。"""
    if not isinstance(f, dict):
        return None
    kind = f.get("kind")
    try:
        if kind == "function":
            return _fig_function(f)
        if kind == "numberline":
            return _fig_numberline(f)
        if kind == "geometry":
            return _fig_geometry(f)
        if kind == "blocks":  # 只給網站內建的單元重點卡用；AI 的 schema 不含這種圖
            return _fig_blocks(f)
    except (TypeError, ValueError, ZeroDivisionError, OverflowError):
        return None
    return None


# ---------- 清理 AI 輸出 ----------
def sanitize(raw: dict) -> dict:
    """把 AI（或種子資料）的 JSON 變成安全、長度受限的卡片資料。不信任任何欄位。"""
    raw = raw if isinstance(raw, dict) else {}
    out = {
        "unitTitle": _cut(raw.get("unitTitle"), "subtitle"),
        "title": _cut(raw.get("title"), "title") or "重點整理",
        "subtitle": _cut(raw.get("subtitle"), "subtitle"),
        "banner": [_cut(x, "banner") for x in (raw.get("banner") or [])[:3] if str(x or "").strip()],
        "sections": [],
        "pitfalls": [_cut(x, "pitfall") for x in (raw.get("pitfalls") or [])[:MAX_PITFALLS] if str(x or "").strip()],
        "footer": _cut(raw.get("footer"), "footer"),
    }
    for s in (raw.get("sections") or [])[:MAX_SECTIONS]:
        if not isinstance(s, dict):
            continue
        t = s.get("type")
        sec = {"type": t, "heading": _cut(s.get("heading"), "heading")}
        if t == "rule":
            sec.update(rule=_cut(s.get("rule"), "rule"), example=_cut(s.get("example"), "example"),
                       tag=_cut(s.get("tag"), "tag"))
        elif t == "compare":
            sides = []
            for side in ("left", "right"):
                v = s.get(side) if isinstance(s.get(side), dict) else {}
                sides.append({"expr": _cut(v.get("expr"), "expr"), "note": _cut(v.get("note"), "note")})
            sec.update(left=sides[0], right=sides[1], reason=_cut(s.get("reason"), "reason"))
        elif t == "figure":
            sec.update(figure=s.get("figure") if isinstance(s.get("figure"), dict) else {},
                       caption=_cut(s.get("caption"), "caption"))
        else:
            continue
        out["sections"].append(sec)
    return out


def for_template(data: dict) -> dict:
    """把存起來的卡片資料轉成模板用的：圖形在這裡才畫成 SVG（每次都重新驗證）。"""
    d = sanitize(data)
    for s in d["sections"]:
        if s["type"] == "figure":
            s["svg"] = render_figure(s.get("figure"))
    return d


# ---------- 選單元、整理學生資料、提示詞 ----------
CARD_SYSTEM = """你是國中數學老師，要替「這一位學生」做一張重點整理卡。
只輸出符合 JSON schema 的資料，由網站排版，你不要寫 HTML、SVG 或 Markdown。

內容規則：
1. 例子只能用這位學生錯過、問過的觀念出題，但要換數字；絕對不能出現他原題的答案。
2. 數學一定要正確。每一個等式都自己再驗算一次；不確定就不要寫。
3. 用語口語、短句，像學長姐講給學弟妹聽。數學式用 $...$ 包起來（網站用 KaTeX 排版）。
4. sections 最多 6 個。type：
   - rule：一條規則。rule 放公式或規則，example 放一行換數字的例子，tag 放 2～6 字的小標籤。
   - compare：左右對照「長得像但答案不同」的兩個式子，expr 放式子和結果，note 放一行說明，reason 放一行理由。
   - figure：只有真的需要圖（數線、函數、幾何）才用，只能填參數，不能畫圖。數線用 xmin/xmax、points、arrows；
     函數只能是 linear(y=ax+b)、quadratic(y=a(x-h)^2+k)、inverse(y=a/x)；幾何座標都在 0～10。用不到的欄位填 0、空字串或空陣列。
5. banner 放 1～3 行這個單元最核心的一句話；pitfalls 最多 3 條這位學生最容易錯的地方；footer 一句結語。
6. 每格都要短：規則 60 字內、理由 50 字內。寫不下就拆成兩格或刪掉。"""


def pick_unit(student_id: str) -> Optional[str]:
    """選這位學生最需要的單元：未理解的錯題數＋提問次數最多的單元。已經整理過、沒有新錯題的單元不選。"""
    from collections import Counter

    from core.models import Problem, StudentQuestion

    from .card_status import unit_status

    fresh = {r["unit"].id for r in unit_status(student_id) if r["state"] == "fresh"}
    c = Counter()
    for p in Problem.objects.filter(student_id=student_id, unit__isnull=False, self_understood_at__isnull=True):
        c[p.unit_id] += 2
    for q in StudentQuestion.objects.filter(student_id=student_id, problem__unit__isnull=False).select_related("problem"):
        c[q.problem.unit_id] += 1
    for u in fresh:
        c.pop(u, None)
    return c.most_common(1)[0][0] if c else None


def build_prompt(student_id: str, unit_id: str) -> str:
    from core.models import Problem, StudentQuestion, Unit
    from core.tags import ERROR_TAGS

    labels = {t["id"]: t["label"] for t in ERROR_TAGS}
    unit = Unit.objects.get(id=unit_id)
    lines = [f"單元：{unit.volume} {unit.section} {unit.title}", "", "這位學生在這個單元錯過的題目："]
    for p in Problem.objects.filter(student_id=student_id, unit_id=unit_id).order_by("-created_at")[:8]:
        tags = "、".join(labels.get(t, t) for t in (p.tag_ids or [])) or "錯因待判定"
        lines.append(f"- 題目：{p.question_text}｜學生寫：{p.original_answer or '（沒寫）'}｜錯因：{tags}"
                     + (f"｜觀察：{p.error_evidence}" if p.error_evidence else ""))
    qs = StudentQuestion.objects.filter(student_id=student_id, problem__unit_id=unit_id).order_by("-created_at")[:10]
    stuck = [q.stuck_step for q in qs if q.stuck_step]
    asked = list(dict.fromkeys(q.message for q in qs if q.message not in ("請給我提示", "我還是不會，請給我詳解")))
    if stuck:
        lines += ["", "他常說自己卡在：" + "、".join(dict.fromkeys(stuck))]
    if asked:
        lines += ["", "他問過的問題："] + [f"- {m}" for m in asked[:6]]
    lines += ["", f"請做一張「{unit.title}」的重點卡，unitTitle 填「{unit.title}」。"]
    return "\n".join(lines)

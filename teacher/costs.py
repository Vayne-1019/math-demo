"""老師後台「AI 費用報表」：把 UsageLog（每次 AI 呼叫一筆）換算成每位學生的估計花費（新台幣）。

計算方式（每一筆成功、非模擬的呼叫）：
1. 有 token 數、且模型在 PRICES_USD 裡 → token 數 × 官方單價 × 匯率（「實算」）
2. 其他（例如 MaiAgent 沒回傳用量）→ 用每次固定估價（「估算」）
只讀資料，不改任何既有表格。匯率與固定估價可用環境變數覆寫，不必改程式。
"""
import os
from collections import defaultdict
from datetime import date, datetime, time

from django.utils import timezone

from core.models import UsageLog

# 每 100 萬 token 的美元單價（讀入, 寫出），Anthropic 官方價格
PRICES_USD = {
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-opus-5-5": (4.0, 20.0),
    "claude-haiku-5-5": (0.10, 0.50),
}
PURPOSE_LABEL = {"chat": "提示／詳解／追問", "generate_check": "出同類題", "evaluate_reasoning": "檢核說明",
                 "study_card": "重點卡"}
_DEFAULT_FLAT = {"chat": 0.4, "generate_check": 0.6, "evaluate_reasoning": 0.6, "study_card": 4.0}


def _f(name, default):
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return float(default)


def usd_to_twd() -> float:
    return _f("COST_USD_TWD", 32)


def flat_twd(purpose: str) -> float:
    return _f(f"COST_FLAT_{purpose.upper()}", _DEFAULT_FLAT.get(purpose, 0.5))


def log_cost(log) -> tuple[float, bool]:
    """回傳 (新台幣, 是否實算)。"""
    model = log.model or ""
    if log.input_tokens is not None and log.output_tokens is not None:
        for key, (pin, pout) in PRICES_USD.items():
            if model.startswith(key):
                usd = log.input_tokens * pin / 1e6 + log.output_tokens * pout / 1e6
                return usd * usd_to_twd(), True
    return flat_twd(log.purpose), False


def month_range(month):
    """'2026-12' → ('2026-12', 該月 1 日 00:00, 下月 1 日 00:00)，台北時間；格式不對就用本月。"""
    now = timezone.localtime()
    try:
        y, m = (int(x) for x in (month or "").split("-"))
        date(y, m, 1)
    except (ValueError, TypeError):
        y, m = now.year, now.month
    tz = now.tzinfo
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    start = datetime.combine(date(y, m, 1), time.min, tzinfo=tz)
    end = datetime.combine(date(ny, nm, 1), time.min, tzinfo=tz)
    return f"{y:04d}-{m:02d}", start, end


def cost_report(students: list, month) -> dict:
    """students：已通過權限檢查的學生。只算成功（ok=True）且非模擬模式的呼叫。"""
    label, start, end = month_range(month)
    ids = [s.id for s in students]
    names = {s.id: s.display_name for s in students}
    logs = (UsageLog.objects.filter(user_id__in=ids, ok=True, created_at__gte=start, created_at__lt=end)
            .exclude(mode="mock").order_by("created_at"))
    per: dict = {}
    details = []
    for lg in logs:
        twd, exact = log_cost(lg)
        r = per.setdefault(lg.user_id, {"calls": 0, "twd": 0.0, "estimated": 0, "by": defaultdict(lambda: [0, 0.0])})
        r["calls"] += 1
        r["twd"] += twd
        r["estimated"] += 0 if exact else 1
        r["by"][lg.purpose][0] += 1
        r["by"][lg.purpose][1] += twd
        details.append({"name": names.get(lg.user_id, ""), "at": timezone.localtime(lg.created_at),
                        "purpose": PURPOSE_LABEL.get(lg.purpose, lg.purpose), "model": lg.model or lg.mode,
                        "inTok": lg.input_tokens, "outTok": lg.output_tokens, "twd": twd, "exact": exact})
    rows = []
    for s in students:
        r = per.get(s.id, {"calls": 0, "twd": 0.0, "estimated": 0, "by": {}})
        rows.append({"id": s.id, "name": s.display_name, "calls": r["calls"], "twd": r["twd"],
                     "estimated": r["estimated"],
                     "by": [(PURPOSE_LABEL.get(p, p), n, t) for p, (n, t) in r["by"].items()]})
    rows.sort(key=lambda r: -r["twd"])
    return {"month": label, "rows": rows, "details": details, "rate": usd_to_twd(),
            "totalTwd": sum(r["twd"] for r in rows), "totalCalls": sum(r["calls"] for r in rows)}

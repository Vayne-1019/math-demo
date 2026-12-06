"""三套教材：部定課本（7A～9B）、康橋 G7、康橋 G8。單元代號開頭就分得出屬於哪一套。"""
CURRICULA = [("TW", "部定課本"), ("G7", "康橋 G7"), ("G8", "康橋 G8")]
LABELS = dict(CURRICULA)


def of_unit(unit_id: str) -> str:
    """單元屬於哪套教材：G7-…、G8-… 是康橋，其餘是部定。"""
    head = (unit_id or "")[:2]
    return head if head in ("G7", "G8") else "TW"


def of_user(user) -> str:
    """學生的教材（老師端設定）。登入資訊物件沒有這個欄位，所以一律回資料庫查；查不到當部定。"""
    from core.models import User

    if user is None:
        return "TW"
    c = User.objects.filter(id=user.id).values_list("curriculum", flat=True).first()
    return c if c in LABELS else "TW"

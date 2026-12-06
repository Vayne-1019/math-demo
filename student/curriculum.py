"""可看範圍：部定課本六冊（一上～三下）＋康橋 G7、G8。單元代號前兩碼就是它屬於哪一項。
老師替每位學生勾選；什麼都沒勾 = 全部都看得到（舊帳號不受影響）。"""
SCOPES = [("7A", "一上"), ("7B", "一下"), ("8A", "二上"), ("8B", "二下"), ("9A", "三上"), ("9B", "三下"),
          ("G7", "康橋 G7"), ("G8", "康橋 G8")]
ALL = [k for k, _ in SCOPES]
# 老師看「單元重點」時的三個分頁
CURRICULA = [("TW", "部定課本"), ("G7", "康橋 G7"), ("G8", "康橋 G8")]


def of_unit(unit_id: str) -> str:
    """單元屬於哪套教材（分頁、上一單元／下一單元用）：G7-…、G8-… 是康橋，其餘是部定。"""
    head = (unit_id or "")[:2]
    return head if head in ("G7", "G8") else "TW"


def scope_of_unit(unit_id: str) -> str:
    return (unit_id or "")[:2]


def clean(values) -> list:
    """只留認得的選項，照固定順序。"""
    vals = set(values or [])
    return [k for k in ALL if k in vals]


def checked(user) -> list:
    """老師替這位學生勾了哪些（可能是空的）。登入資訊物件沒有這個欄位，所以回資料庫查。"""
    from core.models import User

    if user is None:
        return []
    return clean(User.objects.filter(id=user.id).values_list("scopes", flat=True).first())


def of_user(user) -> list:
    """學生實際看得到的範圍：沒勾 = 全部。"""
    return checked(user) or list(ALL)

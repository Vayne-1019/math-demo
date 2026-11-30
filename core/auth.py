"""身分轉接點：其他分支一律 `from core.auth import auth`。整合後指向 B1 的 accounts.services（真實登入 cookie）。"""
from accounts.services import auth  # noqa: F401

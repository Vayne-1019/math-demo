"""身分轉接點：其他分支一律 `from core.auth import auth`。整合時主幹改指 accounts.services。"""
from core.auth_stub import stub_auth as auth  # noqa: F401

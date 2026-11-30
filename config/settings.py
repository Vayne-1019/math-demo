"""Django 設定（主幹維護）。所有機密由 .env 讀取，見 .env.example。"""
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(DJANGO_DEBUG=(bool, False))
environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("DJANGO_SECRET_KEY", default="") or "dev-insecure-key-change-me"
DEBUG = env("DJANGO_DEBUG")
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1", "testserver"])

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    "rest_framework",
    "core",
    "accounts",
    "student",
    "teacher",
    "aiclient",
    "checks",
    "videos",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "core.context_processors.flags",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# 決策 T10：未設定 DATABASE_URL 時用 SQLite（本機開發）；部署與並發測試用 PostgreSQL。
_SQLITE_URL = f"sqlite:///{(BASE_DIR / 'db.sqlite3').as_posix()}"
# 空字串視同未設定（.env 範本裡 DATABASE_URL= 是空的）
DATABASES = {"default": env.db_url_config(env.str("DATABASE_URL", default="") or _SQLITE_URL)}

AUTH_USER_MODEL = "core.User"
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]

LANGUAGE_CODE = "zh-hant"
TIME_ZONE = "Asia/Taipei"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# 本機用 locmem（登入頻率限制用；整合時再評估）
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

REST_FRAMEWORK = {
    "EXCEPTION_HANDLER": "core.api_error.exception_handler",
    "DEFAULT_AUTHENTICATION_CLASSES": [],  # 身分由 core.auth 處理
    "DEFAULT_PERMISSION_CLASSES": [],
    "UNAUTHENTICATED_USER": None,
}

AI_MODE = env("AI_MODE", default="mock")
MAIAGENT_API_KEY = env("MAIAGENT_API_KEY", default="")
MAIAGENT_CHATBOT_ID = env("MAIAGENT_CHATBOT_ID", default="")
MAIAGENT_BASE_URL = env("MAIAGENT_BASE_URL", default="https://api.maiagent.ai/api/v1")
# Claude API（AI_MODE=claude）：金鑰只放 .env／Render 環境變數，不得 commit
ANTHROPIC_API_KEY = env("ANTHROPIC_API_KEY", default="")
CLAUDE_MODEL = env("CLAUDE_MODEL", default="claude-opus-5-5")  # 可改 claude-sonnet-5-5、claude-haiku-5-5
CLAUDE_EFFORT = env("CLAUDE_EFFORT", default="low")  # low | medium | high：越高越貴越慢
AI_DAILY_CALL_LIMIT = env.int("AI_DAILY_CALL_LIMIT", default=300)
WEBCHAT_EMBED_URL = env("WEBCHAT_EMBED_URL", default="")

# 學生上傳的照片／PDF：存在不公開的資料夾，只透過 /api/attachments/<id> 經權限檢查後讀取
PRIVATE_UPLOAD_DIR = Path(env("PRIVATE_UPLOAD_DIR", default=str(BASE_DIR / "uploads")))
UPLOAD_MAX_BYTES = env.int("UPLOAD_MAX_BYTES", default=20 * 1024 * 1024)  # 每個檔案 20 MB
DATA_UPLOAD_MAX_MEMORY_SIZE = UPLOAD_MAX_BYTES + 1024 * 1024

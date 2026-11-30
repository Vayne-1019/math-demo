"""Django 設定（主幹維護）。所有機密由 .env 讀取，見 .env.example。"""
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(DJANGO_DEBUG=(bool, False))
environ.Env.read_env(BASE_DIR / ".env")

DEBUG = env("DJANGO_DEBUG")
SECRET_KEY = env("DJANGO_SECRET_KEY", default="")
if not SECRET_KEY:
    if not DEBUG and env.bool("DJANGO_REQUIRE_SECRET", default=False):
        raise RuntimeError("正式環境必須設定 DJANGO_SECRET_KEY")
    SECRET_KEY = "dev-insecure-key-change-me"
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1", "testserver"])
CSRF_TRUSTED_ORIGINS = env.list("DJANGO_CSRF_TRUSTED_ORIGINS", default=[])
# Render 會自動給 RENDER_EXTERNAL_HOSTNAME（例如 math-demo.onrender.com），自動加入允許清單
_render_host = env("RENDER_EXTERNAL_HOSTNAME", default="")
if _render_host:
    ALLOWED_HOSTS.append(_render_host)
    CSRF_TRUSTED_ORIGINS.append(f"https://{_render_host}")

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
    "whitenoise.middleware.WhiteNoiseMiddleware",  # 正式環境由 Django 自己提供 CSS/JS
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
# Neon 等雲端 PostgreSQL：連線字串要帶 ?sslmode=require；保持連線 60 秒減少重連成本
if DATABASES["default"]["ENGINE"].endswith("postgresql"):
    DATABASES["default"]["CONN_MAX_AGE"] = env.int("DB_CONN_MAX_AGE", default=60)
    DATABASES["default"]["CONN_HEALTH_CHECKS"] = True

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
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    # 壓縮但不用 manifest：沒跑 collectstatic 的環境（例如測試）也不會壞
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

# 正式環境（DEBUG=false）的安全設定；Render 在前面做 HTTPS，用標頭判斷原本是不是 https
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = env.bool("DJANGO_SSL_REDIRECT", default=False)  # render.yaml 設 true
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = env.int("DJANGO_HSTS_SECONDS", default=3600)
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = "same-origin"
    X_FRAME_OPTIONS = "DENY"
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
CLAUDE_MODEL = env("CLAUDE_MODEL", default="claude-sonnet-5-5")  # 可改 claude-opus-5-5、claude-haiku-5-5
CLAUDE_EFFORT = env("CLAUDE_EFFORT", default="low")  # 聊天：low | medium | high，越高越貴越慢
CLAUDE_EFFORT_CHECK = env("CLAUDE_EFFORT_CHECK", default="medium")  # 出同類題、評估說明
# 面試展示／測試期間：每個帳號每天（台北時間）最多幾則 AI 回覆；0 或不設＝不限制
AI_USER_DAILY_LIMIT = env.int("AI_USER_DAILY_LIMIT", default=0)
# 重點卡：品質優先（一個學生偶爾產一張），預設 Opus 5.5、effort medium
CARD_MODEL = env("CARD_MODEL", default="claude-opus-5-5")
CARD_EFFORT = env("CARD_EFFORT", default="medium")
AI_DAILY_CALL_LIMIT = env.int("AI_DAILY_CALL_LIMIT", default=300)
WEBCHAT_EMBED_URL = env("WEBCHAT_EMBED_URL", default="")

# 學生上傳的照片／PDF：存在不公開的資料夾，只透過 /api/attachments/<id> 經權限檢查後讀取
PRIVATE_UPLOAD_DIR = Path(env("PRIVATE_UPLOAD_DIR", default=str(BASE_DIR / "uploads")))
UPLOAD_MAX_BYTES = env.int("UPLOAD_MAX_BYTES", default=20 * 1024 * 1024)  # 每個檔案 20 MB
DATA_UPLOAD_MAX_MEMORY_SIZE = UPLOAD_MAX_BYTES + 1024 * 1024

# 首頁是否公開展示測試帳號表（正式站預設關閉，避免公開管理者密碼）
SHOW_DEMO_ACCOUNTS = env.bool("SHOW_DEMO_ACCOUNTS", default=DEBUG)

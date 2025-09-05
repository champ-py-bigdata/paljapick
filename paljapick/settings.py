"""
Django settings for paljapick project.
"""

from pathlib import Path
import os
from dotenv import load_dotenv

# ──────────────────────────────────────────────────────────────────────
# 기본 경로 & .env
# ──────────────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(dotenv_path=BASE_DIR / ".env")  # 프로젝트 루트의 .env 로드

# (선택) mysqlclient 대신 PyMySQL 사용할 때 자동 호환
try:
    import pymysql  # pip install PyMySQL
    pymysql.install_as_MySQLdb()
except Exception:
    pass

# ──────────────────────────────────────────────────────────────────────
# 보안/디버그
# ──────────────────────────────────────────────────────────────────────
SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-unsafe")  # 운영은 .env로 주입 필수
DEBUG = os.getenv("DEBUG", "1") == "1"

ALLOWED_HOSTS = [h.strip() for h in os.getenv("ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")]

# ──────────────────────────────────────────────────────────────────────
# CORS / CSRF
# ──────────────────────────────────────────────────────────────────────
CORS_ALLOWED_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]
CORS_ALLOW_CREDENTIALS = True  # 세션/쿠키 로그인 유지 시 필요

CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.getenv("CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]

# ──────────────────────────────────────────────────────────────────────
# 앱
# ──────────────────────────────────────────────────────────────────────
INSTALLED_APPS = [
    # Django 기본
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",

    # 3rd-party
    "rest_framework",
    "corsheaders",

    # Local apps (사용 중인 것만)
    "core",
    "web",
    "consult",
    "saju",
    # "api",     # ← 제거
    # "chatbot", # ← 제거
    # "users",   # ← 제거
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",  # CORS는 되도록 상단
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

# ── URL/WSGI ──────────────────────────────────────────────────────────
ROOT_URLCONF = "paljapick.urls"
WSGI_APPLICATION = "paljapick.wsgi.application"

# ──────────────────────────────────────────────────────────────────────
# 템플릿
#  - 전역 templates/ 를 우선(서브에서 가져온 templates/saju/** 반영)
#  - web/templates 는 보조
# ──────────────────────────────────────────────────────────────────────
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [
            BASE_DIR / "templates",          # 전역 템플릿 (예: templates/saju/**) 우선
            BASE_DIR / "web" / "templates",  # 웹 전용 템플릿
        ],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# ──────────────────────────────────────────────────────────────────────
# 데이터베이스
# ──────────────────────────────────────────────────────────────────────
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.mysql",
        "NAME": os.getenv("DB_NAME", "palja_db"),
        "USER": os.getenv("DB_USER", "django"),
        "PASSWORD": os.getenv("DB_PASSWORD", "1234"),
        "HOST": os.getenv("DB_HOST", "127.0.0.1"),
        "PORT": os.getenv("DB_PORT", "3306"),
        "OPTIONS": {"charset": "utf8mb4"},
    }
}

# ──────────────────────────────────────────────────────────────────────
# 인증/리다이렉트
# ──────────────────────────────────────────────────────────────────────
# web/urls.py 에서 path("login", ...), path("logout", ...) 처럼
# 슬래시 없이 정의했다면 아래도 동일하게 맞춥니다.
LOGIN_URL = "/login"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/"

# ──────────────────────────────────────────────────────────────────────
# 패스워드 검증
# ──────────────────────────────────────────────────────────────────────
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# ──────────────────────────────────────────────────────────────────────
# 국제화/시간대
# ──────────────────────────────────────────────────────────────────────
LANGUAGE_CODE = "ko-kr"
TIME_ZONE = "Asia/Seoul"
USE_I18N = True
USE_TZ = True  # DB에는 UTC 저장, 표시/입력은 Asia/Seoul 기준

# ──────────────────────────────────────────────────────────────────────
# 정적/미디어
# ──────────────────────────────────────────────────────────────────────
STATIC_URL = "/static/"

# 개발 중 정적 탐색 경로(존재할 때만 추가)
STATICFILES_DIRS = []
if (BASE_DIR / "web" / "static").exists():
    STATICFILES_DIRS.append(BASE_DIR / "web" / "static")
# (루트 static 폴더는 삭제했으니 더 이상 추가하지 않음)

# 배포 시 collectstatic 결과 경로
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# ──────────────────────────────────────────────────────────────────────
# DRF
# ──────────────────────────────────────────────────────────────────────
REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ("rest_framework.renderers.JSONRenderer",),
}

# ──────────────────────────────────────────────────────────────────────
# 이메일(SMTP)
# ──────────────────────────────────────────────────────────────────────
EMAIL_BACKEND = os.getenv("EMAIL_BACKEND", "django.core.mail.backends.smtp.EmailBackend")
EMAIL_HOST = os.getenv("EMAIL_HOST", "smtp.gmail.com")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.getenv("EMAIL_USE_TLS", "True") == "True"
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", EMAIL_HOST_USER)
EMAIL_SUBJECT_PREFIX = os.getenv("EMAIL_SUBJECT_PREFIX", "")
# 개발 중 콘솔로만 확인하려면 .env에서:
# EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend

# ──────────────────────────────────────────────────────────────────────
# LLM 환경 (시연용)
# ──────────────────────────────────────────────────────────────────────
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "openai")  # "openai" | "gemini"

OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

# ──────────────────────────────────────────────────────────────────────
# 앱 옵션
# ──────────────────────────────────────────────────────────────────────
CHAT_HISTORY_LIMIT = int(os.getenv("CHAT_HISTORY_LIMIT", "20"))

# 기본 PK
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# ──────────────────────────────────────────────────────────────────────
# 로깅
#  - DEBUG=True: web.views는 DEBUG, 그 외 INFO
#  - DEBUG=False: 전체적으로 INFO
# ──────────────────────────────────────────────────────────────────────
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {
        "console": {"class": "logging.StreamHandler"},
    },
    "loggers": {
        # web/views.py의 logger가 상세히 찍히도록
        "web.views": {"handlers": ["console"], "level": "DEBUG" if DEBUG else "INFO"},
        # 루트 로거(필요 시 조정)
        "": {"handlers": ["console"], "level": "INFO"},
    },
}
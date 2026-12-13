"""공통 설정. 환경별 설정은 dev.py / prod.py / test.py에서 덮어쓴다."""

import json
import os
from pathlib import Path

import dj_database_url
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env")


def env_list(name: str, default: str = "") -> list[str]:
    return [v.strip() for v in os.getenv(name, default).split(",") if v.strip()]


# ── 보안 기본값 (환경별 파일에서 덮어씀) ─────────────────────────────
SECRET_KEY = os.getenv("SECRET_KEY", "")
DEBUG = False
ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "127.0.0.1,localhost")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS")

# ── 앱 ───────────────────────────────────────────────────────────────
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "whitenoise.runserver_nostatic",
    "django.contrib.staticfiles",
    "axes",
    # 소셜 로그인·비밀번호 재설정·이메일 인증 (platform.md 3장). 로그인·가입 화면은 우리 뷰(web/views.py)를 쓴다
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    "allauth.socialaccount.providers.kakao",
    "core",
    "web",
    "consult",
    "rag",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    # 로그인 실패 제한. 반드시 마지막에 둔다.
    "axes.middleware.AxesMiddleware",
]

AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    # 아이디 또는 이메일로 로그인 (ACCOUNT_LOGIN_METHODS). 소셜 로그인도 이 백엔드로 들어온다
    "allauth.account.auth_backends.AuthenticationBackend",
]

ROOT_URLCONF = "paljapick.urls"
ASGI_APPLICATION = "paljapick.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "web" / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.trial",
            ],
        },
    },
]

# ── DB ───────────────────────────────────────────────────────────────
# DATABASE_URL이 있으면 그것을 쓴다 (PostgreSQL). 없거나 비어 있으면 로컬 SQLite.
# (.env.example을 복사하면 `DATABASE_URL=`처럼 빈 값이 들어오므로 빈 문자열도 "없음"으로 본다)
DATABASES = {
    "default": dj_database_url.parse(
        os.getenv("DATABASE_URL") or f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=60,
        conn_health_checks=True,
    )
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ── 인증 ─────────────────────────────────────────────────────────────
LOGIN_URL = "/login"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# ── django-allauth (platform.md 3장) ────────────────────────────────
# 로그인·가입은 우리 화면(/login, /signup)을 쓰고, allauth에서는 소셜 로그인·비밀번호 재설정·이메일 인증만 쓴다.
ACCOUNT_ADAPTER = "core.accounts.AccountAdapter"
SOCIALACCOUNT_ADAPTER = "core.accounts.SocialAccountAdapter"
ACCOUNT_LOGIN_METHODS = {"username", "email"}
ACCOUNT_SIGNUP_FIELDS = ["username*", "email", "password1*", "password2*"]  # 이메일은 선택
ACCOUNT_UNIQUE_EMAIL = True
ACCOUNT_CHANGE_EMAIL = True  # 계정마다 이메일 하나. 새 주소는 확인한 뒤에 바뀐다
# 이메일 인증은 선택: 인증하지 않아도 로그인·상담은 된다. 상담 요약 메일은 인증된 이메일로만 보낸다
ACCOUNT_EMAIL_VERIFICATION = "optional"
ACCOUNT_EMAIL_CONFIRMATION_EXPIRE_DAYS = 3
ACCOUNT_EMAIL_SUBJECT_PREFIX = "[팔자픽] "
ACCOUNT_PREVENT_ENUMERATION = True  # 비밀번호 재설정에서 가입 여부를 드러내지 않는다
ACCOUNT_DEFAULT_HTTP_PROTOCOL = os.getenv("ACCOUNT_DEFAULT_HTTP_PROTOCOL", "http")
SOCIALACCOUNT_AUTO_SIGNUP = True
SOCIALACCOUNT_EMAIL_REQUIRED = False  # 카카오는 비즈 앱이 아니면 이메일을 못 받는다 (platform.md 3장)
# 이메일이 같다고 기존 계정에 자동으로 붙이지 않는다 (공급자의 이메일 인증을 믿을 수 없는 경우가 있다)
SOCIALACCOUNT_EMAIL_AUTHENTICATION = False
SOCIALACCOUNT_STORE_TOKENS = False  # 로그인 뒤에 공급자 API를 부르지 않으므로 토큰을 저장하지 않는다
SOCIALACCOUNT_LOGIN_ON_GET = False  # 소셜 로그인 버튼은 POST 폼이다 (CSRF)


def _social_providers() -> dict:
    """키가 있는 공급자만 켠다. 이름·사진은 받지 않는다 (실명을 받지 않음, platform.md 4장)."""
    providers = {}
    if os.getenv("GOOGLE_CLIENT_ID"):
        providers["google"] = {
            "APPS": [
                {"client_id": os.getenv("GOOGLE_CLIENT_ID"), "secret": os.getenv("GOOGLE_CLIENT_SECRET", "")}
            ],
            "SCOPE": ["email"],
            "AUTH_PARAMS": {"prompt": "select_account"},
        }
    if os.getenv("KAKAO_CLIENT_ID"):
        # 카카오 동의 항목: 비즈 앱이 아니면 이메일(account_email)을 요청할 수 없다. 받을 수 있으면 KAKAO_SCOPE=account_email
        providers["kakao"] = {
            "APPS": [
                {"client_id": os.getenv("KAKAO_CLIENT_ID"), "secret": os.getenv("KAKAO_CLIENT_SECRET", "")}
            ],
            "SCOPE": env_list("KAKAO_SCOPE"),
        }
    return providers


SOCIALACCOUNT_PROVIDERS = _social_providers()

# 로그인 실패 제한 (django-axes): 아이디 + IP 조합으로 5회 실패 시 30분 잠금
AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = 0.5  # 시간 단위
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]
AXES_RESET_ON_SUCCESS = True
AXES_LOCKOUT_TEMPLATE = "accounts/locked.html"
# 개인정보처리방침: 성공한 로그인은 기록하지 않고, 실패 기록은 하루 뒤 지운다 (core/privacy.py, purge_trials cron)
AXES_DISABLE_ACCESS_LOG = True
LOGIN_FAILURE_RETENTION_HOURS = 24
# 개인정보 보호 문의처. 비우면 /privacy에 프로젝트 저장소의 이슈 주소를 보여 준다
PRIVACY_CONTACT_EMAIL = os.getenv("PRIVACY_CONTACT_EMAIL", "")
PRIVACY_CONTACT_URL = os.getenv("PRIVACY_CONTACT_URL", "https://github.com/champ-py-bigdata/paljapick/issues")
# 처리방침의 위탁처. 서버·DB를 두는 곳(나라 포함)과 메일 발송 서비스. 메일 발송을 켜면 반드시 채운다
PRIVACY_HOSTING = os.getenv("PRIVACY_HOSTING", "Railway (미국)")
PRIVACY_EMAIL_SERVICE = os.getenv("PRIVACY_EMAIL_SERVICE", "")
# Railway 등 프록시 뒤에서 실제 클라이언트 IP를 쓰기 위한 설정
AXES_IPWARE_PROXY_COUNT = int(os.getenv("AXES_PROXY_COUNT", "0"))
AXES_IPWARE_META_PRECEDENCE_ORDER = ["HTTP_X_FORWARDED_FOR", "REMOTE_ADDR"]

# ── 국제화 ───────────────────────────────────────────────────────────
LANGUAGE_CODE = "ko-kr"
TIME_ZONE = "Asia/Seoul"
USE_I18N = True
USE_TZ = True

# ── 정적 파일 ────────────────────────────────────────────────────────
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

# ── 이메일 ───────────────────────────────────────────────────────────
EMAIL_BACKEND = os.getenv("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = os.getenv("EMAIL_HOST", "")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.getenv("EMAIL_USE_TLS", "True") == "True"
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", EMAIL_HOST_USER or "noreply@localhost")

# ── LLM (llm/gateway.py, agents.md 7장) ─────────────────────────────
# 모델은 "공급자:모델" 문자열 (LangChain init_chat_model). 공급자를 바꾸려면 이 값과 해당 langchain-* 패키지만 바꾼다.
# 예전 변수 OPENAI_MODEL·OPENAI_SMALL_MODEL도 계속 읽는다 (공급자 openai로 본다).
LLM_MAIN_MODEL = (
    os.getenv("LLM_MAIN_MODEL") or f"openai:{os.getenv('OPENAI_MODEL') or 'gpt-4o-mini'}"
)  # Counselor
LLM_SMALL_MODEL = (
    os.getenv("LLM_SMALL_MODEL") or f"openai:{os.getenv('OPENAI_SMALL_MODEL') or 'gpt-4o-mini'}"
)  # Router·Smalltalk
# 주·소형 모델이 일시 오류로 계속 실패할 때 한 번 넘겨 보는 모델. 비우면 대체 모델 없음.
LLM_FALLBACK_MODEL = os.getenv("LLM_FALLBACK_MODEL", "openai:gpt-4.1-mini")
LLM_RETRIES = int(os.getenv("LLM_RETRIES", "2"))  # 일시 오류(429·5xx·연결) 재시도 횟수
LLM_RETRY_WAIT = float(os.getenv("LLM_RETRY_WAIT", "0.5"))  # 첫 재시도 대기(초), 이후 지수 증가 (최대 4초)
LLM_TIMEOUT_MAIN = float(os.getenv("LLM_TIMEOUT_MAIN", "20"))
LLM_TIMEOUT_SMALL = float(os.getenv("LLM_TIMEOUT_SMALL", "10"))
LLM_MAX_CALLS_PER_MESSAGE = int(os.getenv("LLM_MAX_CALLS_PER_MESSAGE", "4"))  # 재작성 포함
LLM_DEADLINE_SECONDS = float(os.getenv("LLM_DEADLINE_SECONDS", "20"))  # 메시지 하나의 하드 상한
CHAT_HISTORY_LIMIT = int(os.getenv("CHAT_HISTORY_LIMIT", "20"))
# 스트리밍 상담(SSE)의 그래프를 돌리는 작업 스레드 수. 넘치는 요청은 차례를 기다린다 (core/views_stream.py)
CHAT_STREAM_WORKERS = int(os.getenv("CHAT_STREAM_WORKERS", "8"))
# F5 상담 메모리 (core/memory.py, agents/memory_writer.py)
MEMORY_RETENTION_DAYS = int(os.getenv("MEMORY_RETENTION_DAYS", "365"))  # 마지막 상담 후 보관 일수
MEMORY_MAX_PER_USER = int(os.getenv("MEMORY_MAX_PER_USER", "100"))  # 넘으면 오래된 것부터 지운다
MEMORY_TOP_K = int(os.getenv("MEMORY_TOP_K", "3"))  # 상담 한 번에 쓰는 기억 수
MEMORY_IDLE_HOURS = int(
    os.getenv("MEMORY_IDLE_HOURS", "6")
)  # 이만큼 멈춘 열린 세션은 끝난 것으로 보고 기억한다
# 세션 종료 후 백그라운드 MemoryWriter. 끄면 process_ended_sessions(cron)만 처리한다
MEMORY_WRITE_ON_END = os.getenv("MEMORY_WRITE_ON_END", "1") == "1"
# ⑤ 사후 LLM 판정 (안전 + 톤·길이, agents/judge.py). 끄면 규칙 검사만 한다
VERIFIER_JUDGE = os.getenv("VERIFIER_JUDGE", "1") == "1"
# 사용자별 하루 메시지 상한 (platform.md 4장)
DAILY_MESSAGE_LIMIT = int(os.getenv("DAILY_MESSAGE_LIMIT", "50"))
# 체험 계정 (core/trial.py, platform.md 3·4장)
TRIAL_DAYS = int(os.getenv("TRIAL_DAYS", "7"))  # 이 기간이 지나면 계정·기록 삭제
TRIAL_DAILY_MESSAGE_LIMIT = int(os.getenv("TRIAL_DAILY_MESSAGE_LIMIT", "20"))
TRIAL_PER_IP_PER_DAY = int(os.getenv("TRIAL_PER_IP_PER_DAY", "5"))  # 같은 IP에서 하루 만들 수 있는 체험 계정
TRIAL_CREATE_PER_DAY = int(os.getenv("TRIAL_CREATE_PER_DAY", "200"))  # 서비스 전체 하루 체험 계정
# 서비스 전체 하루 LLM 요청 상한 (재시도 포함, platform.md 4장). 예산을 정하기 전까지의 안전장치. 0이면 끈다.
# 기본 1500 ≈ 메시지 500건(평균 3회). gpt-4o-mini 기준 하루 1달러 안팎 (core/usage.py, `manage.py llm_usage`로 실측)
SERVICE_DAILY_LLM_CALLS = int(os.getenv("SERVICE_DAILY_LLM_CALLS", "1500"))
# 추정 비용 계산용 단가: 모델 이름 접두어 → [입력, 출력] 100만 토큰당 USD. 공급자 가격표를 보고 고친다.
# 환경 변수 LLM_PRICES_JSON(같은 모양의 JSON)으로 덮어쓸 수 있다. (2026-12 기준 OpenAI 공개 단가)
LLM_PRICES = {
    "gpt-4o-mini": [0.15, 0.60],
    "gpt-4o": [2.50, 10.00],
    "gpt-4.1-nano": [0.10, 0.40],
    "gpt-4.1-mini": [0.40, 1.60],
    "gpt-4.1": [2.00, 8.00],
    **json.loads(os.getenv("LLM_PRICES_JSON") or "{}"),
}

# ── 로깅 ─────────────────────────────────────────────────────────────
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}

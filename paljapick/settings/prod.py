"""운영(Railway · Render) 설정. 필수 환경 변수가 없으면 시작하지 않는다."""

import os

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403
from .base import SECRET_KEY, env_list

DEBUG = False

if not SECRET_KEY or SECRET_KEY.startswith(("dev-", "change-me")):
    raise ImproperlyConfigured("운영 환경에는 SECRET_KEY 환경 변수가 필요합니다.")
if not os.getenv("DATABASE_URL"):
    raise ImproperlyConfigured("운영 환경에는 DATABASE_URL 환경 변수가 필요합니다.")

# 플랫폼이 넣어 주는 공개 도메인을 자동으로 허용
_railway_domain = os.getenv("RAILWAY_PUBLIC_DOMAIN", "")
_render_domain = os.getenv("RENDER_EXTERNAL_HOSTNAME", "")
_public_domains = [d for d in (_railway_domain, _render_domain) if d]
# healthcheck.railway.app: Railway 배포 헬스체크가 보내는 Host
# localhost: Render 헬스체크는 컨테이너 안에서 Host: localhost:<PORT>로 보낸다 (RENDER=true일 때만)
_platform_hosts = ["healthcheck.railway.app"] + (["localhost"] if os.getenv("RENDER") else [])
ALLOWED_HOSTS = env_list("ALLOWED_HOSTS") + _platform_hosts + _public_domains
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS") + [f"https://{d}" for d in _public_domains]

# ── HTTPS·쿠키·보안 헤더 (platform.md 2장 S6) ───────────────────────
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SECURE_REDIRECT_EXEMPT = [r"^healthz$"]
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
SECURE_HSTS_SECONDS = int(os.getenv("SECURE_HSTS_SECONDS", "3600"))  # 안정화 후 늘린다
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
# *.up.railway.app · *.onrender.com의 하위 도메인은 우리가 관리하지 않으므로 includeSubDomains·preload를 켜지 않는다.
SILENCED_SYSTEM_CHECKS = ["security.W005", "security.W021"]

AXES_IPWARE_PROXY_COUNT = int(os.getenv("AXES_PROXY_COUNT", "1"))
# 인증·비밀번호 재설정 메일 속 링크와 소셜 로그인 리디렉트 주소를 https로 만든다
ACCOUNT_DEFAULT_HTTP_PROTOCOL = "https"

# ── 오류 추적 (Sentry). 개인정보는 보내지 않는다 ────────────────────
_sentry_dsn = os.getenv("SENTRY_DSN")
SENTRY_ENABLED = bool(_sentry_dsn)  # 개인정보처리방침에 위탁처로 보여 줄지
if _sentry_dsn:
    import sentry_sdk

    def _scrub(event, hint):
        request = event.get("request") or {}
        for key in ("data", "cookies", "query_string"):
            request.pop(key, None)
        if "headers" in request:
            request["headers"] = {
                k: v for k, v in request["headers"].items() if k.lower() not in {"cookie", "authorization"}
            }
        event.pop("user", None)
        return event

    sentry_sdk.init(
        dsn=_sentry_dsn,
        send_default_pii=False,
        traces_sample_rate=0.0,
        environment=os.getenv("SENTRY_ENVIRONMENT", "production"),
        before_send=_scrub,
    )

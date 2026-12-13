"""개인정보처리방침(`/privacy`)에 적은 대로 남기고 지우는 것 (platform.md 4장).

- 로그인 실패 기록(django-axes: 아이디·IP·브라우저 정보)은 잠금 판단에만 쓰고 하루 뒤 지운다.
  성공한 로그인은 기록하지 않는다 (`AXES_DISABLE_ACCESS_LOG`). 이전에 쌓인 성공 기록도 지운다.
- 소셜 계정에는 공급자의 사용자 번호만 남긴다. allauth는 공급자 응답 전체(카카오 닉네임·프로필 사진 등)를
  `SocialAccount.extra_data`에 저장하는데, 저장 직전에 번호만 남기고 버린다 (`core.accounts`).
"""

from __future__ import annotations

import logging
from datetime import timedelta

from axes.models import AccessAttempt, AccessFailureLog, AccessLog
from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)


def purge_login_records(now=None) -> int:
    """보관 기간이 지난 로그인 실패 기록과 남아 있는 로그인 기록을 지운다. 지운 행 수."""
    now = now or timezone.now()
    cutoff = now - timedelta(hours=settings.LOGIN_FAILURE_RETENTION_HOURS)
    deleted = AccessAttempt.objects.filter(attempt_time__lt=cutoff).delete()[0]
    deleted += AccessFailureLog.objects.filter(attempt_time__lt=cutoff).delete()[0]
    deleted += AccessLog.objects.all().delete()[0]
    if deleted:
        logger.info("privacy: 로그인 기록 %d개 삭제", deleted)
    return deleted


def forget_login_records(username: str) -> None:
    """탈퇴할 때 그 아이디의 로그인 기록도 지운다 (axes 기록은 사용자와 FK로 이어져 있지 않다)."""
    AccessAttempt.objects.filter(username=username).delete()
    AccessFailureLog.objects.filter(username=username).delete()
    AccessLog.objects.filter(username=username).delete()


# ── 개인정보처리방침 화면에 쓰는 값 ─────────────────────────────────────
# 설정의 모델 문자열("공급자:모델")에서 공급자를 읽어 처리방침의 "AI 답변 생성" 위탁처로 보여 준다.
# 공급자를 바꾸면 처리방침도 같이 바뀐다. 모르는 공급자는 이름만 보여 준다 (그때 여기에 추가할 것).
AI_PROVIDERS = {
    "openai": ("OpenAI", "미국", "https://openai.com/policies/privacy-policy/"),
    "anthropic": ("Anthropic", "미국", "https://www.anthropic.com/legal/privacy"),
    "google_genai": ("Google (Gemini API)", "미국", "https://policies.google.com/privacy"),
}
SOCIAL_NAMES = {"kakao": "카카오", "google": "구글"}
EFFECTIVE_DATE = "2026년 12월 14일"


def ai_providers() -> list[dict]:
    names = []
    for model in (settings.LLM_MAIN_MODEL, settings.LLM_SMALL_MODEL, settings.LLM_FALLBACK_MODEL):
        provider = model.partition(":")[0] if ":" in model else "openai"
        if provider not in names:
            names.append(provider)
    out = []
    for p in names:
        name, country, url = AI_PROVIDERS.get(p, (p, "", ""))
        out.append({"name": name, "country": country, "url": url})
    return out


def policy_context() -> dict:
    return {
        "ai_providers": ai_providers(),
        "social": [
            SOCIAL_NAMES.get(k, k) for k in ("kakao", "google") if k in settings.SOCIALACCOUNT_PROVIDERS
        ],
        "hosting": settings.PRIVACY_HOSTING,
        "email_service": settings.PRIVACY_EMAIL_SERVICE,
        "sentry": bool(getattr(settings, "SENTRY_ENABLED", False)),
        "memory_days": settings.MEMORY_RETENTION_DAYS,
        "trial_days": settings.TRIAL_DAYS,
        "login_failure_hours": settings.LOGIN_FAILURE_RETENTION_HOURS,
        "contact_email": settings.PRIVACY_CONTACT_EMAIL,
        "contact_url": settings.PRIVACY_CONTACT_URL,
        "effective_date": EFFECTIVE_DATE,
    }

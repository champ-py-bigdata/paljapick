"""django-allauth 연결 (platform.md 3장).

- 로그인·가입 화면은 우리 뷰(`web/views.py`)를 쓰고, allauth에서는 소셜 로그인(구글·카카오), 비밀번호 재설정,
  이메일 인증만 쓴다. allauth의 /accounts/login·signup 주소는 우리 화면으로 돌린다 (`web/urls.py`).
- 소셜 로그인 직후 내 사주가 없으면 출생 정보 입력(F1)으로 보낸다.
- 실명을 받지 않는다: 공급자가 이름을 줘도 저장하지 않고, 아이디는 이메일 앞부분이나 임의 값으로 만든다.
- 상담 요약 메일은 **인증된 이메일**로만 보낸다 (`verified_email`).
- 소셜 계정에는 공급자의 사용자 번호만 남긴다 (`keep_only_provider_id`).
"""

from __future__ import annotations

import secrets

from allauth.account.adapter import DefaultAccountAdapter
from allauth.account.models import EmailAddress
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from allauth.socialaccount.models import SocialAccount
from django.contrib import messages
from django.db.models.signals import pre_save
from django.dispatch import receiver
from django.urls import reverse

from .saju import self_reading
from .trial import is_trial

# 우리 뷰(로그인·가입·체험)가 login()에 넘기는 백엔드. AUTHENTICATION_BACKENDS에 있는 것이어야 세션이 유지된다
LOGIN_BACKEND = "allauth.account.auth_backends.AuthenticationBackend"


def needs_reading(user) -> bool:
    return user.is_authenticated and not is_trial(user) and self_reading(user) is None


def verified_email(user) -> str | None:
    """상담 요약 메일을 보낼 수 있는 주소: 인증된 이메일(대표 주소 먼저). 없으면 None."""
    row = (
        EmailAddress.objects.filter(user=user, verified=True)
        .order_by("-primary", "id")
        .values_list("email", flat=True)
    ).first()
    return row


def email_in_use(email: str) -> bool:
    """가입에 쓰인 이메일인가 (allauth 이메일 목록 + allauth 도입 전 계정의 User.email). 대소문자 무시."""
    from django.contrib.auth import get_user_model

    return (
        EmailAddress.objects.filter(email__iexact=email).exists()
        or get_user_model().objects.filter(email__iexact=email).exists()
    )


def email_status(user) -> dict:
    """내 정보 화면: 이메일과 인증 여부. allauth 도입 전에 가입한 사람은 EmailAddress 행이 없을 수 있다."""
    if not user.email:
        return {"email": "", "verified": False}
    verified = EmailAddress.objects.filter(user=user, email__iexact=user.email, verified=True).exists()
    return {"email": user.email, "verified": verified}


class AccountAdapter(DefaultAccountAdapter):
    def get_login_redirect_url(self, request):
        if needs_reading(request.user):
            return reverse("web:reading_new")
        return super().get_login_redirect_url(request)

    def get_signup_redirect_url(self, request):
        """소셜 로그인으로 처음 가입한 직후 (우리 가입 화면은 자기 뷰에서 보낸다)."""
        messages.success(request, "가입했어요. 이제 내 사주를 등록해 주세요.")
        return reverse("web:reading_new")

    def get_email_verification_redirect_url(self, email_address):
        return reverse("web:profile") if self.request.user.is_authenticated else reverse("web:login")

    def get_password_change_redirect_url(self, request):
        return reverse("web:profile")


class SocialAccountAdapter(DefaultSocialAccountAdapter):
    def populate_user(self, request, sociallogin, data):
        """이름·닉네임은 저장하지 않는다. 아이디는 allauth가 이메일 앞부분으로 만들고, 이메일이 없으면 임의 값."""
        clean = {"email": data.get("email")}
        user = super().populate_user(request, sociallogin, clean)
        if not clean["email"]:
            user.username = f"{sociallogin.account.provider}_{secrets.token_hex(4)}"
        return user


# 공급자 응답에서 남길 키. 구글은 "id"(옛 방식)나 "sub"(OpenID), 카카오는 "id"
PROVIDER_ID_KEYS = ("id", "sub")


@receiver(pre_save, sender=SocialAccount)
def keep_only_provider_id(sender, instance, **kwargs):
    """allauth가 공급자 응답 전체(닉네임·프로필 사진·이름 등)를 extra_data에 저장하기 직전에 사용자 번호만 남긴다.

    처음 가입할 때와 다시 로그인할 때(allauth가 extra_data를 새 응답으로 덮어써 저장) 모두 여기를 지난다.
    """
    data = instance.extra_data or {}
    instance.extra_data = {k: data[k] for k in PROVIDER_ID_KEYS if k in data}

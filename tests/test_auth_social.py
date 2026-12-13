"""M4 회원 기능 (platform.md 3장): 이메일 로그인, 비밀번호 재설정, 이메일 인증, 소셜 로그인(구글·카카오), 탈퇴."""

import json
import re
from urllib.parse import parse_qs, urlparse

import pytest
from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount
from django.contrib.auth import get_user_model
from django.core import mail

from core.accounts import verified_email

pytestmark = pytest.mark.django_db
User = get_user_model()

PROVIDERS = {
    "google": {"APPS": [{"client_id": "g-id", "secret": "g-secret"}], "SCOPE": ["email"]},
    "kakao": {"APPS": [{"client_id": "k-id", "secret": ""}], "SCOPE": []},
}


@pytest.fixture
def social(settings):
    settings.SOCIALACCOUNT_PROVIDERS = PROVIDERS


# ── 로그인 ──────────────────────────────────────────────────────────────
def test_login_with_email(client, user):
    resp = client.post("/login", {"username": "ALICE@example.com", "password": "S3cure-pass!"})
    assert resp.status_code == 302
    assert client.get("/profile").status_code == 200  # 세션이 다음 요청에도 남는다


def test_login_page_without_social_keys_has_no_buttons(client):
    html = client.get("/login").content.decode()
    assert "계속하기" not in html
    assert 'href="/accounts/password/reset/"' in html


def test_social_buttons_are_post_forms(client, social):
    html = client.get("/login?next=/memory").content.decode()
    assert "카카오로 계속하기" in html and "구글로 계속하기" in html
    assert re.search(
        r'<form method="post" action="/accounts/kakao/login/\?process=login&amp;next=%2Fmemory">', html
    )
    assert "이름·프로필 사진은 받지 않아요" in html


def test_allauth_login_and_signup_pages_redirect_to_ours(client):
    assert client.get("/accounts/login/?next=/memory")["Location"] == "/login?next=/memory"
    assert client.get("/accounts/signup/")["Location"] == "/signup"


def test_google_asks_for_email_scope_only(client, social):
    resp = client.post("/accounts/google/login/?process=login")
    assert resp.status_code == 302
    query = parse_qs(urlparse(resp["Location"]).query)
    assert resp["Location"].startswith("https://accounts.google.com/")
    assert query["scope"] == ["email"] and query["client_id"] == ["g-id"]


# ── 카카오 로그인 전체 흐름 (공급자 HTTP는 가짜) ─────────────────────────
class _Resp:
    def __init__(self, data):
        self.status_code = 200
        self.headers = {"content-type": "application/json"}
        self._data = data
        self.text = json.dumps(data)
        self.content = self.text.encode()

    def json(self):
        return self._data

    def raise_for_status(self):
        pass


class _Session:
    def __init__(self, profile):
        self.profile = profile

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def request(self, method, url, **kw):
        assert url == "https://kauth.kakao.com/oauth/token"
        return _Resp({"access_token": "tok", "token_type": "bearer", "expires_in": 3600})

    def get(self, url, **kw):
        assert url == "https://kapi.kakao.com/v2/user/me"
        return _Resp(self.profile)


def _kakao_login(client, monkeypatch, profile):
    from allauth.socialaccount.adapter import DefaultSocialAccountAdapter

    monkeypatch.setattr(DefaultSocialAccountAdapter, "get_requests_session", lambda self: _Session(profile))
    start = client.post("/accounts/kakao/login/?process=login")
    state = parse_qs(urlparse(start["Location"]).query)["state"][0]
    return client.get(f"/accounts/kakao/login/callback/?code=abc&state={state}")


def test_kakao_first_login_creates_account_without_names(client, social, monkeypatch):
    profile = {
        "id": 4242,
        "kakao_account": {"profile": {"nickname": "홍길동"}},
    }  # 비즈 앱이 아니면 이메일 없음
    resp = _kakao_login(client, monkeypatch, profile)
    assert resp.status_code == 302 and resp["Location"] == "/reading/new"  # 첫 로그인 → 출생 정보 입력

    account = SocialAccount.objects.get(provider="kakao", uid="4242")
    user = account.user
    assert user.username.startswith("kakao_") and "홍길동" not in user.username
    assert (user.first_name, user.last_name, user.email) == ("", "", "")
    assert not user.has_usable_password()
    assert account.extra_data == {"id": 4242}  # 공급자 응답에서 사용자 번호만 남긴다 (닉네임 버림)
    assert client.get("/reading/new").status_code == 200

    # 두 번째 로그인: 같은 계정, 사주가 없으면 계속 등록 화면으로
    client.logout()
    resp = _kakao_login(client, monkeypatch, profile)
    assert resp["Location"] == "/reading/new"
    assert SocialAccount.objects.filter(provider="kakao").count() == 1
    account.refresh_from_db()
    assert account.extra_data == {"id": 4242}  # 다시 로그인해 allauth가 응답으로 덮어써도 번호만


def test_kakao_login_with_reading_goes_home(client, social, monkeypatch, make_user):
    from datetime import date

    from core.models import SajuReading

    profile = {
        "id": 7,
        "kakao_account": {"email": "k@example.com", "is_email_verified": True, "is_email_valid": True},
    }
    _kakao_login(client, monkeypatch, profile)
    user = SocialAccount.objects.get(uid="7").user
    assert user.email == "k@example.com" and verified_email(user) == "k@example.com"
    SajuReading.objects.create(user=user, calendar_type="SOLAR", birth_date_input=date(1990, 1, 1))
    client.logout()
    assert _kakao_login(client, monkeypatch, profile)["Location"] == "/"


def test_social_email_does_not_take_over_existing_account(client, social, monkeypatch, user):
    """같은 이메일의 아이디 계정이 있어도 소셜 로그인이 그 계정으로 들어가지 않는다."""
    profile = {
        "id": 9,
        "kakao_account": {"email": user.email, "is_email_verified": True, "is_email_valid": True},
    }
    resp = _kakao_login(client, monkeypatch, profile)
    assert not SocialAccount.objects.filter(user=user).exists()
    assert resp.status_code == 302 and resp["Location"].startswith("/accounts/3rdparty/signup/")
    page = client.get(resp["Location"]).content.decode()
    assert "팔자픽" in page  # 우리 레이아웃으로 그려진다


# ── 가입·이메일 인증 ────────────────────────────────────────────────────
def _signup(client, **extra):
    pw = "Tiger-river-42"
    return client.post("/signup", {"username": "newbie", "password": pw, "password2": pw, **extra})


def test_signup_with_email_sends_korean_confirmation(client):
    resp = _signup(client, email="new@example.com")
    assert resp.status_code == 302
    user = User.objects.get(username="newbie")
    address = EmailAddress.objects.get(user=user)
    assert address.primary and not address.verified
    assert len(mail.outbox) == 1
    msg = mail.outbox[0]
    assert msg.subject == "[팔자픽] 이메일 주소를 확인해 주세요" and msg.to == ["new@example.com"]
    link = re.search(r"http://testserver(/accounts/confirm-email/\S+/)", msg.body).group(1)

    page = client.get(link)
    assert "new@example.com" in page.content.decode()
    resp = client.post(link)
    assert resp.status_code == 302 and resp["Location"] == "/profile"
    assert verified_email(user) == "new@example.com"
    assert "확인됨" in client.get("/profile").content.decode()


def test_signup_rejects_duplicate_or_bad_email(client, user):
    resp = _signup(client, email="Alice@Example.com")
    assert resp.status_code == 400 and "이미 가입에 쓰인 이메일" in resp.content.decode()
    resp = _signup(client, email="not-an-email")
    assert resp.status_code == 400 and "형식이 올바르지" in resp.content.decode()
    assert not User.objects.filter(username="newbie").exists()


def test_resend_verification_for_pre_allauth_user(auth_client, user):
    assert not EmailAddress.objects.filter(user=user).exists()  # allauth 도입 전 가입자
    html = auth_client.get("/profile").content.decode()
    assert "확인 전" in html and "확인 메일 보내기" in html
    resp = auth_client.post("/profile/verify-email", follow=True)
    assert "확인 메일을 보냈어요" in resp.content.decode()
    assert EmailAddress.objects.get(user=user).email == user.email
    assert len(mail.outbox) == 1


def test_existing_emails_migrated():
    """0010 마이그레이션: 기존 사용자의 이메일을 allauth 목록에 (먼저 가입한 계정에만) 올린다."""
    from importlib import import_module

    from django.apps import apps as global_apps

    first = User.objects.create_user("first", email="same@example.com", password="x-Pass-1234")
    User.objects.create_user("second", email="SAME@example.com", password="x-Pass-1234")
    User.objects.create_user("noemail", password="x-Pass-1234")
    import_module("core.migrations.0010_existing_user_emails").forwards(global_apps, None)
    rows = list(EmailAddress.objects.values_list("user__username", "email", "verified"))
    assert rows == [(first.username, "same@example.com", False)]


# ── 비밀번호 재설정 ─────────────────────────────────────────────────────
def test_password_reset_by_email_link(client, user):
    EmailAddress.objects.create(user=user, email=user.email, primary=True, verified=True)
    page = client.get("/accounts/password/reset/").content.decode()
    assert 'class="input"' in page and "팔자픽" in page  # 우리 입력 스타일·레이아웃
    resp = client.post("/accounts/password/reset/", {"email": user.email})
    assert resp.status_code == 302
    msg = mail.outbox[0]
    assert msg.subject == "[팔자픽] 비밀번호 재설정 링크" and "아이디: alice" in msg.body
    link = re.search(r"http://testserver(/accounts/password/reset/key/\S+/)", msg.body).group(1)

    form_url = client.get(link)["Location"]  # allauth는 키를 세션에 옮기고 같은 화면의 다른 주소로 보낸다
    resp = client.post(form_url, {"password1": "New-river-77", "password2": "New-river-77"})
    assert resp.status_code == 302
    user.refresh_from_db()
    assert user.check_password("New-river-77")


def test_password_reset_does_not_reveal_unknown_email(client):
    resp = client.post("/accounts/password/reset/", {"email": "nobody@example.com"})
    assert resp.status_code == 302 and resp["Location"] == "/accounts/password/reset/done/"
    assert "가입한 계정이 없어요" in mail.outbox[0].body  # 메일함 주인에게만 알린다


# ── 탈퇴: 비밀번호 없는 소셜 계정 ───────────────────────────────────────
def test_social_only_user_can_delete_account_with_confirmation(client):
    user = User.objects.create_user("kakao_abc")
    user.set_unusable_password()
    user.save()
    client.force_login(user)
    html = client.get("/account/delete").content.decode()
    assert 'name="confirm"' in html and 'name="password"' not in html
    client.post("/account/delete", {})
    assert User.objects.filter(id=user.id).exists()  # 확인 체크 없이는 지우지 않는다
    client.post("/account/delete", {"confirm": "1"})
    assert not User.objects.filter(id=user.id).exists()


def test_change_email_waits_for_verification(auth_client, user):
    EmailAddress.objects.create(user=user, email=user.email, primary=True, verified=True)
    resp = auth_client.post("/accounts/email/", {"action_add": "", "email": "new@example.com"}, follow=True)
    html = resp.content.decode()
    assert "new@example.com" in html and "바꾸는 중이에요" in html
    user.refresh_from_db()
    assert user.email == "alice@example.com"  # 확인 전에는 바뀌지 않는다
    assert mail.outbox[-1].to == ["new@example.com"]
    assert verified_email(user) == "alice@example.com"

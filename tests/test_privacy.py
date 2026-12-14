"""개인정보처리방침(/privacy)과, 방침에 적은 대로 남기고 지우는 것 (platform.md 4장)."""

import uuid
from datetime import date, timedelta

import pytest
from axes.models import AccessAttempt, AccessLog
from django.core.management import call_command
from django.utils import timezone

from core.models import Category, ConversationSession, SajuReading
from core.privacy import forget_login_records, purge_login_records

pytestmark = pytest.mark.django_db


def _other(user, name="민지"):
    return SajuReading.objects.create(
        user=user,
        target_type="OTHER",
        name=name,
        relation="FRIEND",
        calendar_type="SOLAR",
        birth_date_input=date(1994, 4, 12),
        consent_at=timezone.now(),
    )


def _session(user, reading):
    return ConversationSession.objects.create(
        id=str(uuid.uuid4()), user=user, category=Category.objects.get(key="LOVE"), reading=reading
    )


# ── 화면 ────────────────────────────────────────────────────────────
def test_privacy_page_is_public_and_matches_settings(client, settings):
    settings.MEMORY_RETENTION_DAYS = 365
    settings.TRIAL_DAYS = 7
    settings.LLM_MAIN_MODEL = "openai:gpt-4o-mini"
    settings.LLM_SMALL_MODEL = "openai:gpt-4o-mini"
    settings.LLM_FALLBACK_MODEL = "anthropic:claude-haiku"
    html = client.get("/privacy").content.decode()
    assert "개인정보처리방침" in html
    assert "OpenAI" in html and "Anthropic" in html  # 설정의 모델 공급자가 위탁처로
    assert "365일" in html and "7일" in html and "24시간" in html
    assert "Sentry" not in html  # 켜지 않았으면 위탁처에 없다
    assert "이름·생년월일·성별·아이디·이메일은 보내지 않아요" in html


def test_privacy_page_optional_processors(client, settings):
    settings.PRIVACY_EMAIL_SERVICE = "메일서비스 (미국)"
    settings.SENTRY_ENABLED = True
    settings.PRIVACY_CONTACT_EMAIL = "privacy@example.com"
    settings.SOCIALACCOUNT_PROVIDERS = {"kakao": {"APPS": [{"client_id": "k"}]}}
    html = client.get("/privacy").content.decode()
    assert "메일서비스 (미국)" in html and "Sentry" in html
    assert "mailto:privacy@example.com" in html
    assert "카카오 로그인" in html and "구글 로그인" not in html


@pytest.mark.parametrize("path", ["/", "/signup", "/login", "/trial"])
def test_privacy_linked(client, path):
    assert 'href="/privacy"' in client.get(path).content.decode()


def test_signup_mentions_age_and_policy(client):
    html = client.get("/signup").content.decode()
    assert "만 14세 이상" in html


# ── 함께 볼 사람 지우기 ────────────────────────────────────────────────
def test_delete_other_reading_with_its_sessions(auth_client, user):
    other = _other(user)
    _session(user, other)
    detail = auth_client.get(f"/reading/{other.id}").content.decode()
    assert "이 사람의 정보 지우기" in detail and "함께 본 상담 1개와 그 상담에서 만든 기억도" in detail

    resp = auth_client.post(f"/reading/{other.id}/delete", {"confirm": "1"})
    assert resp.status_code == 302 and resp["Location"] == "/reading/mine"
    assert not SajuReading.objects.filter(id=other.id).exists()
    assert not ConversationSession.objects.filter(reading_id=other.id).exists()


def test_delete_reading_needs_confirm(auth_client, user):
    other = _other(user)
    resp = auth_client.post(f"/reading/{other.id}/delete", follow=True)
    assert "확인란에 체크" in resp.content.decode()
    assert SajuReading.objects.filter(id=other.id).exists()


def test_cannot_delete_own_or_others_reading(auth_client, client, user, make_user):
    mine = SajuReading.objects.create(
        user=user, target_type="SELF", calendar_type="SOLAR", birth_date_input=date(1990, 1, 1)
    )
    assert auth_client.post(f"/reading/{mine.id}/delete", {"confirm": "1"}).status_code == 404
    assert "이 사람의 정보 지우기" not in auth_client.get(f"/reading/{mine.id}").content.decode()

    stranger = _other(make_user("mallory"))
    assert auth_client.post(f"/reading/{stranger.id}/delete", {"confirm": "1"}).status_code == 404
    assert SajuReading.objects.filter(id=stranger.id).exists()
    assert client.get(f"/reading/{stranger.id}/delete").status_code in (302, 405)


# ── 로그인 기록 ──────────────────────────────────────────────────────
def _attempt(username, hours_ago):
    a = AccessAttempt.objects.create(
        username=username, ip_address="203.0.113.7", user_agent="ua", failures_since_start=1,
        get_data="", post_data="", http_accept="", path_info="/login",
    )  # fmt: skip
    AccessAttempt.objects.filter(id=a.id).update(attempt_time=timezone.now() - timedelta(hours=hours_ago))


def test_successful_login_is_not_logged(client, user):
    resp = client.post("/login", {"username": "alice", "password": "S3cure-pass!"})
    assert resp.status_code == 302
    assert AccessLog.objects.count() == 0


def test_purge_login_records_keeps_recent_failures(settings):
    settings.LOGIN_FAILURE_RETENTION_HOURS = 24
    _attempt("old", 30)
    _attempt("new", 1)
    AccessLog.objects.create(
        username="x", ip_address="203.0.113.7", user_agent="ua", http_accept="", path_info="/"
    )
    assert purge_login_records() == 2
    assert list(AccessAttempt.objects.values_list("username", flat=True)) == ["new"]
    assert AccessLog.objects.count() == 0


def test_purge_trials_command_also_purges_login_records(capsys):
    _attempt("old", 48)
    call_command("purge_trials")
    assert "로그인 기록 1개" in capsys.readouterr().out
    assert AccessAttempt.objects.count() == 0


def test_account_deletion_forgets_login_failures(auth_client, user):
    _attempt("alice", 0.1)
    _attempt("bob", 0.1)
    auth_client.post("/account/delete", {"password": "S3cure-pass!"})
    assert list(AccessAttempt.objects.values_list("username", flat=True)) == ["bob"]


def test_forget_login_records_only_that_user():
    _attempt("alice", 0.1)
    _attempt("bob", 0.1)
    forget_login_records("alice")
    assert AccessAttempt.objects.filter(username="alice").count() == 0
    assert AccessAttempt.objects.filter(username="bob").count() == 1

"""체험 계정 (core/trial.py, platform.md 3·4장)."""

import json
from datetime import timedelta
from io import StringIO

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.utils import timezone

from core.limits import daily_limit_for, remaining_today
from core.models import Category, ConversationMessage, ConversationSession, SajuReading, TrialAccount
from core.trial import SAMPLES, TrialUnavailable, create_trial, ip_hash, is_trial, purge_expired

pytestmark = pytest.mark.django_db
User = get_user_model()


def test_trial_page_lists_samples(client):
    html = client.get("/trial").content.decode()
    for s in SAMPLES:
        assert s.title in html
    assert "7일 뒤 모두 지워져요" in html


def test_login_and_home_link_to_trial(client):
    assert 'href="/trial"' in client.get("/login").content.decode()
    assert 'href="/trial"' in client.get("/").content.decode()


@pytest.mark.parametrize("sample", [s.key for s in SAMPLES])
def test_every_sample_computes(sample):
    """예시 사주마다 엔진 계산이 되고, 시각을 모르는 예시는 시주 없이 계산된다."""
    user = create_trial(sample, "10.0.0.1")
    reading = SajuReading.objects.get(user=user)
    assert reading.raw_result and reading.raw_result.get("day_master")
    assert not user.has_usable_password()
    assert user.username.startswith("trial-")


def test_post_creates_trial_and_logs_in(client):
    resp = client.post("/trial", {"sample": "spring"})
    assert resp.status_code == 302 and resp.url == "/"
    user = User.objects.get()
    assert is_trial(user)
    trial = user.trial
    assert trial.expires_at - trial.created_at == timedelta(days=7)
    assert trial.ip_hash and trial.ip_hash != "127.0.0.1"  # IP는 그대로 저장하지 않는다
    home = client.get("/").content.decode()
    assert "체험 계정" in home
    assert user.username not in home  # 임시 아이디 대신 "체험 계정"으로 보인다


def test_trial_keeps_pending_question(client):
    """홈에 적어 둔 질문은 체험 계정으로 들어온 뒤에도 남는다."""
    client.post("/consult/start", {"category": "love", "question": "올해 인연이 있을까?"})
    client.post("/trial", {"sample": "summer"})
    assert "올해 인연이 있을까?" in client.get("/").content.decode()


def test_unknown_sample_rejected(client):
    resp = client.post("/trial", {"sample": "nope"})
    assert resp.status_code == 200
    assert not User.objects.exists()


def test_per_ip_and_global_quota(settings):
    settings.TRIAL_PER_IP_PER_DAY = 2
    create_trial("spring", "1.2.3.4")
    create_trial("spring", "1.2.3.4")
    with pytest.raises(TrialUnavailable):
        create_trial("spring", "1.2.3.4")
    create_trial("spring", "5.6.7.8")  # 다른 곳은 된다
    settings.TRIAL_CREATE_PER_DAY = 3
    with pytest.raises(TrialUnavailable):
        create_trial("spring", "9.9.9.9")


def test_ip_hash_is_keyed():
    assert ip_hash("1.2.3.4") == ip_hash("1.2.3.4") != ip_hash("1.2.3.5")
    assert ip_hash(None) == ""


def test_trial_daily_limit_is_20(settings, make_user):
    trial_user = create_trial("autumn", "1.1.1.1")
    assert daily_limit_for(trial_user) == settings.TRIAL_DAILY_MESSAGE_LIMIT == 20
    assert daily_limit_for(make_user()) == settings.DAILY_MESSAGE_LIMIT


def test_trial_message_limit_enforced(client, settings):
    settings.TRIAL_DAILY_MESSAGE_LIMIT = 1
    user = create_trial("winter", "1.1.1.1")
    client.force_login(user)
    sess = ConversationSession.objects.create(
        id="t-1",
        user=user,
        category=Category.objects.get(key="LOVE"),
        reading=SajuReading.objects.get(user=user),
    )
    url = f"/api/session/{sess.id}/messages"
    ok = client.post(url, data=json.dumps({"message": "안녕"}), content_type="application/json")
    assert ok.status_code == 200
    assert ok.json()["remaining_today"] == 0
    resp = client.post(url, data=json.dumps({"message": "또"}), content_type="application/json")
    assert resp.status_code == 429
    assert remaining_today(user) == 0


def test_trial_cannot_register_birth_info(client):
    client.force_login(create_trial("spring", "1.1.1.1"))
    resp = client.post("/reading/new", {"target_type": "OTHER", "birth_date_input": "2000-01-01"})
    assert resp.status_code == 302
    assert SajuReading.objects.count() == 1


def test_trial_can_end_without_password(client):
    user = create_trial("spring", "1.1.1.1")
    client.force_login(user)
    assert "비밀번호 확인" not in client.get("/account/delete").content.decode()
    resp = client.post("/account/delete")
    assert resp.status_code == 302
    assert not User.objects.filter(id=user.id).exists()
    assert not SajuReading.objects.exists()


def test_regular_user_still_needs_password(auth_client, user):
    auth_client.post("/account/delete", {"password": "wrong"})
    assert User.objects.filter(id=user.id).exists()


def test_purge_expired_deletes_everything(make_user):
    old = create_trial("spring", "1.1.1.1")
    fresh = create_trial("summer", "1.1.1.1")
    regular = make_user()
    sess = ConversationSession.objects.create(
        id="t-2",
        user=old,
        category=Category.objects.get(key="LOVE"),
        reading=SajuReading.objects.get(user=old),
    )
    ConversationMessage.objects.create(session=sess, role="user", content="질문")
    TrialAccount.objects.filter(user=old).update(expires_at=timezone.now() - timedelta(minutes=1))

    assert purge_expired() == 1
    assert set(User.objects.values_list("id", flat=True)) == {fresh.id, regular.id}
    assert not ConversationMessage.objects.exists()


def test_purge_command_and_purge_on_create():
    old = create_trial("spring", "1.1.1.1")
    TrialAccount.objects.filter(user=old).update(expires_at=timezone.now() - timedelta(days=1))
    create_trial("summer", "2.2.2.2")  # 새로 만들 때 만료된 것을 먼저 지운다
    assert not User.objects.filter(id=old.id).exists()

    out = StringIO()
    call_command("purge_trials", stdout=out)
    assert "0개" in out.getvalue()


def test_logged_in_user_skips_trial(auth_client):
    resp = auth_client.post("/trial", {"sample": "spring"})
    assert resp.status_code == 302
    assert not TrialAccount.objects.exists()


def test_trial_pages_hide_add_person(client):
    user = create_trial("spring", "1.1.1.1")
    client.force_login(user)
    html = client.get(f"/reading/{SajuReading.objects.get(user=user).id}").content.decode()
    assert "?target=other" not in html

"""F1 사주 등록·F2 명식표 화면 (2026-12-12 새 레이아웃)."""

import pytest
from django.contrib.auth import get_user_model

from core.models import SajuReading

pytestmark = pytest.mark.django_db
User = get_user_model()

SELF_FORM = {
    "target_type": "SELF",
    "name": "수연",
    "gender": "F",
    "calendar_type": "LUNAR",
    "is_leap_month": "1",
    "birth_year": "1998",
    "birth_month": "4",
    "birth_day": "17",
    "birth_hour": "9",
    "birth_minute": "30",
    "yajasi_split": "1",
}


def test_signup_makes_account_only_and_logs_in(client):
    pw = "Tiger-river-42"
    resp = client.post("/signup", {"username": "newbie", "password": pw, "password2": pw})
    assert resp.status_code == 302 and resp["Location"] == "/reading/new"
    assert not SajuReading.objects.filter(user__username="newbie").exists()
    assert client.get("/reading/new").status_code == 200  # 로그인된 상태


def test_signup_keeps_typed_username_on_error(client):
    resp = client.post("/signup", {"username": "keepme", "password": "a", "password2": "b"})
    assert resp.status_code == 400
    assert 'value="keepme"' in resp.content.decode()


def test_register_self_saves_profile_fields(auth_client, user):
    resp = auth_client.post("/reading/new", SELF_FORM)
    r = SajuReading.objects.get(user=user)
    assert resp["Location"] == f"/reading/{r.id}"
    assert (r.name, r.gender, r.calendar_type, r.is_leap_month, r.yajasi_split) == (
        "수연",
        "F",
        "LUNAR",
        True,
        True,
    )
    assert str(r.birth_date_input) == "1998-04-17" and r.birth_time_input.strftime("%H:%M") == "09:30"
    assert r.consent_at is None


def test_leap_month_ignored_for_solar(auth_client, user):
    auth_client.post("/reading/new", {**SELF_FORM, "calendar_type": "SOLAR"})
    assert SajuReading.objects.get(user=user).is_leap_month is False


def test_unknown_time_stores_no_time(auth_client, user):
    form = {**SELF_FORM, "unknown_birth_time": "1"}
    auth_client.post("/reading/new", form)
    assert SajuReading.objects.get(user=user).birth_time_input is None


@pytest.mark.parametrize(
    "change, message",
    [
        ({"name": ""}, "이름 또는 닉네임"),
        ({"gender": ""}, "성별"),
        ({"birth_hour": "", "birth_minute": ""}, "태어난 시간"),
        ({"birth_month": "2", "birth_day": "30"}, "생년월일"),
    ],
)
def test_register_validation(auth_client, user, change, message):
    resp = auth_client.post("/reading/new", {**SELF_FORM, **change})
    assert resp.status_code == 400
    assert message in resp.content.decode()
    assert not SajuReading.objects.filter(user=user).exists()


def test_register_other_needs_relation_and_consent(auth_client, user):
    base = {**SELF_FORM, "target_type": "OTHER", "name": "엄마"}
    assert auth_client.post("/reading/new", base).status_code == 400
    assert auth_client.post("/reading/new", {**base, "relation": "FAMILY"}).status_code == 400
    resp = auth_client.post("/reading/new", {**base, "relation": "FAMILY", "consent": "1"})
    assert resp.status_code == 302
    other = SajuReading.objects.get(user=user, target_type="OTHER")
    assert other.relation == "FAMILY" and other.consent_at is not None


def test_other_copies_my_calculation_setting(auth_client, user):
    auth_client.post("/reading/new", SELF_FORM)  # 야자시 켬
    auth_client.post(
        "/reading/new",
        {**SELF_FORM, "target_type": "OTHER", "relation": "FRIEND", "consent": "1", "yajasi_split": ""},
    )
    assert SajuReading.objects.get(user=user, target_type="OTHER").yajasi_split is True


def test_register_with_pending_question_returns_home(auth_client, user):
    session = auth_client.session
    session["pending_consult"] = {"category": "career", "question": "옮길까?"}
    session.save()
    resp = auth_client.post("/reading/new", SELF_FORM)
    assert resp["Location"] == "/"


def test_register_screens_render(auth_client):
    html = auth_client.get("/reading/new").content.decode()
    assert "야자시/조자시 적용" in html and 'name="birth_hour"' in html
    other = auth_client.get("/reading/new?target=other").content.decode()
    assert 'name="consent"' in other and 'name="relation"' in other


def test_reading_detail_shows_profile_and_stub_notice(auth_client, user):
    auth_client.post("/reading/new", SELF_FORM)
    r = SajuReading.objects.get(user=user)
    html = auth_client.get(f"/reading/{r.id}").content.decode()
    assert "수연" in html and "1998년 4월 17일" in html and "윤달" in html
    assert "예시 결과" in html and "야자시/조자시 적용" in html
    assert html.count('class="meter ') >= 5  # 오행 5줄

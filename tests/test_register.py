"""F1 사주 등록·F2 명식표 화면 (2026-12-12 새 레이아웃)."""

from datetime import date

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
    "birth_month": "5",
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
    assert str(r.birth_date_input) == "1998-05-17" and r.birth_time_input.strftime("%H:%M") == "09:30"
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


def test_reading_detail_shows_engine_chart(auth_client, user):
    auth_client.post("/reading/new", SELF_FORM)
    r = SajuReading.objects.get(user=user)
    assert r.model_version.startswith("engine-") and not r.is_stub
    html = auth_client.get(f"/reading/{r.id}").content.decode()
    assert "수연" in html and "1998년 5월 17일" in html and "윤달" in html
    assert "예시 결과" not in html and "야자시/조자시 적용" in html
    assert html.count('class="meter ') >= 5  # 오행 5줄
    # 음력 1998년 윤5월 17일 = 양력 1998-07-10, 09:30 → 戊寅년 己未월 戊午일 丁巳시
    for char in ["戊", "寅", "己", "未", "午", "丁", "巳"]:
        assert f'class="chart__char">{char}<' in html
    assert "대운" in html and "luck__item" in html and "strength__badge" in html


def test_register_rejects_nonexistent_lunar_date(auth_client, user):
    resp = auth_client.post("/reading/new", {**SELF_FORM, "birth_month": "4"})  # 1998년에 윤4월은 없다
    assert resp.status_code == 400
    assert "없는 음력 날짜" in resp.content.decode()
    assert not SajuReading.objects.filter(user=user).exists()


def test_stub_reading_is_recomputed_on_view(auth_client, user):
    r = SajuReading.objects.create(
        user=user, calendar_type="SOLAR", birth_date_input=date(2000, 1, 1), model_version="stub"
    )
    auth_client.get(f"/reading/{r.id}")
    r.refresh_from_db()
    assert r.model_version.startswith("engine-")
    assert r.raw_result["day"]["text"] == "戊午"


def test_register_saves_advanced_settings_and_other_follows(auth_client, user):
    auth_client.post("/reading/new", {**SELF_FORM, "true_solar": "1", "hap_transform": "1"})
    me = SajuReading.objects.get(user=user)
    assert (me.true_solar, me.hap_transform, me.johu_gungseong) == (True, True, False)
    assert me.raw_result["config"]["time_correction"] == "true_solar"
    auth_client.post(
        "/reading/new?target=other",
        {
            **SELF_FORM,
            "target_type": "OTHER",
            "name": "민지",
            "relation": "FRIEND",
            "consent": "1",
            "johu_gungseong": "1",
        },
    )
    other = SajuReading.objects.get(user=user, target_type="OTHER")
    # 함께 볼 사람은 내 설정을 따른다 (폼 값은 무시)
    assert (other.yajasi_split, other.true_solar, other.hap_transform, other.johu_gungseong) == (
        True,
        True,
        True,
        False,
    )


def test_settings_change_recomputes_everyone(auth_client, user):
    auth_client.post("/reading/new", {**SELF_FORM, "yajasi_split": ""})
    me = SajuReading.objects.get(user=user)
    other = SajuReading.objects.create(
        user=user, target_type="OTHER", calendar_type="SOLAR", birth_date_input=date(2000, 1, 1), name="민지"
    )
    resp = auth_client.post(f"/reading/{me.id}/settings", {"hap_transform": "1", "johu_gungseong": "1"})
    assert resp.status_code == 302
    me.refresh_from_db()
    other.refresh_from_db()
    assert me.hap_transform and me.johu_gungseong and not me.yajasi_split
    assert other.hap_transform and other.johu_gungseong
    assert other.raw_result["config"]["johu_gungseong"] is True
    html = auth_client.get(f"/reading/{me.id}").content.decode()
    assert "궁성: 월지 2배" in html and "조후·궁성" in html


def test_settings_change_warns_when_day_pillar_changes(auth_client, user):
    form = {
        **SELF_FORM,
        "calendar_type": "SOLAR",
        "is_leap_month": "",
        "birth_hour": "23",
        "birth_minute": "40",
        "yajasi_split": "",
    }
    auth_client.post("/reading/new", form)
    me = SajuReading.objects.get(user=user)
    resp = auth_client.post(f"/reading/{me.id}/settings", {"yajasi_split": "1"}, follow=True)
    assert "일주가" in resp.content.decode()


def test_settings_only_on_own_self_reading(auth_client, user, make_user):
    other = SajuReading.objects.create(
        user=user, target_type="OTHER", calendar_type="SOLAR", birth_date_input=date(2000, 1, 1)
    )
    assert auth_client.post(f"/reading/{other.id}/settings", {"true_solar": "1"}).status_code == 404
    stranger = make_user("eve")
    theirs = SajuReading.objects.create(
        user=stranger, calendar_type="SOLAR", birth_date_input=date(2000, 1, 1)
    )
    assert auth_client.post(f"/reading/{theirs.id}/settings", {"true_solar": "1"}).status_code == 404
    assert auth_client.get(f"/reading/{theirs.id}/settings").status_code == 405


def test_calc_rules_page(client):
    html = client.get("/help/calc").content.decode()
    assert "팔자픽 계산 기준" in html and "득령" in html and "午未→화" in html

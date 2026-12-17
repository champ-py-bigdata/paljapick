"""태어난 도시 → 시태양시 경도 (saju_engine/cities.py, core.saju.config_for, 등록·명식표 화면)."""

from datetime import date, time

import pytest

from core.models import SajuReading
from core.saju import apply_analysis, config_for
from saju_engine import BirthInput, SajuConfig, compute
from saju_engine.cities import CITIES, longitude_for

pytestmark = pytest.mark.django_db

REGISTER = {
    "target_type": "SELF",
    "name": "봄",
    "gender": "F",
    "calendar_type": "SOLAR",
    "birth_year": "1995",
    "birth_month": "3",
    "birth_day": "1",
    "birth_hour": "9",
    "birth_minute": "35",
}


def test_city_table():
    assert all(124 < lon < 132 for lon in CITIES.values())  # 국내 경도 범위
    assert longitude_for("") is None and longitude_for("서울") is None  # 엔진 기본(서울)과 같게
    assert longitude_for("부산") == 129.08
    with pytest.raises(ValueError):
        longitude_for("도쿄")


def test_city_only_changes_true_solar(user):
    r = SajuReading.objects.create(
        user=user, calendar_type="SOLAR", birth_date_input=date(1995, 3, 1), birth_city="부산"
    )
    assert config_for(r).birth_longitude is None  # 30분 보정에는 도시를 쓰지 않는다
    r.true_solar = True
    assert config_for(r).birth_longitude == 129.08
    r.birth_city = "서울"
    assert config_for(r) == SajuConfig(time_correction="true_solar")  # 서울은 기존 해시 그대로


def test_east_city_can_move_hour_pillar():
    # 진태양시로 서울은 巳시 경계 전, 울릉은 약 16분 늦게 잡혀 경계를 넘는 시각
    birth = BirthInput(calendar="SOLAR", birth_date=date(1995, 3, 1), birth_time=time(9, 35))
    seoul = compute(birth, SajuConfig(time_correction="true_solar"))
    ulleung = compute(birth, SajuConfig(time_correction="true_solar", birth_longitude=CITIES["울릉"]))
    assert (seoul.hour.text, ulleung.hour.text) == ("壬辰", "癸巳")


def test_register_saves_city(auth_client, user):
    resp = auth_client.post("/reading/new", {**REGISTER, "birth_city": "제주"})
    assert resp.status_code == 302
    r = SajuReading.objects.get(user=user)
    assert r.birth_city == "제주"
    html = auth_client.get(f"/reading/{r.id}").content.decode()
    assert "· 제주" in html and 'name="birth_city"' in html


def test_register_rejects_unknown_city(auth_client, user):
    resp = auth_client.post("/reading/new", {**REGISTER, "birth_city": "도쿄"})
    assert resp.status_code == 400
    assert not SajuReading.objects.filter(user=user).exists()


def test_register_seoul_is_blank(auth_client, user):
    auth_client.post("/reading/new", {**REGISTER, "birth_city": "서울"})
    assert SajuReading.objects.get(user=user).birth_city == ""


def test_change_city_recomputes_only_with_true_solar(auth_client, user):
    r = SajuReading.objects.create(
        user=user, calendar_type="SOLAR", birth_date_input=date(1995, 3, 1), birth_time_input=time(9, 35)
    )
    apply_analysis(r)
    hash_before = r.raw_result["config_hash"]

    auth_client.post(f"/reading/{r.id}/city", {"birth_city": "울릉"})
    r.refresh_from_db()
    assert r.birth_city == "울릉" and r.raw_result["config_hash"] == hash_before  # 30분 보정이라 그대로

    r.birth_city, r.true_solar = "", True
    r.save()
    apply_analysis(r)
    before = r.raw_result["hour"]["text"]
    resp = auth_client.post(f"/reading/{r.id}/city", {"birth_city": "울릉"}, follow=True)
    r.refresh_from_db()
    assert r.raw_result["hour"]["text"] != before
    assert "시주가" in resp.content.decode() and "출생지 울릉" in resp.content.decode()


def test_change_city_is_owner_only(client, make_user, user):
    r = SajuReading.objects.create(user=user, calendar_type="SOLAR", birth_date_input=date(1995, 3, 1))
    client.force_login(make_user("mallory"))
    assert client.post(f"/reading/{r.id}/city", {"birth_city": "부산"}).status_code == 404

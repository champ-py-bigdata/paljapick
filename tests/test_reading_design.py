"""F2 명식표 화면 (design v4 "내 사주" + v6 순서). 값은 엔진에서 오고, 화면은 순서·토글·눈금만 더한다."""

from datetime import date, time

import pytest
from django.utils import timezone

from core.models import SajuReading
from core.saju import ensure_analysis

pytestmark = pytest.mark.django_db


@pytest.fixture
def full_reading(user):
    r = SajuReading.objects.create(
        user=user,
        calendar_type="SOLAR",
        birth_date_input=date(1998, 4, 17),
        birth_time_input=time(9, 30),
        gender="F",
    )
    ensure_analysis(r)
    return r


def test_sections_follow_design_order(auth_client, full_reading):
    html = auth_client.get(f"/reading/{full_reading.id}").content.decode()
    order = [
        "sec-pillars",
        "sec-elements",
        "sec-tengods",
        "sec-daeun",
        "sec-seun",
        "sec-strength",
        "sec-next",
    ]
    positions = [html.index(f'id="{key}"') for key in order]
    assert positions == sorted(positions)


def test_element_toggle_counts_and_hidden_weighted(auth_client, full_reading):
    """features.md F2 ②: 8글자 단순 개수 ↔ 지장간 가중 비율."""
    full_reading.johu_gungseong = False
    full_reading.save()
    from core.saju import apply_analysis

    apply_analysis(full_reading)
    r = auth_client.get(f"/reading/{full_reading.id}")
    views = {v["key"]: v for v in r.context["element_views"]}
    assert set(views) == {"count", "hidden"}  # 해석 보정을 모두 끄면 두 가지
    assert sum(row["count"] for row in views["count"]["rows"]) == 8
    assert round(sum(row["value"] for row in views["hidden"]["rows"])) == 100
    html = r.content.decode()
    assert 'value="count" checked' in html and "지장간 포함" in html
    assert html.count('class="pentagon__generate"') == 5 and html.count('class="pentagon__control"') == 5


def test_element_toggle_adds_applied_view_when_corrections_on(auth_client, full_reading):
    full_reading.johu_gungseong = True
    full_reading.save()
    from core.saju import apply_analysis

    apply_analysis(full_reading)
    views = auth_client.get(f"/reading/{full_reading.id}").context["element_views"]
    assert [v["key"] for v in views] == ["applied", "count", "hidden"]  # 상담에 쓰는 비율을 먼저


def test_seun_shows_five_years_with_keywords(auth_client, full_reading):
    r = auth_client.get(f"/reading/{full_reading.id}")
    seun = r.context["seun"]
    this_year = timezone.localdate().year
    assert [s["year"] for s in seun] == list(range(this_year, this_year + 5))
    assert seun[0]["now"] and all(s["keyword"] for s in seun)


def test_daeun_marks_now_with_years(auth_client, full_reading):
    r = auth_client.get(f"/reading/{full_reading.id}")
    now = r.context["daeun_now"]
    assert now and now["current"] and now["end_year"] == now["year"] + 9
    assert "지금 대운" in r.content.decode()


def test_strength_scale_uses_engine_thresholds(auth_client, full_reading):
    from saju_engine.engine import STRONG_AT, WEAK_AT

    scale = auth_client.get(f"/reading/{full_reading.id}").context["strength_scale"]
    assert (scale["weak_at"], scale["strong_at"]) == (WEAK_AT, STRONG_AT)
    assert 0 <= scale["pos"] <= 100


def test_without_gender_explains_missing_daeun(auth_client, reading):
    html = auth_client.get(f"/reading/{reading.id}").content.decode()
    assert "성별을 입력하면 대운을 볼 수 있어요" in html


def test_register_explains_name_and_gender(auth_client):
    html = auth_client.get("/reading/new").content.decode()
    assert "이름은 화면에만 쓰고 AI에는 보내지 않아요" in html
    assert "대운이 흐르는 방향" in html


def test_joseup_shows_on_reading_and_summary(auth_client, user):
    """여름생 丙戌 甲午 壬辰 丙午: 원국 조습이 명식표 용신 설명과 상담 요약에 들어간다 (1.3.0)."""
    r = SajuReading.objects.create(
        user=user,
        calendar_type="SOLAR",
        birth_date_input=date(2006, 7, 2),
        birth_time_input=time(13, 14),
        gender="F",
    )
    ensure_analysis(r)
    r.refresh_from_db()
    assert "조습: 戌 조토가 더위를 더함, 辰 습토가 더위를 식힘." in r.summary_text
    html = auth_client.get(f"/reading/{r.id}").content.decode()
    assert "원국의 조습: 戌 조토가 더위를 더함, 辰 습토가 더위를 식힘." in html


def test_calc_rules_explain_joseup(client):
    html = client.get("/help/calc").content.decode()
    assert "조습:" in html and "습토" in html

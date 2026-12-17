"""F7 운세 흐름 타임라인 (web/flow.py, /reading/<id>/flow)."""

from datetime import date

import pytest

from core.models import SajuReading
from core.saju import compute_for
from core.trial import SAMPLE_BY_KEY
from web.flow import BALANCED_TEXT, PHASE_TEXT, balances, flow_for, phase


def _raw(key="spring"):
    s = SAMPLE_BY_KEY[key]
    r = SajuReading(
        target_type="SELF",
        calendar_type="SOLAR",
        birth_date_input=s.birth_date,
        birth_time_input=s.birth_time,
        gender=s.gender,
        name="x",
    )
    return compute_for(r).to_json()


def test_balance_rule():
    # 신약은 비겁·인성이, 신강은 식상·재성·관성이 균형을 맞춘다. 중화는 판단하지 않는다
    assert balances("신약", "정인") and balances("신약", "겁재")
    assert not balances("신약", "편재")
    assert balances("신강", "식신") and balances("신강", "정관")
    assert not balances("신강", "비견")
    assert balances("중화", "비견") is None and balances(None, "비견") is None


def test_phase_needs_stem_and_branch_to_agree():
    assert phase("신강", "식신", "편재") == "확장"
    assert phase("신강", "비견", "정인") == "정비"
    assert phase("신강", "식신", "비견") == "유지"
    assert phase("중화", "식신", "편재") == "유지"


def test_flow_rows_for_sample():
    f = flow_for(_raw("spring"), date(2026, 12, 17))  # 戊 일간 · 신강
    assert f["day_master"] == "戊" and f["strength"] == "신강"
    assert [p["when"] for p in f["seun"]] == ["2024", "2025", "2026", "2027", "2028"]
    assert [p["now"] for p in f["seun"]] == [False, False, True, False, False]
    assert len(f["wolun"]) == 12 and f["wolun"][11]["now"] and f["wolun"][0]["past"]
    assert sum(p["now"] for p in f["daeun"]) == 1
    # 2026 丙午: 천간 편인·지지 정인 → 신강에 힘을 보태 정비
    y2026 = f["seun"][2]
    assert (y2026["stem"], y2026["branch"]) == ("丙", "午")
    assert (y2026["stem_god"], y2026["branch_god"]) == ("편인", "정인")
    assert y2026["phase"] == "정비" and y2026["text"] == PHASE_TEXT["정비"]
    assert y2026["question"] == "2026년(병오년)은 나한테 어떤 흐름이야?"
    assert f["wolun"][2]["question"].startswith("2026년 3월(")
    assert f["daeun"][0]["question"].endswith("대운은 나한테 어떤 흐름이야?")
    assert sum(f["counts"].values()) == 17


def test_balanced_saju_is_all_keep():
    raw = {**_raw("spring"), "strength": "중화"}
    f = flow_for(raw, date(2026, 12, 17))
    assert {p["phase"] for p in f["seun"] + f["wolun"] + f["daeun"]} == {"유지"}
    assert f["seun"][0]["text"] == BALANCED_TEXT and f["balanced"]


def test_no_daeun_without_gender():
    raw = {**_raw("spring"), "daeun": []}
    assert flow_for(raw, date(2026, 12, 17))["daeun"] == []


@pytest.mark.django_db
def test_flow_page_renders_with_consult_forms(auth_client, user):
    s = SAMPLE_BY_KEY["spring"]
    r = SajuReading.objects.create(
        user=user,
        target_type="SELF",
        calendar_type="SOLAR",
        birth_date_input=s.birth_date,
        birth_time_input=s.birth_time,
        gender=s.gender,
        name="수연",
    )
    html = auth_client.get(f"/reading/{r.id}/flow").content.decode()
    assert "운세 흐름" in html and "flow__bar--" in html
    r.refresh_from_db()
    assert html.count('class="flow__col') == len(r.raw_result["daeun"]) + 5 + 12
    assert 'action="/consult/start"' in html and 'name="category" value="future"' in html
    assert "어떤 흐름이야?" in html
    # 명식 화면에서 이어지는 링크
    assert f"/reading/{r.id}/flow" in auth_client.get(f"/reading/{r.id}").content.decode()


@pytest.mark.django_db
def test_flow_page_owner_only_and_no_consult_for_other(auth_client, user, make_user):
    other_user = make_user("bob")
    theirs = SajuReading.objects.create(
        user=other_user, calendar_type="SOLAR", birth_date_input=date(1990, 1, 1)
    )
    assert auth_client.get(f"/reading/{theirs.id}/flow").status_code == 404
    partner = SajuReading.objects.create(
        user=user, target_type="OTHER", calendar_type="SOLAR", birth_date_input=date(1990, 1, 1), gender="M"
    )
    html = auth_client.get(f"/reading/{partner.id}/flow").content.decode()
    assert "flow__bar--" in html and "이 시기 상담하기" not in html


@pytest.mark.django_db
def test_flow_question_starts_future_consult(auth_client, user):
    s = SAMPLE_BY_KEY["spring"]
    SajuReading.objects.create(
        user=user,
        target_type="SELF",
        calendar_type="SOLAR",
        birth_date_input=s.birth_date,
        birth_time_input=s.birth_time,
        gender=s.gender,
    )
    resp = auth_client.post(
        "/consult/start", {"category": "future", "question": "2027년(정미년)은 나한테 어떤 흐름이야?"}
    )
    assert resp.status_code == 302 and resp["Location"].startswith("/chat/")

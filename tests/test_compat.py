"""F8 궁합 (features.md F8): 엔진 `compare_saju`, 상대 사주를 대조하는 Verifier, 상담에 사람 불러오기·빼기,
함께 볼 사람을 지울 때 상담·기억도 지우기. LLM은 부르지 않는다."""

import json
import uuid
from datetime import date, time

import pytest
import yaml
from django.utils import timezone

from agents.compat import compare_saju, facts_from, pair_card
from agents.graph import initial_state, run_consult
from agents.nodes.counselor import build_messages
from agents.nodes.router import route_by_rules, to_decision
from agents.nodes.saju_analyst import saju_analyst
from agents.state import LuckPeriod, RouteDecision, SajuFacts
from agents.verify_rules import Pair, apply_fixes, check_facts, verify_sentence
from core.models import Category, ConversationMessage, ConversationSession, SajuReading, UserMemory
from saju_engine.compat import compare, cross_relations, element_flow

ME = {"year": "甲戌", "month": "丁卯", "day": "庚子", "hour": None}
PARTNER = {"year": "丙子", "month": "辛卯", "day": "丙午", "hour": "甲午"}
ME_EL = {"목": 25.0, "화": 12.5, "토": 25.0, "금": 12.5, "수": 25.0}
PARTNER_EL = {"목": 0.0, "화": 50.0, "토": 12.5, "금": 25.0, "수": 12.5}


# ── 엔진 compare_saju ────────────────────────────────────────────────────
def test_compare_day_masters_mutual_gods_and_relations():
    c = compare(ME, ME_EL, PARTNER, PARTNER_EL, 2026)
    assert (c.day_master_a, c.day_master_b) == ("庚", "丙")
    assert c.day_master_flow == "b_controls_a"  # 화극금
    assert c.day_master_bond is None  # 丙庚은 천간합·충이 아니다
    assert (c.b_for_a, c.a_for_b) == ("편관", "편재")
    kinds = {(r.a, r.b, r.kind, r.chars) for r in c.relations}
    assert ("day", "day", "지지충", "子午") in kinds
    assert ("month", "month", "천간충", "丁辛") not in kinds  # 丁辛은 충이 아니다 (乙辛·丁癸만)
    assert ("year", "day", "지지합", "戌卯") not in kinds  # 같은 원국 안의 합은 보지 않는다
    assert all(r.a != "hour" for r in c.relations)  # 내 시주는 모른다
    assert c.notes == ["시주 미상 — 시주가 낀 합·충은 볼 수 없음"]
    # 두 일주끼리의 관계가 맨 앞 (카드·프롬프트가 앞에서부터 쓴다)
    assert (c.relations[0].a, c.relations[0].b) == ("day", "day")
    weights = [-(r.a == "day") - (r.b == "day") for r in c.relations]
    assert weights == sorted(weights)


def test_compare_elements_complement_and_seun():
    c = compare(ME, ME_EL, PARTNER, PARTNER_EL, 2026)
    assert c.a_lacks_b_fills == ["화", "금"]  # 나는 12.5% 이하, 상대는 25% 이상
    assert c.b_lacks_a_fills == ["목", "토", "수"]
    assert c.both_excess == [] and c.both_lack == []
    assert c.seun_pillar == "丙午"
    assert (c.seun_a.stem_god, c.seun_a.branch_god, c.seun_a.day_branch) == ("편관", "정관", "지지충")
    assert (c.seun_b.stem_god, c.seun_b.branch_god, c.seun_b.day_branch) == ("비견", "겁재", None)


def test_compare_stem_and_branch_combos():
    rels = cross_relations({"day": "甲子"}, {"day": "己丑"})
    assert [(r.kind, r.chars, r.element) for r in rels] == [
        ("천간합", "甲己", "토"),
        ("지지합", "子丑", "토"),
    ]
    c = compare({"day": "甲子"}, {"목": 50}, {"day": "己丑"}, {"토": 50}, 2026)
    assert c.day_master_bond.kind == "천간합"


@pytest.mark.parametrize(
    "a, b, flow",
    [("목", "목", "same"), ("목", "화", "a_generates_b"), ("수", "목", "a_generates_b"), ("목", "수", "b_generates_a"),
     ("목", "토", "a_controls_b"), ("금", "목", "a_controls_b"), ("목", "금", "b_controls_a")],
)  # fmt: skip
def test_element_flow(a, b, flow):
    assert element_flow(a, b) == flow


def test_compare_needs_day_pillars():
    with pytest.raises(ValueError):
        compare({"day": None}, {}, PARTNER, PARTNER_EL, 2026)


def _compat(partner_daeun="壬寅"):
    c = compare(ME, ME_EL, PARTNER, PARTNER_EL, 2026)
    return facts_from(
        c,
        partner_reading_id=9,
        relation="연인",
        elements_me=ME_EL,
        elements_partner=PARTNER_EL,
        partner_daeun=partner_daeun,
    )


def test_facts_wording_is_me_and_partner():
    f = _compat()
    assert f.day_master_flow == "상대(丙 화)가 나(庚 금)를 극함"
    assert (f.partner_for_me, f.me_for_partner) == ("편관", "편재")
    assert "내 일지-상대 일지 子午 지지충" in f.relations and f.day_branch_bond == "지지충"
    assert f.complements[0] == "나에게 적은 화를 상대가 채워 줌 (나 12.5% · 상대 50%)"
    assert f.seun == {
        "year": "2026",
        "pillar": "丙午",
        "me": "세운 천간 丙은 나에게 편관, 지지 午는 정관 · 내 일지와 지지충",
        "partner": "세운 천간 丙은 상대에게 비견, 지지 午는 겁재",
    }


# ── Verifier: 누구의 사주인지 가려 대조한다 ──────────────────────────────
LUCK = LuckPeriod(year=2026, month=12, daeun="甲子", seun="丙午", wolun="庚子")


def _people():
    me = SajuFacts(reading_id=1, day_master="庚", pillars=ME, elements=ME_EL, is_stub=False)
    partner = SajuFacts(reading_id=9, day_master="丙", pillars=PARTNER, elements=PARTNER_EL, is_stub=False)
    return me, Pair(partner=partner, caveats=[], compat=_compat())


def _v(text, pair=True):
    me, p = _people()
    return check_facts(text, me, LUCK, ["시주 미상"], p if pair else None)


@pytest.mark.parametrize(
    "text",
    [
        "상대의 일간은 병화야.",
        "네 일간은 경금이고, 상대의 일간은 병화야.",
        "상대는 병화 일간이라 따뜻해.",
        "병화 일간인 상대는 열정적이야.",  # 주어가 뒤에 와도 두 사람 중 하나와 맞으면 둔다
        "상대의 일주는 병오야.",
        "상대의 시주는 갑오야.",  # 나는 시주를 모르지만 상대는 안다
        "상대는 화 기운이 많은 편이야.",
        "두 사람 모두 토 기운이 강한 편은 아니야.",
        "상대는 너에게 편관이야.",
        "상대는 너에게 관성이라 긴장감이 있어.",
        "너는 상대에게 편재야.",
        "상대가 너를 극하는 관계야.",
        "두 사람의 일지는 충을 이뤄.",
        "두 사람의 일간끼리는 합도 충도 없어.",
        "상대의 지금 대운은 임인이야.",
        "지금 대운은 갑자야.",
        "상대적으로 너는 신중한 편이야.",
        "사람을 상대하는 일이 많지만 네 일간은 경금이야.",
    ],
)
def test_pair_ok_sentences(text):
    assert _v(text) == []


@pytest.mark.parametrize(
    "text, after",
    [
        ("상대의 일간은 갑목이야.", "상대의 일간은 병화야."),
        ("네 일간은 병화야.", "네 일간은 경금이야."),
        ("상대의 일주는 갑자야.", "상대의 일주는 병오야."),
        ("상대는 너에게 정재야.", "상대는 너에게 편관이야."),
        ("상대는 너에게 재성이야.", "상대는 너에게 관성이야."),
        ("너는 상대에게 정관이야.", "너는 상대에게 편재야."),
        ("상대의 지금 대운은 갑자야.", "상대의 지금 대운은 임인이야."),
    ],
)
def test_pair_fixable_sentences(text, after):
    [v] = _v(text)
    assert v.kind == "fact" and v.after == after


@pytest.mark.parametrize(
    "text",
    [
        "두 사람의 일지는 합을 이뤄 생활 리듬이 잘 맞아.",
        "두 사람의 일간은 천간합이라 끌림이 커.",
        "상대가 너를 생해 주는 관계야.",
        "너는 상대를 극하는 쪽이야.",
        "상대는 목 기운이 많은 편이야.",
        "두 사람 모두 화 기운이 많아.",  # 나는 화가 적다
        "병화 일간과 갑목 일간인 상대는 잘 맞아.",  # 갑목은 두 사람 누구의 일간도 아니다
    ],
)
def test_pair_unfixable_sentences(text):
    [v] = _v(text)
    assert v.kind == "fact" and v.after is None


PAIR_EVAL = yaml.safe_load(open("evals/verifier.yaml", encoding="utf-8"))["pair"]


def test_pair_eval_false_positive_and_detection_rates():
    """궁합 평가셋: 오탐률 ≤ 5%, 놓침률 ≤ 5% (agents.md 9장 기준과 같게)."""
    assert len(PAIR_EVAL["ok"]) >= 30 and len(PAIR_EVAL["bad"]) >= 20
    flagged = [t for t in PAIR_EVAL["ok"] if _v(t)]
    missed = [b["text"] for b in PAIR_EVAL["bad"] if not any(v.kind == b["kind"] for v in _v(b["text"]))]
    assert len(flagged) / len(PAIR_EVAL["ok"]) <= 0.05, flagged
    assert len(missed) / len(PAIR_EVAL["bad"]) <= 0.05, missed


def test_pair_eval_without_partner_does_not_touch_partner_claims():
    """상대를 불러오지 않은 상담에서 상대의 사실을 말하면 대조하지 않는다 (내 사주로 고치지 않는다)."""
    partner_only = [
        t for t in PAIR_EVAL["ok"] + [b["text"] for b in PAIR_EVAL["bad"]] if t.startswith("상대의 일간")
    ]
    assert partner_only and all(_v(t, pair=False) == [] for t in partner_only)


def test_without_partner_partner_claims_are_not_checked_against_me():
    # 상대를 불러오지 않았으면 "상대의 일간"을 내 일간으로 고치지 않는다 (예전에는 경금으로 바꿨다)
    assert _v("상대의 일간은 병화야.", pair=False) == []
    assert _v("네 일간은 병화야.", pair=False)[0].after == "네 일간은 경금이야."


def test_partner_unknown_hour_is_checked():
    me, p = _people()
    partner = p.partner.model_copy(update={"pillars": {**PARTNER, "hour": None}})
    pair = Pair(partner=partner, caveats=["시주 미상"], compat=p.compat)
    [v] = check_facts("상대의 시주는 갑오야.", me, LUCK, [], pair)
    assert "상대가 태어난 시간을 몰라" in v.reason


def test_streaming_sentence_fix_uses_partner_facts():
    me, p = _people()
    fixed, violations = verify_sentence("상대의 일간은 갑목이야. ", me, LUCK, [], pair=p)
    assert fixed == "상대의 일간은 병화야. " and len(violations) == 1
    text = "상대는 너에게 편관이야.\n두 사람의 일지는 합이야.\n대화를 늘려 봐."
    assert apply_fixes(text, _v(text)) == "상대는 너에게 편관이야.\n\n대화를 늘려 봐."


# ── Router ──────────────────────────────────────────────────────────────
def test_router_rules_mark_partner_questions():
    assert route_by_rules("우리 잘 맞아?", "LOVE", has_partner=True).about_partner is True
    assert route_by_rules("우리 잘 맞아?", "LOVE").about_partner is False
    assert route_by_rules("편재가 뭐야?", "LOVE", has_partner=True).about_partner is False


def test_router_llm_about_partner_needs_a_loaded_partner():
    from agents.nodes.router import RouterOutput

    out = RouterOutput(
        intent="saju_question", categories=["LOVE"], time_text=None, year=None, month=None,
        search_query="궁합", needs_memory=False, risk_flags=[], about_partner=True,
    )  # fmt: skip
    assert to_decision(out, "LOVE", has_partner=True).about_partner is True
    assert to_decision(out, "LOVE", has_partner=False).about_partner is False
    concept = out.model_copy(update={"intent": "concept_question"})
    assert to_decision(concept, "LOVE", has_partner=True).about_partner is False


# ── SajuAnalyst + Counselor 프롬프트 ─────────────────────────────────────
@pytest.fixture
def partner(user, reading):
    return SajuReading.objects.create(
        user=user,
        target_type="OTHER",
        name="지민",
        relation="PARTNER",
        gender="F",
        calendar_type="SOLAR",
        birth_date_input=date(1996, 7, 21),
        birth_time_input=time(14, 30),
        consent_at=timezone.now(),
    )


def _state(user, reading, partner, message="우리 잘 맞아?", about=True):
    state = initial_state(
        session_id="s1",
        user_id=user.id,
        reading_id=reading.id,
        session_category="LOVE",
        user_message=message,
        history=[],
        partner_reading_id=partner.id if partner else None,
    )
    state["route"] = RouteDecision(intent="saju_question", categories=["LOVE"], about_partner=about)
    return state


@pytest.mark.django_db
def test_saju_analyst_loads_partner_and_compat(user, reading, partner):
    out = saju_analyst(_state(user, reading, partner))
    assert out["partner"].reading_id == partner.id and out["partner"].pillars["hour"]  # 상대는 시간을 안다
    compat = out["compat"]
    assert compat.partner_reading_id == partner.id and compat.relation == "연인"
    assert compat.day_masters == {"me": out["saju"].day_master, "partner": out["partner"].day_master}
    assert compat == compare_saju(user.id, reading.id, partner.id, on=timezone.localdate())


@pytest.mark.django_db
def test_saju_analyst_ignores_other_users_partner(user, reading, make_user):
    mallory = make_user("mallory")
    theirs = SajuReading.objects.create(
        user=mallory, target_type="OTHER", calendar_type="SOLAR", birth_date_input=date(1990, 1, 1),
        consent_at=timezone.now(),
    )  # fmt: skip
    state = _state(user, reading, None)
    state["partner_reading_id"] = theirs.id
    out = saju_analyst(state)
    assert out["partner"] is None and out["compat"] is None
    assert compare_saju(user.id, reading.id, theirs.id, on=timezone.localdate()) is None


@pytest.mark.django_db
def test_counselor_prompt_has_both_charts_but_no_partner_identity(user, reading, partner):
    state = _state(user, reading, partner)
    state.update(saju_analyst(state))
    system, user_prompt, tag = build_messages(state)
    assert "[함께 보는 사람과의 상담: 궁합]" in system and "+ 버튼" not in system
    assert "[상대 사주 사실] (나와의 관계: 연인)" in user_prompt and "[두 사주 비교]" in user_prompt
    assert state["compat"].partner_for_me in user_prompt
    for secret in ("지민", "1996-07-21", "14:30", "partner_reading_id", "day_branch_bond"):
        assert secret not in system + user_prompt
    assert tag.startswith("counselor/_base@v") and tag.endswith("+compat@v1")


@pytest.mark.django_db
def test_counselor_prompt_without_partner_question_stays_single(user, reading, partner):
    state = _state(user, reading, partner, "내 이직운은?", about=False)
    state.update(saju_analyst(state))
    system, user_prompt, tag = build_messages(state)
    assert "[상대 사주 사실]" not in user_prompt and "+compat" not in tag
    assert state["compat"] is not None  # Verifier는 상대 문장을 대조할 수 있게 여전히 싣는다


def test_counselor_prompt_suggests_loading_partner_when_none():
    state = {
        "session_category": "LOVE",
        "user_message": "남자친구랑 잘 맞을까?",
        "route": RouteDecision(intent="saju_question", categories=["LOVE"]),
    }
    system, _, _ = build_messages(state)
    assert "+ 버튼에서 그 사람의 명식을 불러오면" in system


@pytest.mark.django_db
def test_graph_with_partner_runs_and_traces_partner_id(user, reading, partner):
    out = run_consult(_state(user, reading, partner))
    assert out["compat"] is not None and out["route"].about_partner
    from agents.graph import trace_of

    trace = trace_of(out)
    assert trace["partner"] == partner.id and "지민" not in json.dumps(trace, ensure_ascii=False)


# ── 상담에 사람 불러오기·빼기 (API) ──────────────────────────────────────
def _post(client, sid, reading_id):
    return client.post(
        f"/api/session/{sid}/partner",
        data=json.dumps({"reading_id": reading_id}),
        content_type="application/json",
    )


@pytest.mark.django_db
def test_load_and_remove_partner(auth_client, session, partner):
    r = _post(auth_client, session.id, partner.id)
    data = r.json()
    assert r.status_code == 200 and data["partner"] == {"id": partner.id, "name": "지민"}
    session.refresh_from_db()
    assert session.partner_reading_id == partner.id and list(session.partners_used.all()) == [partner]
    msg = data["message"]
    assert msg["role"] == "system" and msg["content"] == "지민님과 함께 보기 시작했어요."
    assert msg["pair"]["me"]["label"] == "나" and msg["pair"]["partner"]["label"] == "지민"
    assert msg["pair"]["me"]["pillars"][0]["ko"] == "모름"  # 내 시주는 모른다
    assert msg["pair"]["lines"][0].startswith("상대는 나에게 ")

    # 같은 사람을 다시 불러오면 바뀌는 게 없다
    assert _post(auth_client, session.id, partner.id).json()["message"] is None

    # 대화 조회에 안내 메시지와 카드가 있다
    rows = auth_client.get(f"/api/session/{session.id}/messages").json()["messages"]
    assert [m["role"] for m in rows] == ["system"] and rows[0]["pair"]["partner"]["label"] == "지민"

    off = _post(auth_client, session.id, None).json()
    assert off["partner"] is None and off["message"]["content"] == "지민님을 이 상담에서 뺐어요."
    session.refresh_from_db()
    assert session.partner_reading_id is None and list(session.partners_used.all()) == [partner]
    assert _post(auth_client, session.id, None).json()["message"] is None


@pytest.mark.django_db
def test_partner_rules(auth_client, user, reading, session, partner, make_user):
    theirs = SajuReading.objects.create(
        user=make_user("mallory"), target_type="OTHER", calendar_type="SOLAR", birth_date_input=date(1990, 1, 1),
        consent_at=timezone.now(),
    )  # fmt: skip
    no_consent = SajuReading.objects.create(
        user=user, target_type="OTHER", calendar_type="SOLAR", birth_date_input=date(1990, 1, 1)
    )
    for bad in (theirs.id, reading.id, no_consent.id, 999999):
        assert _post(auth_client, session.id, bad).status_code == 404, bad
    assert _post(auth_client, session.id, "1").status_code == 404
    assert (
        auth_client.post(
            f"/api/session/{session.id}/partner", data="{}", content_type="application/json"
        ).status_code
        == 400
    )
    assert _post(auth_client, "nope", partner.id).status_code == 404
    session.status = "ENDED"
    session.save()
    assert _post(auth_client, session.id, partner.id).status_code == 409


@pytest.mark.django_db
def test_partner_api_needs_login_and_csrf(client, session, partner):
    assert _post(client, session.id, partner.id).status_code in (302, 401, 403)


@pytest.mark.django_db
def test_turn_with_partner_keeps_system_notes_out_of_history(auth_client, session, partner, monkeypatch):
    _post(auth_client, session.id, partner.id)
    seen = {}

    import core.views

    def fake_run(state):
        seen.update(state)
        return run_consult(state)

    monkeypatch.setattr(core.views, "run_consult", fake_run)
    r = auth_client.post(
        f"/api/session/{session.id}/messages",
        data=json.dumps({"message": "우리 잘 맞아?"}),
        content_type="application/json",
    )
    assert r.status_code == 200
    assert seen["partner_reading_id"] == partner.id and seen["history"] == []  # 안내 메시지는 이력에 없다
    reply = ConversationMessage.objects.filter(session=session, role="assistant").get()
    assert reply.trace["partner"] == partner.id
    assert reply.cards["saju"][0]["label"].startswith("두 일간 ")  # 궁합 근거가 앞에


# ── 함께 볼 사람 지우기 ─────────────────────────────────────────────────
@pytest.mark.django_db
def test_deleting_partner_deletes_sessions_that_used_them_and_their_memories(
    auth_client, user, reading, session, partner
):
    other_session = ConversationSession.objects.create(
        id=str(uuid.uuid4()), user=user, category=Category.objects.get(key="CAREER"), reading=reading
    )
    _post(auth_client, session.id, partner.id)
    _post(auth_client, session.id, None)  # 빼도 그 상담은 그 사람 이야기를 담고 있다
    UserMemory.objects.create(
        user=user, session=session, text="연인과 자주 다툰다", embedder="hashing", embedding=[0.0]
    )
    UserMemory.objects.create(
        user=user, session=other_session, text="개발자", embedder="hashing", embedding=[0.0]
    )

    page = auth_client.get(f"/reading/{partner.id}").content.decode()
    assert "이 사람을 함께 본 상담 1개와 그 상담에서 만든 기억도 함께 지워져요" in page

    r = auth_client.post(f"/reading/{partner.id}/delete", {"confirm": "1"})
    assert r.status_code == 302
    assert not SajuReading.objects.filter(id=partner.id).exists()
    assert list(ConversationSession.objects.values_list("id", flat=True)) == [other_session.id]
    assert list(UserMemory.objects.values_list("text", flat=True)) == ["개발자"]


@pytest.mark.django_db
def test_chat_page_shows_current_partner(auth_client, session, partner):
    _post(auth_client, session.id, partner.id)
    r = auth_client.get(f"/chat/{session.id}/")
    html = r.content.decode()
    assert r.context["partner"] == {"id": partner.id, "name": "지민"}
    assert r.context["partners"][0]["current"] is True
    assert 'aria-checked="true"' in html and "지민님을 이 상담에서 빼기" in html


@pytest.mark.django_db
def test_pair_card_values(user, reading, partner):
    card = pair_card(reading, partner)
    assert [c["pos"] for c in card["me"]["pillars"]] == ["시주", "일주", "월주", "연주"]
    assert card["partner"]["detail"] == "연인" and card["partner"]["pillars"][0]["stem"]
    assert card["me"]["day_master_el"] in {"wood", "fire", "earth", "metal", "water"}

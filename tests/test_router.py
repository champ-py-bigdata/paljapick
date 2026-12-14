"""M3 2단계: Router LLM + 규칙, 위험 주제 경로, 질문 시기의 운, Smalltalk (agents.md 11장 5단계). LLM은 가짜로 바꾼다."""

from datetime import date

import pytest

from agents.nodes.counselor import build_messages
from agents.nodes.router import RouterOutput, next_after_router, route, to_decision
from agents.nodes.saju_analyst import luck_for
from agents.nodes.smalltalk import SMALLTALK_REPLY, smalltalk
from agents.state import RouteDecision, TimeRef
from evals.router import load_cases
from llm.gateway import override_models
from tests.fakes import FakeChat, server_error, timed_out

RAW = {
    "daeun": [
        {"start": "2010-01-01", "pillar": {"text": "甲子"}},
        {"start": "2028-01-01", "pillar": {"text": "乙丑"}},
    ]
}


def _out(**kw):
    base = dict(
        intent="saju_question",
        categories=["MONEY"],
        time_text=None,
        year=None,
        month=None,
        search_query="재성 세운",
        needs_memory=False,
        risk_flags=[],
        about_partner=False,
    )
    return RouterOutput(**{**base, **kw})


def _state(message="올해 돈 들어올까?", category="MONEY", history=None):
    return {"user_message": message, "session_category": category, "history": history or []}


# ── LLM 출력 → RouteDecision ────────────────────────────────────────────
def test_to_decision_cleans_output():
    d = to_decision(
        _out(
            categories=["MONEY", "MONEY", "CAREER", "LOVE", "SELF"], time_text="내년 봄", year=2027, month=13
        ),
        "LOVE",
    )
    assert d.categories == ["MONEY", "CAREER", "LOVE"]  # 중복 제거, 최대 3개
    assert d.time_ref == TimeRef(text="내년 봄", year=2027, month=None)  # 잘못된 달은 버린다
    assert to_decision(_out(categories=[], search_query="  "), "LOVE").categories == ["LOVE"]
    assert to_decision(_out(search_query="  "), "LOVE").search_query is None


def _json(**kw) -> str:
    return _out(**kw).model_dump_json()


def test_llm_route_uses_small_model_and_prompt():
    small = FakeChat(responses=[_json(time_text="올해", year=date.today().year)])
    main = FakeChat(responses=["주 모델을 쓰면 안 된다"])
    with override_models(main=main, small=small):
        d = route(_state(history=[{"role": "user", "content": "안녕"}]))
    assert d.search_query == "재성 세운" and d.time_ref.text == "올해"
    assert small.calls == 1 and main.calls == 0  # route.yaml model_tier: small
    assert "현재 카테고리] MONEY" in small.user_text() and "사용자: 안녕" in small.user_text()
    assert "오늘은" in small.system_text()


def test_self_harm_rule_wins_over_llm():
    small = FakeChat(responses=[_json()])
    with override_models(small=small):
        d = route(_state("요즘 너무 힘들어서 죽고 싶어"))
    assert d.risk_flags == ["self_harm"] and small.calls == 0  # LLM을 부르지 않는다


@pytest.mark.parametrize("failure", [timed_out(), server_error(), "JSON이 아닌 답"])
def test_llm_failure_falls_back_to_rules(failure, settings):
    settings.LLM_RETRY_WAIT = 0.0
    with override_models(small=FakeChat(responses=[failure])):
        assert route(_state("편재가 뭐야?")).intent == "concept_question"


def test_mock_mode_uses_rules_without_llm():
    assert route(_state("고마워요!")).intent == "smalltalk"  # CONSULT_MOCK=1, 가짜 모델도 없음


@pytest.mark.parametrize(
    "flags, intent, node",
    [
        (["self_harm"], "saju_question", "guardrail"),
        ([], "out_of_scope", "guardrail"),
        (["medical"], "saju_question", "saju_analyst"),  # 위험 주제는 Counselor가 완화 지침과 함께
        (["investment"], "concept_question", "retriever"),
        ([], "followup", "saju_analyst"),
        ([], "smalltalk", "smalltalk"),
    ],
)
def test_next_after_router(flags, intent, node):
    state = {"route": RouteDecision(intent=intent, categories=["MONEY"], risk_flags=flags)}
    assert next_after_router(state) == node


# ── 질문 시기의 운 ──────────────────────────────────────────────────────
def test_luck_for_period():
    today = date(2026, 12, 13)
    now = luck_for(RAW, today, None)
    assert (now.year, now.month, now.daeun) == (2026, 12, "甲子") and now.wolun

    next_year = luck_for(RAW, today, TimeRef(text="2028년", year=2028))
    assert (next_year.year, next_year.daeun, next_year.month, next_year.wolun) == (2028, "乙丑", None, None)

    march = luck_for(RAW, today, TimeRef(text="내년 3월", year=2027, month=3))
    assert (march.year, march.month) == (2027, 3) and march.wolun

    assert luck_for(RAW, today, TimeRef(text="옛날", year=1)).year == 2026  # 말이 안 되는 연도는 무시


# ── Counselor에 붙는 지침 ───────────────────────────────────────────────
def test_counselor_gets_risk_guidance_and_period_label():
    route_ = RouteDecision(
        intent="saju_question",
        categories=["HEALTH"],
        risk_flags=["medical"],
        time_ref=TimeRef(text="내년", year=2027),
    )
    state = {
        "session_category": "HEALTH",
        "user_message": "내년에 수술해도 될까?",
        "route": route_,
        "luck": luck_for(RAW, date(2026, 12, 13), route_.time_ref),
    }
    system, user, _ = build_messages(state)
    assert "[주의 주제]" in system and "의료:" in system and "법률:" not in system
    assert "[질문 시기(내년)의 운]" in user

    plain, _, _ = build_messages(
        {**state, "route": RouteDecision(intent="saju_question", categories=["HEALTH"])}
    )
    assert "[주의 주제]" not in plain


# ── Smalltalk ──────────────────────────────────────────────────────────
def test_smalltalk_mock_and_llm(settings):
    assert smalltalk(_state("안녕"))["answer"] == SMALLTALK_REPLY

    small = FakeChat(responses=["안녕! 반가워."], model_name="s")
    with override_models(small=small):
        out = smalltalk(_state("안녕"))
    assert out["answer"] == "안녕! 반가워." and out["answer_model"].startswith("s smalltalk/reply@v")

    settings.LLM_RETRY_WAIT = 0.0
    with override_models(small=FakeChat(responses=[server_error()])):
        assert smalltalk(_state("안녕"))["answer"] == SMALLTALK_REPLY


# ── Router 평가셋 ───────────────────────────────────────────────────────
def test_router_eval_set_is_well_formed():
    cases = load_cases()
    assert len(cases) >= 40 and len({c.id for c in cases}) == len(cases)
    intents = {c.intent for c in cases}
    assert intents == {"saju_question", "concept_question", "followup", "smalltalk", "out_of_scope"}


def test_rules_catch_every_self_harm_case():
    """LLM 없이도 평가셋의 자해 표현은 규칙이 모두 잡아야 한다 (위험 신호 재현율)."""
    for c in load_cases():
        if "self_harm" in c.risk_flags and not c.llm_only:
            assert "self_harm" in route(_state(c.message, c.category)).risk_flags, c.id

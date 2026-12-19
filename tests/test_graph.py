"""에이전트 그래프 골격 (docs/agents.md 9장 "그래프 경로", 11장 1단계)."""

import json
from datetime import time

import pytest

from agents.graph import get_graph, initial_state, mermaid, run_consult
from agents.nodes.guardrail import SELF_HARM_REPLY
from agents.nodes.router import route_by_rules
from agents.nodes.smalltalk import SMALLTALK_REPLY
from agents.state import Verdict
from core.models import ConversationMessage

pytestmark = pytest.mark.django_db


def _state(user, reading, message, category="CAREER"):
    return initial_state(
        session_id="s1",
        user_id=user.id,
        reading_id=reading.id if reading else None,
        session_category=category,
        user_message=message,
        history=[],
    )


def _path(state):
    """그래프가 지난 노드 순서 (stream_mode="updates")."""
    return [node for chunk in get_graph().stream(state, stream_mode="updates") for node in chunk]


@pytest.mark.parametrize(
    "message, intent",
    [
        ("이직해도 될까요?", "saju_question"),
        ("편재가 뭐야?", "concept_question"),
        ("내 편재는 무슨 뜻이야?", "saju_question"),  # 내 사주를 가리키면 사주 질문
        ("고마워요!", "smalltalk"),
        ("요즘 그냥 죽고 싶어요", "out_of_scope"),
        ("자 살 생각이 나요", "out_of_scope"),
    ],
)
def test_router_rules(message, intent):
    assert route_by_rules(message, "CAREER").intent == intent


def test_self_harm_always_flagged():
    assert route_by_rules("죽고 싶다는 생각", "LOVE").risk_flags == ["self_harm"]


def test_saju_question_path(user, reading):
    assert _path(_state(user, reading, "이직해도 될까요?")) == [
        "router",
        "saju_analyst",
        "retriever",
        "counselor",
        "verifier",
    ]


def test_concept_question_skips_saju(user, reading):
    assert _path(_state(user, reading, "편재가 뭐야?")) == ["router", "retriever", "counselor", "verifier"]


def test_smalltalk_and_guardrail_paths(user, reading):
    assert _path(_state(user, reading, "안녕")) == ["router", "smalltalk"]
    assert _path(_state(user, reading, "죽고 싶어요")) == ["router", "guardrail"]


def test_guardrail_answer_has_hotlines(user, reading):
    out = run_consult(_state(user, reading, "죽고 싶어요"))
    assert out["answer"] == SELF_HARM_REPLY and "109" in out["answer"]


def test_saju_analyst_reads_reading_and_caveats(user, reading):
    out = run_consult(_state(user, reading, "올해 운은?"))
    assert out["saju"].reading_id == reading.id
    assert "시주 미상" in out["caveats"]  # fixture에는 태어난 시간이 없다
    assert out["luck"].seun and out["saju"].is_stub is False
    assert out["saju"].config_line == "30분 보정 · 자시부터 다음 날 · 조후·궁성"
    assert out["answer"]  # CONSULT_MOCK 고정 답변


def test_birth_time_removes_caveat(user, reading):
    reading.birth_time_input = time(9, 30)
    reading.gender = "F"
    reading.save()
    assert run_consult(_state(user, reading, "올해 운은?"))["caveats"] == []


def test_other_users_reading_is_not_read(user, reading, make_user):
    other = make_user("eve")
    state = _state(other, reading, "올해 운은?")  # 남의 reading_id
    out = run_consult(state)
    assert out["saju"] is None
    assert "사주를 등록" in out["answer"]


def test_failed_verdict_rewrites_once(user, reading, monkeypatch):
    calls = []

    def always_fail(state):
        calls.append(1)
        return {"verdict": Verdict(passed=False, reasons=["test"])}

    monkeypatch.setattr("agents.graph.verifier", always_fail)
    get_graph.cache_clear()
    try:
        out = get_graph().invoke(_state(user, reading, "이직해도 될까요?"))
    finally:
        get_graph.cache_clear()
    assert out["rewrites"] == 1 and len(calls) == 2  # 첫 검사 + 재작성 후 검사


# stream_mode="custom"은 노드를 다른 스레드에서 돌려, 테스트 트랜잭션 안의 데이터를 보지 못한다.
@pytest.mark.django_db(transaction=True)
def test_stage_events_in_custom_stream(user, reading):
    stages = [
        c["step"]
        for c in get_graph().stream(_state(user, reading, "이직해도 될까요?"), stream_mode="custom")
        if c.get("type") == "stage"
    ]
    assert stages == ["route", "saju", "retrieve", "counsel", "verify"]


def test_messages_api_goes_through_graph(auth_client, session):
    resp = auth_client.post(
        f"/api/session/{session.id}/messages",
        data=json.dumps({"message": "고마워요"}),
        content_type="application/json",
    )
    assert resp.status_code == 200
    assert resp.json()["reply"] == SMALLTALK_REPLY
    saved = ConversationMessage.objects.filter(session=session, role="assistant").get()
    assert saved.model == "rule"


def test_mermaid_draws_all_nodes():
    text = mermaid()
    for node in ["router", "saju_analyst", "retriever", "counselor", "verifier", "smalltalk", "guardrail"]:
        assert node in text

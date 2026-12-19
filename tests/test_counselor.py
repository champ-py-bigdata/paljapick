"""M3 1단계: Counselor 카테고리별 프롬프트 + Retriever 연결 (agents.md 11장 3·4단계). LLM은 부르지 않는다."""

import uuid
from datetime import date, time

import pytest

from agents.graph import initial_state, run_consult
from agents.nodes.counselor import (
    FALLBACK_REPLY,
    SUGGESTION_MARKER,
    build_messages,
    counselor,
    drop_bad_citations,
    split_suggestions,
)
from agents.nodes.retriever import retriever
from agents.prompts import load_prompt
from agents.state import Evidence, RouteDecision, SajuFacts, Verdict
from core.categories import CATEGORY_KEYS
from llm.gateway import override_models
from rag.embeddings import HashingEmbedder
from rag.ingest import build_index
from tests.fakes import FakeChat, server_error


def _state(**kw):
    base = {
        "session_category": "MONEY",
        "user_message": "올해 돈 들어올까?",
        "route": RouteDecision(intent="saju_question", categories=["MONEY"]),
        "saju": SajuFacts(
            reading_id=1,
            name="홍길동",
            birth_date="1994-03-15",
            day_master="庚",
            pillars={"year": "甲戌", "month": "丁卯", "day": "庚子", "hour": None},
            strength="신약",
            ten_gods={"편재": 14.3, "정재": 0.0},
            elements={"목": 25.0},
            is_stub=False,
        ),
        "caveats": ["시주 미상"],
        "evidence": [
            Evidence(doc_id="tengod-pyeonjae", title="편재(偏財)", heading="재물 상담에서", text="본문")
        ],
        "history": [{"role": "user", "content": "안녕"}, {"role": "assistant", "content": "반가워"}],
    }
    return {**base, **kw}


# ── 프롬프트 ────────────────────────────────────────────────────────────
@pytest.mark.parametrize("key", sorted(CATEGORY_KEYS))
def test_every_category_has_a_perspective(key):
    assert load_prompt("counselor", key.lower()).render("perspective").startswith("[상담 주제:")


def test_prompt_carries_facts_evidence_and_history_but_not_personal_info():
    system, user, tag = build_messages(_state())
    assert tag.startswith("counselor/_base@v")
    assert "[상담 주제: 금전/재물]" in system and "[상담 주제: 진로" not in system
    assert '"day_master": "庚"' in user and '"strength": "신약"' in user  # 한글·한자 그대로 (ensure_ascii 끔)
    assert "[1] 편재(偏財) · 재물 상담에서: 본문" in user
    assert "시주 미상" in user and "사용자: 안녕" in user and "팔자픽: 반가워" in user
    assert SUGGESTION_MARKER in user
    for private in ("홍길동", "1994-03-15"):
        assert private not in user and private not in system


def test_compound_question_joins_perspectives_in_order():
    route = RouteDecision(intent="saju_question", categories=["CAREER", "MONEY"])
    system, _, _ = build_messages(_state(route=route))
    assert system.index("[상담 주제: 진로/학업]") < system.index("[상담 주제: 금전/재물]")


def test_no_evidence_asks_for_general_interpretation():
    _, user, _ = build_messages(_state(evidence=[]))
    assert "일반적인 해석" in user and "[1]" not in user


def test_rewrite_adds_verifier_reasons():
    _, user, _ = build_messages(
        _state(rewrites=1, verdict=Verdict(passed=False, reasons=["일간을 틀리게 말함"]))
    )
    assert "[다시 쓰기]" in user and "일간을 틀리게 말함" in user


# ── 출력 후처리 ──────────────────────────────────────────────────────────
def test_split_suggestions():
    body, sugg = split_suggestions(f"답변이야 [1]\n{SUGGESTION_MARKER}\n1. 언제가 좋아?\n- 부업은?\n\n")
    assert body == "답변이야 [1]" and sugg == ["언제가 좋아?", "부업은?"]
    assert split_suggestions("마커 없음") == ("마커 없음", [])


def test_drop_bad_citations():
    assert drop_bad_citations("가 [1] 나 [2] 다 [0]", 1) == "가 [1] 나 다"
    assert drop_bad_citations("좋아요 [4].", 1) == "좋아요."  # 앞 공백까지 지운다


def test_counselor_calls_llm_with_system_and_parses():
    main = FakeChat(responses=[f"편재가 있어 [1][3]\n{SUGGESTION_MARKER}\n부업은 어때?"], model_name="gpt-x")
    with override_models(main=main):
        out = counselor(_state())
    assert out["answer"] == "편재가 있어 [1]"
    assert out["suggestions"] == ["부업은 어때?"]
    assert out["answer_model"].startswith("gpt-x counselor/_base@v")
    assert "[상담 주제: 금전/재물]" in main.system_text() and "올해 돈 들어올까?" in main.user_text()


def test_counselor_falls_back_on_llm_error(settings):
    settings.LLM_RETRY_WAIT = 0.0
    with override_models(main=FakeChat(responses=[server_error()])):
        out = counselor(_state())
    assert (out["answer"], out["answer_model"]) == (FALLBACK_REPLY, "fallback")


def test_failed_rewrite_keeps_first_answer(settings):
    """재작성 호출이 실패하면 첫 답변을 그대로 둔다 (Verifier가 이어서 교정). 안내 문구로 덮지 않는다."""
    settings.LLM_RETRY_WAIT = 0.0
    state = _state(rewrites=1, answer="첫 답변", verdict=Verdict(passed=False, reasons=["x"]))
    with override_models(main=FakeChat(responses=[server_error()])):
        assert counselor(state) == {}


# ── Retriever ───────────────────────────────────────────────────────────
@pytest.mark.django_db
def test_retriever_empty_index_gives_no_evidence():
    assert retriever(_state())["evidence"] == []


@pytest.mark.django_db
def test_retriever_uses_index_and_saju_boost(monkeypatch):
    monkeypatch.setenv("RAG_EMBEDDER", "hashing")
    build_index(HashingEmbedder(), include_unreviewed=True)
    state = _state(user_message="내 사주에는 재성이 하나도 없대. 돈을 못 모으는 팔자야?")
    ev = retriever(state)["evidence"]
    assert 1 <= len(ev) <= 5
    assert {"tengod-pyeonjae", "tengod-jeongjae", "guide-money"} & {e.doc_id for e in ev}
    assert all(e.heading and e.text for e in ev)


@pytest.mark.django_db
def test_messages_api_returns_evidence_and_suggestions(monkeypatch, make_user, client):
    from core.models import Category, ConversationSession, SajuReading

    monkeypatch.setenv("RAG_EMBEDDER", "hashing")
    build_index(HashingEmbedder(), include_unreviewed=True)
    user = make_user("kim")
    reading = SajuReading.objects.create(
        user=user, calendar_type="SOLAR", birth_date_input=date(1994, 3, 15), birth_time_input=time(14, 20)
    )
    session = ConversationSession.objects.create(
        id=str(uuid.uuid4()), user=user, reading=reading, category=Category.objects.get(key="MONEY")
    )
    client.force_login(user)
    with override_models(main=FakeChat(responses=[f"답 [1]\n{SUGGESTION_MARKER}\n다음 질문"])):
        resp = client.post(
            f"/api/session/{session.id}/messages",
            {"message": "재성이 없으면 돈을 못 모아?"},
            content_type="application/json",
        )
    data = resp.json()
    assert resp.status_code == 200 and data["reply"] == "답 [1]"
    assert data["suggestions"] == ["다음 질문"]
    assert data["evidence"][0]["n"] == 1 and data["evidence"][0]["title"]


@pytest.mark.django_db
def test_concept_question_goes_through_retriever_to_counselor(monkeypatch, make_user):
    monkeypatch.setenv("RAG_EMBEDDER", "hashing")
    build_index(HashingEmbedder(), include_unreviewed=True)
    user = make_user("lee")
    state = initial_state(
        session_id="s",
        user_id=user.id,
        reading_id=None,
        session_category="SELF",
        user_message="편인이 뭐야?",
        history=[],
    )
    out = run_consult(state)
    assert out["route"].intent == "concept_question"
    assert out["evidence"] and out["evidence"][0].doc_id == "tengod-pyeonin"
    assert out["answer"]  # CONSULT_MOCK 고정 답변


# ── 규칙 검색어 · 실제 문서로 본 세 질문 (2026-12-20) ───────────────────────
def test_rule_query_adds_category_and_heavy_groups():
    from agents.nodes.retriever import _rule_query

    state = _state(
        user_message="돈 관리 어떻게 해야 할까",
        saju=SajuFacts(
            reading_id=1,
            name="x",
            birth_date="2006-07-02",
            day_master="壬",
            pillars={},
            strength="신약",
            ten_gods={"편재": 28.6, "정재": 28.6, "편관": 28.6, "식신": 14.3},
            elements={},
            is_stub=False,
        ),
    )
    assert _rule_query(state, "MONEY") == "돈 관리 어떻게 해야 할까 금전 재물 재성 많음"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "category, message, want, banned",
    [
        ("SELF", "나는 어떤 사람이야?", "guide-self", "guide-love"),
        ("FUTURE", "올해 운세 어때?", "guide-future", "compat-overview"),
        ("MONEY", "돈 관리 어떻게 해야 할까", "guide-money", "guide-mind"),
    ],
)
def test_retriever_vague_questions_stay_in_category(monkeypatch, category, message, want, banned):
    monkeypatch.setenv("RAG_EMBEDDER", "hashing")
    build_index(HashingEmbedder())
    state = _state(
        session_category=category,
        user_message=message,
        route=RouteDecision(intent="saju_question", categories=[category]),
        saju=SajuFacts(
            reading_id=1,
            name="x",
            birth_date="2006-07-02",
            day_master="壬",
            pillars={},
            strength="신약",
            ten_gods={"편재": 28.6, "정재": 28.6, "편관": 28.6, "식신": 14.3},
            elements={"화": 52.0, "토": 21.0, "목": 13.0, "수": 11.0, "금": 3.0},
            is_stub=False,
        ),
    )
    docs = [e.doc_id for e in retriever(state)["evidence"]]
    assert want in docs and banned not in docs
    if category == "MONEY":
        assert any(e.heading == "재성이 많을 때" for e in retriever(state)["evidence"])

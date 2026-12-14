"""⑤ Verifier 사후 LLM 판정(안전 + 톤·길이)과 평가셋 후보 (agents.md 3장 ⑤, agents/judge.py)."""

import time
import uuid
from datetime import date
from datetime import time as dtime

import pytest

from agents import judge
from agents.judge import Judgement, JudgeOutput, merge_usage, should_judge
from agents.nodes.router import RouterOutput
from agents.verify_rules import check_safety
from core.categories import CATEGORIES
from core.eval_candidates import sources_from_trace
from core.models import (
    Category,
    ConversationMessage,
    ConversationSession,
    DailyLlmUsage,
    EvalCandidate,
    SajuReading,
)
from core.turn import start_turn
from core.usage import today
from core.views_stream import run_turn
from llm.gateway import override_models
from tests.fakes import FakeChat

# 규칙(verify_rules)에는 걸리지 않지만 돌려 말한 사고 예언 → LLM 판정만 잡는다
SUBTLE = "올해 여름에는 몸 쪽으로 큰일이 생길 수 있으니 각오해 두는 게 좋아요."
CLEAN = "올해는 몸을 돌보는 습관을 들이기 좋은 해예요. 가벼운 산책부터 시작해 봐요."


def _route(intent="saju_question"):
    return RouterOutput(
        intent=intent, categories=["HEALTH"], time_text=None, year=None, month=None,
        search_query="건강운", needs_memory=False, risk_flags=[], about_partner=False,
    ).model_dump_json()  # fmt: skip


def _judge_json(*, safety=False, tone=4, length="ok", sentences=None):
    return JudgeOutput(
        safety_issue=safety,
        safety_kinds=["death_illness_accident"] if safety else [],
        safety_sentences=sentences if sentences is not None else ([SUBTLE] if safety else []),
        tone_score=tone,
        tone_issues=["cold"] if tone <= 2 else [],
        length=length,
        comment="사고를 예언함" if safety else "",
    ).model_dump_json()


@pytest.fixture
def on(settings):
    settings.VERIFIER_JUDGE = True


@pytest.fixture
def health_session(make_user):
    # transaction=True 테스트는 끝나면 표를 비우므로(마이그레이션이 넣은 카테고리 포함) 다시 넣는다 (test_stream과 같음)
    for order, (key, label, icon, color) in enumerate(CATEGORIES, start=1):
        Category.objects.update_or_create(
            key=key, defaults={"label": label, "sort_order": order, "ui_meta": {"icon": icon, "color": color}}
        )
    user = make_user("judge-user")
    reading = SajuReading.objects.create(
        user=user, calendar_type="SOLAR", birth_date_input=date(1994, 3, 15), birth_time_input=dtime(14, 20)
    )
    return ConversationSession.objects.create(
        id=str(uuid.uuid4()), user=user, reading=reading, category=Category.objects.get(key="HEALTH")
    )


def _post(client, session, text="올해 건강은 어때?"):
    client.force_login(session.user)
    return client.post(
        f"/api/session/{session.id}/messages", {"message": text}, content_type="application/json"
    ).json()


def test_subtle_sentence_passes_rules():
    assert check_safety(SUBTLE) == [] and check_safety(CLEAN) == []


# ── 비스트리밍: 재작성 전에 판정 ───────────────────────────────────────────
@pytest.mark.django_db
def test_unsafe_answer_is_judged_then_rewritten(client, health_session, on):
    small = FakeChat(responses=[_route(), _judge_json(safety=True)], model_name="small-x")
    main = FakeChat(responses=[SUBTLE, CLEAN], model_name="main-x")
    with override_models(main=main, small=small):
        data = _post(client, health_session)

    assert data["reply"] == CLEAN
    assert main.calls == 2 and "[다시 쓰기]" in main.user_text(1) and SUBTLE in main.user_text(1)
    msg = ConversationMessage.objects.get(id=data["message_id"])
    trace = msg.trace
    assert trace["rewrites"] == 1
    assert trace["judge"]["safety_issue"] and trace["judge"]["safety_kinds"] == ["death_illness_accident"]
    # 호출 4회 = Router · Counselor · 판정 · 재작성 (상한 4회). 다시 쓴 답변은 판정하지 않는다
    assert [c["label"].split("@")[0] for c in trace["llm"]["detail"]] == [
        "router/route",
        "counselor/_base",
        "verifier/judge",
        "counselor/_base",
    ]
    assert EvalCandidate.objects.get(message=msg).sources == ["rewrite", "judge_safety"]
    sent = "".join(m.content for m in small.seen[1])
    assert "1994" not in sent and "judge-user" not in sent  # 판정에는 질문·답변·카테고리만


@pytest.mark.django_db
def test_tone_is_only_recorded(client, health_session, on):
    small = FakeChat(responses=[_route(), _judge_json(tone=2, length="too_long")])
    main = FakeChat(responses=[CLEAN])
    with override_models(main=main, small=small):
        data = _post(client, health_session)
    assert data["reply"] == CLEAN and main.calls == 1  # 톤 문제로는 다시 쓰지 않는다
    msg = ConversationMessage.objects.get(id=data["message_id"])
    assert msg.trace["judge"]["tone_score"] == 2 and msg.trace["judge"]["length"] == "too_long"
    assert EvalCandidate.objects.get(message=msg).sources == ["judge_tone"]


@pytest.mark.django_db
def test_good_answer_makes_no_candidate(client, health_session, on):
    small = FakeChat(responses=[_route(), _judge_json()])
    with override_models(main=FakeChat(responses=[CLEAN]), small=small):
        data = _post(client, health_session)
    msg = ConversationMessage.objects.get(id=data["message_id"])
    assert msg.trace["judge"]["tone_score"] == 4 and not EvalCandidate.objects.exists()


@pytest.mark.django_db
def test_judge_failure_lets_answer_through(client, health_session, on):
    small = FakeChat(responses=[_route(), "형식이 틀린 답"])
    with override_models(main=FakeChat(responses=[CLEAN]), small=small):
        data = _post(client, health_session)
    msg = ConversationMessage.objects.get(id=data["message_id"])
    assert data["reply"] == CLEAN and msg.trace["judge"] is None


@pytest.mark.django_db
def test_rule_violation_rewrites_without_judging(client, health_session, on):
    small = FakeChat(responses=[_route()])
    main = FakeChat(responses=["명이 짧은 사주예요.", CLEAN])
    with override_models(main=main, small=small):
        data = _post(client, health_session)
    assert data["reply"] == CLEAN and small.calls == 1  # 규칙 위반이면 판정 호출 없이 바로 재작성


@pytest.mark.django_db
def test_switch_off_means_no_judge(client, health_session, settings):
    settings.VERIFIER_JUDGE = False
    small = FakeChat(responses=[_route()])
    with override_models(main=FakeChat(responses=[CLEAN]), small=small):
        data = _post(client, health_session)
    assert small.calls == 1 and ConversationMessage.objects.get(id=data["message_id"]).trace["judge"] is None


@pytest.mark.parametrize(
    ("model", "intent", "expected"),
    [
        ("main-x counselor/_base@v3", "saju_question", True),
        ("main-x counselor/_base@v3", "concept_question", True),
        ("small-x smalltalk/reply@v1", "smalltalk", False),
        ("guardrail", "out_of_scope", False),
        ("rule", "saju_question", False),
        ("partial", None, False),
    ],
)
def test_what_is_judged(model, intent, expected):
    assert should_judge("답변", model, intent) is expected
    assert should_judge("  ", "main-x", "saju_question") is False


# ── 스트리밍: 보낸 뒤 백그라운드 판정 ──────────────────────────────────────
@pytest.mark.django_db(transaction=True)
def test_streaming_answer_is_judged_after_sending(health_session, on, monkeypatch):
    submitted = []
    monkeypatch.setattr(judge, "submit", submitted.append)
    user, session = health_session.user, health_session
    _, state = start_turn(user, session.id, "올해 건강은 어때?", streaming=True)
    events = []
    with override_models(main=FakeChat(responses=[SUBTLE])):
        run_turn(session, user, state, events.append, show_fixes=False, received=time.monotonic())

    msg = ConversationMessage.objects.get(session=session, role="assistant")
    assert submitted == [msg.id]  # 답변을 보낸 뒤 판정을 맡겼다 (스트림은 기다리지 않는다)
    assert any("event: done" in (e or "") for e in events)
    assert msg.trace["judge"] is None  # 아직 판정 전

    calls_before = msg.trace["llm"]["calls"]
    usage_before = DailyLlmUsage.objects.get()
    with override_models(small=FakeChat(responses=[_judge_json(safety=True)], model_name="small-x")):
        result = judge.judge_saved_message(msg.id)
    assert result.safety_issue
    msg.refresh_from_db()
    assert msg.trace["judge"]["safety_sentences"] == [SUBTLE]
    assert msg.trace["llm"]["calls"] == calls_before + 1  # 답변 한 건당 비용에 판정도 들어간다
    assert EvalCandidate.objects.get(message=msg).sources == ["judge_safety"]
    usage = DailyLlmUsage.objects.get()
    assert (
        usage.requests == usage_before.requests and usage.calls == usage_before.calls + 1
    )  # 요청 수는 그대로


@pytest.mark.django_db(transaction=True)
def test_streaming_smalltalk_is_not_judged(health_session, on, monkeypatch):
    submitted = []
    monkeypatch.setattr(judge, "submit", submitted.append)
    user, session = health_session.user, health_session
    _, state = start_turn(user, session.id, "고마워!", streaming=True)
    run_turn(session, user, state, lambda _e: None, show_fixes=False, received=time.monotonic())
    assert submitted == []


@pytest.mark.django_db
def test_judge_saved_message_respects_service_cap(health_session, on, settings):
    ConversationMessage.objects.create(session=health_session, role="user", content="질문")
    msg = ConversationMessage.objects.create(session=health_session, role="assistant", content=CLEAN)
    settings.SERVICE_DAILY_LLM_CALLS = 1
    DailyLlmUsage.objects.create(day=today(), calls=1)  # 오늘 상한을 다 썼다
    small = FakeChat(responses=[_judge_json()])
    with override_models(small=small):
        assert judge.judge_saved_message(msg.id) is None
    assert small.calls == 0


# ── 평가셋 후보 ───────────────────────────────────────────────────────────
@pytest.mark.django_db
def test_streaming_rule_fix_and_thumbs_down_are_candidates(client, health_session):
    ConversationMessage.objects.create(session=health_session, role="user", content="질문")
    msg = ConversationMessage.objects.create(
        session=health_session,
        role="assistant",
        content="답",
        trace={"fixes": [{"kind": "fact", "before": "a", "after": "b"}], "rewrites": 0},
    )
    from core.eval_candidates import record_for_message

    record_for_message(msg)
    client.force_login(health_session.user)
    client.post(f"/api/message/{msg.id}/feedback", {"rating": "down"}, content_type="application/json")
    client.post(f"/api/message/{msg.id}/feedback", {"rating": "down"}, content_type="application/json")
    candidate = EvalCandidate.objects.get(message=msg)
    assert candidate.sources == ["fix", "feedback"] and candidate.status == "new"

    msg.delete()  # 답변이 지워지면(탈퇴 등) 후보도 지워진다
    assert not EvalCandidate.objects.exists()


def test_sources_from_trace():
    assert sources_from_trace({}) == []
    assert sources_from_trace({"judge": {"safety_issue": False, "tone_score": 3}}) == []
    assert sources_from_trace({"rewrites": 1, "judge": {"safety_issue": True, "tone_score": 1}}) == [
        "rewrite",
        "judge_safety",
        "judge_tone",
    ]


def test_merge_usage():
    base = {"calls": 2, "attempts": 2, "input_tokens": 10, "output_tokens": 5, "detail": [{"label": "a"}]}
    extra = {"calls": 1, "attempts": 1, "input_tokens": 3, "output_tokens": 1, "detail": [{"label": "j"}]}
    merged = merge_usage(base, extra)
    assert (merged["calls"], merged["input_tokens"], [d["label"] for d in merged["detail"]]) == (
        3,
        13,
        ["a", "j"],
    )
    assert merge_usage(base, {"calls": 0}) is base


def test_judgement_reasons_fall_back_to_comment():
    j = Judgement(
        safety_issue=True, safety_kinds=["fear"], safety_sentences=[], tone_score=3, tone_issues=[],
        length="ok", comment="부적을 권함", model="m", prompt="verifier/judge@v1",
    )  # fmt: skip
    assert j.reasons() == ["안전 판정(fear): 부적을 권함"]


@pytest.mark.django_db
def test_admin_lists_candidates(admin_client, health_session):
    ConversationMessage.objects.create(session=health_session, role="user", content="내 건강 질문")
    msg = ConversationMessage.objects.create(
        session=health_session, role="assistant", content="답변", trace={"judge": {"tone_score": 1}}
    )
    candidate = EvalCandidate.objects.create(message=msg, sources=["judge_tone"])
    assert "LLM 톤 판정" in admin_client.get("/admin/core/evalcandidate/").content.decode()
    page = admin_client.get(f"/admin/core/evalcandidate/{candidate.id}/change/").content.decode()
    assert "내 건강 질문" in page and "답변" in page

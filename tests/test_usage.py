"""서비스 하루 LLM 상한과 사용량·비용 기록 (core/usage.py, platform.md 4장)."""

import json
from decimal import Decimal
from io import StringIO

import pytest
from django.core.management import call_command

from core.models import ConversationMessage, DailyLlmUsage
from core.usage import price_for, record_usage, service_cap_reached, today, usage_cost
from llm.gateway import override_models
from tests.fakes import FakeChat

pytestmark = pytest.mark.django_db


def post_json(client, url, data):
    return client.post(url, data=json.dumps(data), content_type="application/json")


def usage(*attempts, calls=1):
    """게이트웨이 `Budget.usage()`와 같은 모양."""
    return {
        "calls": calls,
        "attempts": len(attempts),
        "input_tokens": sum(a.get("input_tokens") or 0 for a in attempts),
        "output_tokens": sum(a.get("output_tokens") or 0 for a in attempts),
        "detail": [{"label": "t", "tier": "main", "model": None, "attempts": list(attempts)}],
    }


def test_price_uses_longest_prefix_and_ignores_provider():
    assert price_for("openai:gpt-4o-mini") == (Decimal("0.15"), Decimal("0.6"))
    assert price_for("gpt-4o-mini-2024-07-18") == (Decimal("0.15"), Decimal("0.6"))
    assert price_for("gpt-4o-2024-08-06") == (Decimal("2.5"), Decimal("10.0"))
    assert price_for("unknown-model") is None


def test_usage_cost_counts_every_attempt_and_lists_unknown_models():
    u = usage(
        {"model": "gpt-4o-mini", "ok": False, "error": "RateLimitError"},  # 토큰 없는 실패 시도는 0
        {"model": "gpt-4o-mini", "ok": True, "input_tokens": 1_000_000, "output_tokens": 0},
        {"model": "mystery", "ok": True, "input_tokens": 10, "output_tokens": 10},
    )
    cost, unknown = usage_cost(u)
    assert cost == Decimal("0.15")
    assert unknown == ["mystery"]


def test_record_usage_accumulates_per_day():
    a = {"model": "gpt-4o-mini", "ok": True, "input_tokens": 2000, "output_tokens": 500}
    record_usage(usage(a, a, calls=2))
    record_usage(usage(a))
    record_usage(None)  # LLM 없이 답한 요청도 요청 수에는 들어간다
    row = DailyLlmUsage.objects.get(day=today())
    assert (row.requests, row.calls, row.input_tokens, row.output_tokens) == (3, 3, 6000, 1500)
    assert row.cost_usd == Decimal("0.001800")  # 6000×0.15/1M + 1500×0.6/1M


def test_service_cap(settings):
    settings.SERVICE_DAILY_LLM_CALLS = 2
    assert not service_cap_reached()
    record_usage(usage({"model": "gpt-4o-mini", "ok": True}, {"model": "gpt-4o-mini", "ok": True}))
    assert service_cap_reached()
    settings.SERVICE_DAILY_LLM_CALLS = 0  # 0이면 끈다
    assert not service_cap_reached()


def test_message_api_stops_at_service_cap(auth_client, session, settings):
    settings.SERVICE_DAILY_LLM_CALLS = 1
    DailyLlmUsage.objects.create(day=today(), calls=1)
    resp = post_json(auth_client, f"/api/session/{session.id}/messages", {"message": "올해 연애운은?"})
    assert resp.status_code == 429
    assert resp.json()["error"] == "service_limit"
    assert not ConversationMessage.objects.exists()  # 질문도 저장하지 않는다
    resp = post_json(auth_client, "/api/consult", {"question": "안녕"})
    assert resp.status_code == 429


def test_message_api_records_real_llm_calls(auth_client, session):
    """그래프가 부른 LLM 호출(가짜 모델)이 하루 기록과 답변 trace에 같이 남는다."""
    main = FakeChat(responses=["올해는 차분히 마음을 살피는 해예요."] * 4)
    with override_models(main=main):
        resp = post_json(auth_client, f"/api/session/{session.id}/messages", {"message": "올해 연애운은?"})
    assert resp.status_code == 200
    row = DailyLlmUsage.objects.get(day=today())
    assert row.requests == 1
    reply = ConversationMessage.objects.get(role="assistant")
    assert row.calls == reply.trace["llm"]["attempts"] >= 1


def test_summary_records_usage(auth_client, session):
    ConversationMessage.objects.create(session=session, role="user", content="고민이 있어")
    out = {
        "concern": "고민",
        "points": [],
        "timing": [],
        "actions": [],
    }  # 리포트는 소형 모델 구조화 출력 (F6)
    with override_models(small=FakeChat(responses=[json.dumps(out, ensure_ascii=False)])):
        resp = post_json(auth_client, "/api/consult", {"session_id": session.id, "summarize": True})
    assert resp.status_code == 200
    assert DailyLlmUsage.objects.get(day=today()).calls == 1


def test_llm_usage_report(session):
    a = {"model": "gpt-4o-mini", "ok": True, "input_tokens": 4000, "output_tokens": 600}
    u = usage(a, a, calls=2)
    record_usage(u)
    ConversationMessage.objects.create(
        session=session, role="assistant", content="답", trace={"route": {"intent": "consult"}, "llm": u}
    )
    out = StringIO()
    call_command("llm_usage", "--days", "1", "--monthly-messages", "1000", stdout=out)
    text = out.getvalue()
    assert "LLM     2" in text
    assert "consult" in text
    assert "월 예상 비용: $0.0019 × 1,000건 ≈ $1.9200" in text


def test_llm_usage_reports_streaming_times(session):
    for first, total, cut in [(800, 5000, None), (2500, 9000, None), (4100, 20000, "deadline")]:
        ConversationMessage.objects.create(
            session=session,
            role="assistant",
            content="답",
            trace={"timing": {"first_sentence_ms": first, "total_ms": total}, "stream": {"cut": cut}},
        )
    out = StringIO()
    call_command("llm_usage", "--days", "1", stdout=out)
    text = out.getvalue()
    assert "3건  첫 문장 중앙값 2.50초" in text and "3초 이내 67%" in text
    assert "끊긴 답변 1건" in text


def test_llm_usage_reports_judgements(session):
    from core.models import EvalCandidate

    for safety, tone, length in [(True, 3, "ok"), (False, 2, "too_long"), (False, 5, "ok")]:
        msg = ConversationMessage.objects.create(
            session=session,
            role="assistant",
            content="답",
            trace={
                "judge": {
                    "safety_issue": safety,
                    "safety_kinds": ["doom"] if safety else [],
                    "tone_score": tone,
                    "length": length,
                }
            },
        )
    EvalCandidate.objects.create(message=msg, sources=["judge_tone"])
    out = StringIO()
    call_command("llm_usage", "--days", "1", stdout=out)
    text = out.getvalue()
    assert "3건  안전 문제 1건 (33.3%) — doom 1" in text
    assert "톤 평균 3.33/5 · 2점 이하 1건  길이 ok 2, too_long 1" in text
    assert "평가셋 후보 (검토 전) 1건" in text

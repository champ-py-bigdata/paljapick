"""F6 상담 리포트 — 고민 · 핵심과 근거 · 시기 · 실천 과제 (agents/report.py, features.md F6 고도화)."""

import json

import pytest
from allauth.account.models import EmailAddress
from django.core import mail
from django.utils import timezone

from agents import report
from core.models import ConversationMessage
from llm.gateway import override_models
from tests.fakes import FakeChat

pytestmark = pytest.mark.django_db

CARDS = {
    "saju": [
        {"label": "일간 戊土", "desc": "나 · 믿음직한 산"},
        {"label": "2027 세운 丁未", "desc": "정인 · 배움과 보살핌"},
    ],
    "knowledge": [{"n": 1, "doc_id": "d", "title": "정인", "heading": "뜻", "summary": "배우고 돌보는 기운"}],
}
LLM_OUT = {
    "concern": "이직 시기를 언제로 잡을지 고민",
    "points": [
        {"text": "올해는 준비하고 내년에 움직이는 흐름", "basis": [2, 3, 2, 9]},
        {"text": "큰 병에 걸릴 운이다", "basis": [1]},
    ],
    "timing": [{"when": "2027년 상반기", "advice": "이력서를 정리하고 면접을 보기"}],
    "actions": ["관심 회사 세 곳 적어 보기", "이력서 첫 줄 고쳐 쓰기"],
}


def _talk(session):
    ConversationMessage.objects.create(session=session, role="user", content="이직을 언제 하면 좋을까?")
    ConversationMessage.objects.create(
        session=session, role="assistant", content="내년 상반기가 좋아 보여요 [1].", cards=CARDS
    )


def _summarize(client, sid):
    return client.post(
        "/api/consult", json.dumps({"session_id": sid, "summarize": True}), content_type="application/json"
    )


def test_evidence_dedupes_and_orders_saju_first():
    ev = report.evidence_from([CARDS, CARDS, None])
    assert [e["label"] for e in ev] == ["일간 戊土", "2027 세운 丁未", "정인 · 뜻"]
    assert ev[2] == {"kind": "knowledge", "label": "정인 · 뜻", "desc": "배우고 돌보는 기운"}


def test_clean_keeps_known_basis_and_drops_unsafe_items():
    ev = report.evidence_from([CARDS])
    data = report.clean(report.ReportOutput.model_validate(LLM_OUT), ev)
    assert data["concern"] == LLM_OUT["concern"]
    # 없는 번호(9)는 버리고, 같은 번호는 한 번, 근거 문구는 저장된 카드 그대로
    assert [b["label"] for b in data["points"][0]["basis"]] == ["2027 세운 丁未", "정인 · 뜻"]
    assert len(data["points"]) == 1  # 질병 예언은 고칠 수 없어 뺀다
    assert data["timing"] == LLM_OUT["timing"] and data["actions"] == LLM_OUT["actions"]


def test_markdown_has_four_sections_and_skips_empty():
    ev = report.evidence_from([CARDS])
    text = report.to_markdown(report.clean(report.ReportOutput.model_validate(LLM_OUT), ev))
    for head in ("## 고민", "## 사주에서 본 핵심", "## 시기별 조언", "## 이번 주 실천 과제"):
        assert head in text
    assert "  - 근거: 2027 세운 丁未 — 정인 · 배움과 보살핌" in text
    assert "1. 관심 회사 세 곳 적어 보기" in text
    assert (
        report.to_markdown({"concern": "고민", "points": [], "timing": [], "actions": []}) == "## 고민\n고민"
    )


def test_summarize_saves_report_with_llm(auth_client, session):
    _talk(session)
    chat = FakeChat(responses=[json.dumps(LLM_OUT, ensure_ascii=False)])
    with override_models(small=chat):
        resp = _summarize(auth_client, session.id)
    assert resp.status_code == 200
    prompt = chat.seen[0][-1].content
    assert "1. 일간 戊土 — 나 · 믿음직한 산" in prompt and "이직을 언제 하면 좋을까?" in prompt
    session.refresh_from_db()
    assert session.report["concern"] == LLM_OUT["concern"]
    assert session.summary == resp.json()["summary"] and session.summary.startswith("## 고민")

    html = auth_client.get(f"/my-sessions/{session.id}/summary").content.decode()
    for part in (
        "고민",
        "사주에서 본 핵심",
        "시기별 조언",
        "이번 주 실천 과제",
        "2027년 상반기",
        "지식 근거",
    ):
        assert part in html
    assert 'id="summary-plain"' in html and "data-summary-print" in html


def test_summarize_without_llm_uses_rule_report(auth_client, session):
    _talk(session)
    resp = _summarize(auth_client, session.id)
    assert resp.status_code == 200 and resp.json()["model"] == "mock"
    session.refresh_from_db()
    assert session.report["concern"] == "이직을 언제 하면 좋을까?"
    assert [p["text"] for p in session.report["points"]] == ["나 · 믿음직한 산", "정인 · 배움과 보살핌"]
    assert session.report["actions"] == []


def test_summarize_llm_failure_keeps_old_summary(auth_client, session):
    _talk(session)
    session.summary, session.summary_updated_at = "- 예전 요약", timezone.now()
    session.save()
    with override_models(small=FakeChat(responses=["이건 JSON이 아님"])):
        resp = _summarize(auth_client, session.id)
    assert resp.status_code == 503
    session.refresh_from_db()
    assert session.summary == "- 예전 요약" and session.report == {}


def test_old_text_summary_still_shows(auth_client, session):
    session.summary, session.summary_updated_at = "- 이직 고민", timezone.now()
    session.save()
    html = auth_client.get(f"/my-sessions/{session.id}/summary").content.decode()
    assert "prose summary__text" in html and 'id="summary-plain"' not in html


def test_report_email_uses_same_structure(auth_client, session, user):
    EmailAddress.objects.create(user=user, email=user.email, primary=True, verified=True)
    _talk(session)
    with override_models(small=FakeChat(responses=[json.dumps(LLM_OUT, ensure_ascii=False)])):
        _summarize(auth_client, session.id)
    auth_client.post(f"/my-sessions/{session.id}/summary/email")
    assert len(mail.outbox) == 1
    msg = mail.outbox[0]
    assert msg.subject == "[팔자픽] 상담 리포트"
    assert "## 사주에서 본 핵심" in msg.body and "## 이번 주 실천 과제" in msg.body

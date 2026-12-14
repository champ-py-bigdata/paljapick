"""상담 요약 (F6) — 상담 기록에서 상담마다 만들고 다시 본다. 메일은 확인된 이메일로만, 저장된 요약만 보낸다."""

import json
from datetime import timedelta

import pytest
from allauth.account.models import EmailAddress
from django.core import mail
from django.utils import timezone

from core.models import ConversationMessage

pytestmark = pytest.mark.django_db


def _summarize(client, sid):
    return client.post(
        "/api/consult", json.dumps({"session_id": sid, "summarize": True}), content_type="application/json"
    )


def _verify(user):
    EmailAddress.objects.create(user=user, email=user.email, primary=True, verified=True)


def test_summary_page_is_owner_only(client, make_user, session):
    client.force_login(make_user("mallory"))
    assert client.get(f"/my-sessions/{session.id}/summary").status_code == 404
    assert client.post(f"/my-sessions/{session.id}/summary/email").status_code == 404


def test_summary_page_without_messages(auth_client, session):
    html = auth_client.get(f"/my-sessions/{session.id}/summary").content.decode()
    assert "이 상담에는 아직 대화가 없어요" in html
    assert "data-summary-make" not in html  # 요약할 대화가 없으면 버튼도 없다


def test_summary_is_saved_and_shown(auth_client, session):
    ConversationMessage.objects.create(session=session, role="user", content="이직 고민이 있어")
    html = auth_client.get(f"/my-sessions/{session.id}/summary").content.decode()
    assert "요약 만들기" in html

    resp = _summarize(auth_client, session.id)
    assert resp.status_code == 200
    session.refresh_from_db()
    assert session.summary and session.summary == resp.json()["summary"]
    assert session.summary_updated_at

    html = auth_client.get(f"/my-sessions/{session.id}/summary").content.decode()
    assert "다시 만들기" in html and "data-summary-text" in html
    assert "지난 요약" not in html


def test_summary_marks_stale_after_new_messages(auth_client, session):
    session.summary = "- 이직 고민"
    session.summary_updated_at = timezone.now() - timedelta(minutes=5)
    session.save()
    ConversationMessage.objects.create(session=session, role="user", content="하나 더 물어볼게")
    html = auth_client.get(f"/my-sessions/{session.id}/summary").content.decode()
    assert "지난 요약" in html


def test_summary_markdown_is_safe(auth_client, session):
    session.summary = "- <script>alert(1)</script> [링크](https://evil.example) ![x](https://t.example/p.png)"
    session.summary_updated_at = timezone.now()
    session.save()
    html = auth_client.get(f"/my-sessions/{session.id}/summary").content.decode()
    assert "<script>alert(1)</script>" not in html
    assert 'href="https://evil.example"' not in html and "<img" not in html


def test_summary_email_needs_verified_address(auth_client, session):
    session.summary = "- 이직 고민"
    session.summary_updated_at = timezone.now()
    session.save()
    html = auth_client.get(f"/my-sessions/{session.id}/summary").content.decode()
    assert "이메일로 받기" not in html and "이메일을 확인해 주세요" in html

    auth_client.post(f"/my-sessions/{session.id}/summary/email")
    assert len(mail.outbox) == 0


def test_summary_email_sends_stored_summary_once(auth_client, user, session):
    _verify(user)
    auth_client.post(f"/my-sessions/{session.id}/summary/email")
    assert len(mail.outbox) == 0  # 요약을 만들기 전에는 보낼 것이 없다

    session.summary = "- 이직 고민\n한 줄 정리: 준비하고 움직이기"
    session.summary_updated_at = timezone.now()
    session.save()
    resp = auth_client.post(f"/my-sessions/{session.id}/summary/email", {"summary": "다른 글"})
    assert resp.status_code == 302
    assert len(mail.outbox) == 1
    sent = mail.outbox[0]
    assert sent.to == [user.email]
    assert (
        "한 줄 정리: 준비하고 움직이기" in sent.body and "다른 글" not in sent.body
    )  # 화면이 보낸 글은 무시

    auth_client.post(f"/my-sessions/{session.id}/summary/email")
    assert len(mail.outbox) == 1  # 10분 안에는 다시 보내지 않는다


def test_my_sessions_links_to_summary(auth_client, session):
    html = auth_client.get("/my-sessions").content.decode()
    assert f'href="/my-sessions/{session.id}/summary"' in html


def test_home_names_saju_basis_when_logged_in(client, auth_client, reading):
    """design v6 홈: 로그인 뒤 "내 사주(乙木 · 己未 대운)를 근거로 답해 드려요." (성별이 없으면 대운 없이 일간만)"""
    import re

    html = auth_client.get("/").content.decode()
    assert re.search(
        r"내 사주\([甲乙丙丁戊己庚辛壬癸][木火土金水]( · \S+ 대운)?\)를 근거로 답해 드려요", html
    )
    client.logout()
    assert "주제를 고르고 질문을 적으면" in client.get("/").content.decode()


def test_nav_consult_points_home_and_is_current_there(auth_client, session):
    html = auth_client.get("/").content.decode()
    assert 'href="/" aria-current="page">상담하기' in html
    html = auth_client.get(f"/chat/{session.id}/").content.decode()
    assert 'href="/" aria-current="page">상담하기' in html
    html = auth_client.get(f"/my-sessions/{session.id}/summary").content.decode()
    assert 'href="/my-sessions" aria-current="page"' in html


def test_trial_summary_page_keeps_trial_bar(client):
    import uuid

    from core.models import Category, ConversationSession
    from core.saju import self_reading
    from core.trial import SAMPLES, create_trial

    user = create_trial(SAMPLES[0].key, "10.0.0.9")
    client.force_login(user)
    s = ConversationSession.objects.create(
        id=str(uuid.uuid4()), user=user, category=Category.objects.get(key="LOVE"), reading=self_reading(user)
    )
    s.summary, s.summary_updated_at = "- 고민", timezone.now()
    s.save()
    html = client.get(f"/my-sessions/{s.id}/summary").content.decode()
    assert "체험 계정은 이메일로 받을 수 없어요" in html
    assert "일에 기록이 모두 지워져요" in html  # 위 체험 띠의 날짜가 화면 값에 가려지지 않는다


def test_summary_ignores_partner_notices(auth_client, session):
    """F8 함께 보기 알림은 대화가 아니다 — 개수에도 '지난 요약' 판단에도 넣지 않는다."""
    session.summary = "- 이직 고민"
    session.summary_updated_at = timezone.now() - timedelta(minutes=5)
    session.save()
    ConversationMessage.objects.create(
        session=session, role="system", content="지민님과 함께 보기 시작했어요."
    )
    html = auth_client.get(f"/my-sessions/{session.id}/summary").content.decode()
    assert "지난 요약" not in html
    assert "메시지 0개" in html

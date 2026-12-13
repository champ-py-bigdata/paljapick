import json

import pytest
from django.test import Client

from core.models import Category, ConversationMessage, ConversationSession

pytestmark = pytest.mark.django_db


def post_json(client, url, data):
    return client.post(url, data=json.dumps(data), content_type="application/json")


def test_categories_seeded():
    keys = set(Category.objects.values_list("key", flat=True))
    assert keys == {"LOVE", "MONEY", "CAREER", "HEALTH", "SELF", "MIND", "FUTURE", "DECIDE", "READING"}


def test_healthz(client):
    assert client.get("/healthz").json() == {"ok": True}


def test_post_without_csrf_token_is_rejected(user, reading):
    """S1: csrf_exempt를 제거했으므로 토큰 없는 POST는 403이다."""
    c = Client(enforce_csrf_checks=True)
    c.force_login(user)
    resp = post_json(c, "/api/session", {"category_key": "LOVE"})
    assert resp.status_code == 403


def test_create_session_requires_reading(auth_client):
    """S8: 사주가 없으면 가짜 사주를 만들지 않고 등록 화면으로 안내한다."""
    resp = post_json(auth_client, "/api/session", {"category_key": "LOVE"})
    assert resp.status_code == 409
    assert resp.json()["redirect"] == "/reading/new"


def test_create_session_accepts_legacy_key(auth_client, reading):
    resp = post_json(auth_client, "/api/session", {"category_key": "STUDY"})
    assert resp.status_code == 200
    sess = ConversationSession.objects.get(id=resp.json()["session_id"])
    assert sess.category.key == "CAREER"


def test_send_message_uses_mock_llm(auth_client, session):
    resp = post_json(auth_client, f"/api/session/{session.id}/messages", {"message": "요즘 연애운 어때?"})
    assert resp.status_code == 200
    assert resp.json()["model"].startswith("mock counselor/_base@v")  # 모델 + 프롬프트 버전
    assert list(session.messages.values_list("role", flat=True)) == ["user", "assistant"]


def test_trailing_slash_route(auth_client, session):
    assert auth_client.get(f"/api/session/{session.id}/messages/").status_code == 200


def test_cannot_read_other_users_session(client, make_user, session):
    """세션 ID를 알아도 주인이 아니면 대화를 볼 수 없다."""
    client.force_login(make_user("mallory"))
    assert client.get(f"/api/session/{session.id}/messages").status_code == 404
    assert client.get(f"/api/session/{session.id}/export.txt").status_code == 404


def test_cannot_write_into_other_users_session(client, make_user, session):
    client.force_login(make_user("mallory"))
    resp = post_json(client, f"/api/session/{session.id}/messages", {"message": "hi"})
    assert resp.status_code == 400
    resp = post_json(client, "/api/consult", {"session_id": session.id, "question": "hi"})
    assert resp.status_code == 404
    assert not ConversationMessage.objects.exists()


def test_daily_message_limit(auth_client, session, settings):
    settings.DAILY_MESSAGE_LIMIT = 1
    url = f"/api/session/{session.id}/messages"
    assert post_json(auth_client, url, {"message": "첫 번째"}).status_code == 200
    resp = post_json(auth_client, url, {"message": "두 번째"})
    assert resp.status_code == 429
    assert resp.json()["error"] == "daily_limit"


def test_summary_reads_history_from_db(auth_client, session):
    ConversationMessage.objects.create(session=session, role="user", content="고민이 있어")
    resp = post_json(auth_client, "/api/consult", {"session_id": session.id, "summarize": True})
    assert resp.status_code == 200
    assert resp.json()["summary"]


def test_export_own_session(auth_client, session):
    ConversationMessage.objects.create(session=session, role="user", content="안녕")
    resp = auth_client.get(f"/api/session/{session.id}/export.csv")
    assert resp.status_code == 200
    assert "안녕" in resp.content.decode()
    assert auth_client.get(f"/api/session/{session.id}/export.exe").status_code == 404


def test_end_session_without_verified_email_queues_nothing(auth_client, session):
    resp = post_json(auth_client, f"/api/session/{session.id}/end", {"email_opt_in": True})
    assert resp.json() == {"status": "ENDED", "email_queued": False, "email_unverified": True}
    assert not session.emails.exists()


def test_end_session(auth_client, user, session):
    from allauth.account.models import EmailAddress

    EmailAddress.objects.create(user=user, email=user.email, primary=True, verified=True)
    resp = post_json(auth_client, f"/api/session/{session.id}/end", {"email_opt_in": True})
    assert resp.json() == {"status": "ENDED", "email_queued": True}
    assert session.emails.get().to_email == user.email
    session.refresh_from_db()
    assert session.status == "ENDED"


def test_debug_api_not_exposed_when_debug_off(admin_client):
    """S7: DEBUG=False면 디버그 URL 자체가 없다."""
    assert admin_client.get("/api/debug/overview").status_code == 404

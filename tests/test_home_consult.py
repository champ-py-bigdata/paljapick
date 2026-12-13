"""홈의 주제 고르기 → 첫 질문으로 상담 시작하기."""

import json
import re

import pytest

from core.models import ConversationSession

pytestmark = pytest.mark.django_db

URL = "/consult/start"


def first_question(response) -> str:
    m = re.search(
        r'<script id="chat-first-question" type="application/json">(.*?)</script>', response.content.decode()
    )
    assert m, "채팅 화면에 chat-first-question 데이터가 없다"
    return json.loads(m.group(1))


def test_start_requires_post(auth_client):
    assert auth_client.get(URL).status_code == 405


def test_start_needs_topic_and_question(auth_client, reading):
    r = auth_client.post(URL, {"category": "career", "question": "  "})
    assert r.status_code == 302 and r.url == "/"
    r = auth_client.post(URL, {"category": "nope", "question": "이직할까?"})
    assert r.url == "/"
    assert not ConversationSession.objects.exists()


def test_start_rejects_too_long_question(auth_client, reading):
    r = auth_client.post(URL, {"category": "career", "question": "가" * 2001})
    assert r.url == "/"
    assert not ConversationSession.objects.exists()


def test_guest_question_is_kept_through_login(client, make_user):
    r = client.post(URL, {"category": "love", "question": "친구랑 자꾸 부딪혀"})
    assert r.status_code == 302 and r.url == "/login?next=/"
    assert not ConversationSession.objects.exists()

    client.force_login(make_user("guest-later"))
    html = client.get("/").content.decode()
    assert "친구랑 자꾸 부딪혀" in html
    assert (
        'value="love" required\n                   checked' in html or 'value="love" required checked' in html
    )


def test_without_reading_goes_to_register_and_keeps_question(auth_client):
    r = auth_client.post(URL, {"category": "career", "question": "이직할까?"})
    assert r.url == "/reading/new"
    assert "이직할까?" in auth_client.get("/").content.decode()


def test_start_creates_session_and_hands_first_question_once(auth_client, reading):
    r = auth_client.post(URL, {"category": "career", "question": "올해 이직해도 괜찮을까?"})
    sess = ConversationSession.objects.get()
    assert sess.category.key == "CAREER" and sess.reading == reading
    assert r.url == f"/chat/{sess.id}/"

    assert first_question(auth_client.get(r.url)) == "올해 이직해도 괜찮을까?"
    # 새로고침하면 다시 보내지 않는다
    assert first_question(auth_client.get(r.url)) == ""
    # 상담을 시작했으니 홈에 남겨 둔 질문도 지운다
    assert "올해 이직해도 괜찮을까?" not in auth_client.get("/").content.decode()

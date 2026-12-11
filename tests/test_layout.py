import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from core.models import ConversationMessage

pytestmark = pytest.mark.django_db


def test_home_logged_out_shows_signup(client):
    html = client.get("/").content.decode()
    assert "회원가입하고 시작하기" in html
    assert "css/tokens.css" in html


def test_home_without_reading_asks_to_register(auth_client):
    html = auth_client.get("/").content.decode()
    assert "내 사주 등록하기" in html
    assert "상담 시작하기" not in html


def test_home_with_reading_offers_consult(auth_client, reading):
    assert "상담 시작하기" in auth_client.get("/").content.decode()


def test_nav_marks_current_page(auth_client):
    html = auth_client.get("/my-sessions").content.decode()
    assert 'href="/my-sessions" aria-current="page"' in html


def test_logout_is_post_form_in_nav(auth_client):
    html = auth_client.get("/").content.decode()
    assert 'action="/logout"' in html
    assert auth_client.post("/logout").status_code == 302


def test_my_sessions_lists_only_own_with_last_message(client, make_user, session):
    ConversationMessage.objects.create(session=session, role="user", content="첫 질문")
    ConversationMessage.objects.create(session=session, role="assistant", content="마지막 답변")
    client.force_login(session.user)
    html = client.get("/my-sessions").content.decode()
    assert "마지막 답변" in html and "연애/인간관계" in html

    client.force_login(make_user("mallory"))
    assert "연애/인간관계" not in client.get("/my-sessions").content.decode()


def test_seed_dev_refuses_without_debug(settings):
    settings.DEBUG = False
    with pytest.raises(CommandError):
        call_command("seed_dev")


def test_home_topic_cards_link_to_categories(client):
    html = client.get("/").content.decode()
    assert 'href="/categories/career/go"' in html
    assert "버틸까, 옮길까?" in html
    assert html.count('class="card topic-card"') == 9


def test_every_category_has_a_question():
    from core.categories import CATEGORIES, CATEGORY_QUESTIONS

    assert {key for key, *_ in CATEGORIES} == set(CATEGORY_QUESTIONS)

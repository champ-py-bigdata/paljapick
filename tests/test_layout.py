import re
from pathlib import Path

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from core.models import ConversationMessage

pytestmark = pytest.mark.django_db


def test_home_logged_out_shows_login_gate(client):
    html = client.get("/").content.decode()
    assert "상담하려면 로그인이 필요해요" in html
    assert 'href="/signup"' in html
    assert "css/tokens.css" in html


def test_home_logged_in_has_no_login_gate(auth_client):
    html = auth_client.get("/").content.decode()
    assert "상담하려면 로그인이 필요해요" not in html
    assert 'action="/consult/start"' in html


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


def test_home_offers_nine_topics_as_choices(client):
    html = client.get("/").content.decode()
    assert html.count('name="category"') == 9
    assert 'value="career"' in html
    assert "버틸까, 옮길까?" in html


def test_every_category_has_a_question():
    from core.categories import CATEGORIES, CATEGORY_QUESTIONS

    assert {key for key, *_ in CATEGORIES} == set(CATEGORY_QUESTIONS)


def test_every_category_has_a_seal_glyph(client):
    from core.categories import CATEGORIES, CATEGORY_GLYPHS

    assert {key for key, *_ in CATEGORIES} == set(CATEGORY_GLYPHS)
    html = client.get("/").content.decode()
    assert html.count("topic-option__seal") == 9


def test_login_uses_new_layout_with_labeled_fields(client):
    html = client.get("/login").content.decode()
    assert "css/app.css" in html
    assert '<label for="id_username">' in html and '<label for="id_password">' in html
    assert "img/login.png" not in html


def test_login_failure_message_is_shown(client, make_user):
    make_user("carol")
    resp = client.post("/login", {"username": "carol", "password": "wrong"})
    assert "아이디 또는 비밀번호가 올바르지 않습니다." in resp.content.decode()


def test_favicon_is_a_real_icon_and_root_path_redirects(client):
    from pathlib import Path

    from django.conf import settings

    ico = Path(settings.BASE_DIR) / "web" / "static" / "img" / "favicon.ico"
    assert ico.read_bytes()[:4] == b"\x00\x00\x01\x00"  # ICO 파일 머리
    resp = client.get("/favicon.ico")
    assert resp.status_code == 302
    assert resp["Location"].endswith("img/favicon.ico")


def test_template_comments_do_not_leak_into_pages(auth_client, session):
    for url in ("/", "/my-sessions", f"/my-sessions/{session.id}/summary", f"/chat/{session.id}/"):
        html = auth_client.get(url).content.decode()
        assert "{#" not in html, url


def test_mobile_menu_script_is_loaded_on_every_page(client):
    """좁은 화면 메뉴(<details>)를 Esc로 닫는 nav.js — 레이아웃에서 한 번만 싣는다."""
    html = client.get("/").content.decode()
    assert html.count("js/nav.js") == 1
    assert 'class="nav-toggle"' in html


FONT_DIR = Path(__file__).resolve().parent.parent / "web" / "static" / "fonts"


@pytest.mark.parametrize("path", ["/", "/login", "/privacy", "/help/calc", "/my-sessions", "/profile"])
def test_pages_do_not_load_google_fonts(auth_client, path):
    """제목 글꼴은 직접 호스팅한다 — 방문자 IP가 Google로 가지 않게."""
    html = auth_client.get(path, follow=True).content.decode()
    assert "googleapis" not in html and "gstatic" not in html
    assert html.count("fonts/noto-serif-kr.css") == 1


def test_self_hosted_font_files_exist():
    css = (FONT_DIR / "noto-serif-kr.css").read_text(encoding="utf-8")
    refs = re.findall(r'url\("([^"]+)"\)', css)
    assert len(refs) == css.count("@font-face") > 100
    for ref in refs:
        assert (FONT_DIR / ref).is_file(), ref
    assert "font-display: swap" in css and "http" not in css
    assert "Open Font License" in (FONT_DIR / "noto-serif-kr" / "OFL.txt").read_text(encoding="utf-8")

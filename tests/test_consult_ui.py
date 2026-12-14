"""상담 화면 개편 (features.md F3·F4·F9, design v6): 근거 카드·마크다운·대화 조회·지식 문서·화면 컨텍스트."""

import json
import re
import uuid
from datetime import date

import pytest
from django.utils import timezone

from agents.cards import knowledge_cards, saju_basis, stem_label, summarize
from agents.state import Evidence, LuckPeriod, SajuFacts
from core.markdown import render
from core.models import Category, ConversationMessage, ConversationSession, MessageFeedback, SajuReading
from rag.models import KnowledgeChunk

# ── F4 사주 근거 카드 ────────────────────────────────────────────────
SAJU = SajuFacts(
    reading_id=1,
    day_master="庚",
    pillars={"year": "甲戌", "month": "丁卯", "day": "庚子", "hour": "癸未"},
    pillar_ten_gods={
        "year": {"stem": "편재", "branch": "편인"},
        "month": {"stem": "정관", "branch": "정재"},
        "day": {"stem": "일간", "branch": "상관"},
        "hour": {"stem": "상관", "branch": "정인"},
    },
    strength="신약",
    elements={"목": 25.0, "화": 12.5, "토": 25.0, "금": 12.5, "수": 25.0},
    relations=["지지합 연-월 戌卯(화)"],
    is_stub=False,
)
LUCK = LuckPeriod(year=2026, month=12, daeun="甲子", seun="丙午", wolun="庚子")


def labels(cards):
    return [c["label"] for c in cards]


def test_stem_label_and_summary():
    assert stem_label("庚") == "庚金"
    assert stem_label("") == "" and stem_label("X") == "X"
    assert (
        summarize("### 개념\n**정재**는 꾸준히 모으는 재물이다. 둘째 문장.")
        == "정재는 꾸준히 모으는 재물이다."
    )
    long = "가" * 200
    assert summarize(long, 90).endswith("…") and len(summarize(long, 90)) == 90


def test_saju_basis_picks_what_the_answer_mentions():
    answer = "올해는 丙午년이라 네 일간 庚金 입장에서 압박이 커. 다만 월지에 정재가 있어서 안정을 중시해."
    cards = saju_basis(SAJU, LUCK, answer, "saju_question")
    assert labels(cards) == ["일간 庚金", "월지 卯 · 정재", "2026 丙午 세운"]
    assert all(c["desc"] for c in cards)


def test_saju_basis_daeun_strength_elements_relations():
    assert labels(saju_basis(SAJU, LUCK, "지금 대운이 갑자라서 재물 흐름이 좋아.", "followup")) == [
        "甲子 대운"
    ]
    cards = saju_basis(SAJU, LUCK, "신약한 편이라 목 기운을 쓰면 좋아. 지지합도 있어.", "saju_question")
    assert labels(cards) == ["신강·신약 · 신약", "오행 분포", "지지합 연-월 戌卯(화)"]
    assert cards[1]["desc"].startswith("목(木) 25%")


def test_saju_basis_ignores_everyday_words_that_contain_hap_chung():
    # 합격·충분·준비해 같은 일상어는 합·충 이야기가 아니다 → 기본 카드(일간 + 세운)만
    for answer in ["합격 운이 충분해.", "천천히 준비해 보자."]:
        assert labels(saju_basis(SAJU, LUCK, answer, "saju_question")) == ["일간 庚金", "2026 丙午 세운"]


def test_saju_basis_only_for_saju_intents_and_caps_at_five():
    assert saju_basis(SAJU, LUCK, "庚金 이야기", "smalltalk") == []
    assert saju_basis(None, LUCK, "庚金", "saju_question") == []
    answer = "庚金 일간, 정재·편재·정관·상관·정인·편인이 다 있고 신약, 오행, 지지합, 대운, 세운까지."
    cards = saju_basis(SAJU, LUCK, answer, "saju_question")
    assert len(cards) == 5
    assert len(set(labels(cards))) == 5


def test_knowledge_cards_keep_only_cited_numbers():
    ev = [
        Evidence(doc_id="tengod-jeongjae", title="정재", heading="뜻", text="정재는 모으는 재물이다."),
        Evidence(doc_id="tengod-pyeonjae", title="편재", heading="뜻", text="편재는 흐르는 재물이다."),
    ]
    cards = knowledge_cards(ev, "정재가 있어 [1]. 없는 번호 [3].")
    assert cards == [
        {
            "n": 1,
            "doc_id": "tengod-jeongjae",
            "title": "정재",
            "heading": "뜻",
            "summary": "정재는 모으는 재물이다.",
        }
    ]
    assert knowledge_cards(ev, "인용 없음") == []


# ── 마크다운 렌더링 (원시 HTML·링크·이미지 끔) ──────────────────────
@pytest.mark.parametrize(
    "text, banned",
    [
        ("<script>alert(1)</script>", "<script"),
        ("<img src=x onerror=alert(1)>", "<img"),
        ("[눌러](javascript:alert(1))", "<a "),
        ("![x](http://tracker.test/x.png)", "<img"),
        ("<http://evil.test>", "<a "),
        ('[a][r]\n\n[r]: http://evil.test "t"', "<a "),
    ],
)
def test_markdown_never_outputs_raw_html_links_or_images(text, banned):
    assert banned not in render(text)


def test_markdown_formats_and_turns_citations_into_buttons():
    html = render("**굵게** 편재가 있어 [1].\n\n- 하나\n- 둘")
    assert "<strong>굵게</strong>" in html and "<li>하나</li>" in html
    assert '<button type="button" class="cite" data-cite="1"' in html
    assert "[1]" in render("[1]", citations=False)


# ── 메시지 API ───────────────────────────────────────────────────────
pytestmark = pytest.mark.django_db


def post_json(client, url, data):
    return client.post(url, data=json.dumps(data), content_type="application/json")


def test_post_message_returns_html_cards_and_remaining(auth_client, session, settings):
    settings.DAILY_MESSAGE_LIMIT = 10
    r = post_json(auth_client, f"/api/session/{session.id}/messages", {"message": "<b>안녕</b> 연애운 어때?"})
    data = r.json()
    assert r.status_code == 200
    assert data["html"].startswith("<p>")
    assert {"saju_basis", "evidence", "suggestions"} <= data.keys()
    assert data["remaining_today"] == 9
    saved = ConversationMessage.objects.get(id=data["message_id"])
    assert saved.cards == {
        "saju": data["saju_basis"],
        "knowledge": data["evidence"],
        "suggestions": data["suggestions"],
    }


def test_history_returns_cards_feedback_and_escapes_user_text(auth_client, session):
    ConversationMessage.objects.create(session=session, role="user", content="<script>x</script>")
    bot = ConversationMessage.objects.create(
        session=session,
        role="assistant",
        content="**정재**가 있어 [1].",
        cards={
            "saju": [{"label": "일간 庚金", "desc": "나"}],
            "knowledge": [{"n": 1, "doc_id": "d", "title": "정재", "heading": "뜻", "summary": "s"}],
            "suggestions": ["다음 질문"],
        },
    )
    MessageFeedback.objects.create(message=bot, rating=-1, reason="generic")
    rows = auth_client.get(f"/api/session/{session.id}/messages").json()["messages"]

    me, ai = rows
    assert me == {
        "id": me["id"],
        "role": "user",
        "content": "<script>x</script>",
        "ts": me["ts"],
    }  # 글자 그대로, html 없음
    assert "<strong>정재</strong>" in ai["html"] and 'data-cite="1"' in ai["html"]
    assert ai["saju_basis"][0]["label"] == "일간 庚金"
    assert ai["evidence"][0]["doc_id"] == "d"
    assert ai["suggestions"] == ["다음 질문"]
    assert (ai["feedback"], ai["feedback_reason"]) == (-1, "generic")


def test_history_of_old_messages_without_cards(auth_client, session):
    ConversationMessage.objects.create(session=session, role="assistant", content="예전 답")
    ai = auth_client.get(f"/api/session/{session.id}/messages").json()["messages"][0]
    assert (ai["saju_basis"], ai["evidence"], ai["suggestions"], ai["feedback"]) == ([], [], [], None)


# ── 지식 문서 전문 ───────────────────────────────────────────────────
def _index(doc_id):
    KnowledgeChunk.objects.create(
        key=f"{doc_id}#뜻",
        embedder="hashing-test",
        doc_id=doc_id,
        title="t",
        heading="뜻",
        text="x",
        doc_type="ten_god",
        content_hash="h",
        embedding=[0.0] * 4,
    )


def test_knowledge_doc_only_when_indexed(auth_client):
    from rag.knowledge import KNOWLEDGE_DIR, load_docs

    doc = load_docs(KNOWLEDGE_DIR)[0]
    url = f"/api/knowledge/{doc.id}"
    assert auth_client.get(url).status_code == 404  # 색인 전 (검수 전 초안이 열리지 않게)
    _index(doc.id)
    data = auth_client.get(url).json()
    assert data["id"] == doc.id and data["sections"]
    assert all("<script" not in s["html"] for s in data["sections"])
    assert auth_client.get("/api/knowledge/no-such-doc").status_code == 404


def test_knowledge_doc_needs_login(client):
    assert client.get("/api/knowledge/tengod-jeongjae").status_code == 302


# ── 상담 화면 ────────────────────────────────────────────────────────
def test_chat_root_redirects_to_latest_or_home(auth_client, user, reading):
    assert auth_client.get("/chat/").url == "/"
    s = ConversationSession.objects.create(
        id=str(uuid.uuid4()), user=user, category=Category.objects.get(key="CAREER"), reading=reading
    )
    assert auth_client.get("/chat/").url == f"/chat/{s.id}/"


def test_chat_page_context(auth_client, user, session):
    SajuReading.objects.create(
        user=user,
        target_type="OTHER",
        name="민지",
        relation="FRIEND",
        calendar_type="SOLAR",
        birth_date_input=date(1997, 3, 12),
        consent_at=timezone.now(),
    )
    # 본인 동의를 확인하지 않은 사람은 불러올 수 없어 목록에 없다 (F8)
    SajuReading.objects.create(
        user=user,
        target_type="OTHER",
        name="동의없음",
        calendar_type="SOLAR",
        birth_date_input=date(1990, 1, 1),
    )
    r = auth_client.get(f"/chat/{session.id}/")
    html = r.content.decode()
    assert r.context["title"] == "연애/인간관계 상담"
    assert r.context["subtitle"].startswith("내 사주 · ") and "일간" in r.context["subtitle"]
    assert r.context["remaining_today"] > 0
    assert [p["name"] for p in r.context["partners"]] == ["민지"]
    assert r.context["partners"][0]["detail"].startswith("친구 · ") and r.context["partner"] is None
    assert "오늘 남은 질문" in html and "OpenAI로 전송돼요" in html
    assert 'placeholder="이어서 물어보세요"' in html
    assert re.search(r'<script id="chat-starter" type="application/json">".+"</script>', html)


def test_chat_page_of_other_user_redirects_home(client, make_user, session):
    client.force_login(make_user("mallory"))
    assert client.get(f"/chat/{session.id}/").url == "/"


def test_ended_chat_disables_input(auth_client, session):
    session.status = "ENDED"
    session.save()
    html = auth_client.get(f"/chat/{session.id}/").content.decode()
    assert "끝난 상담이에요" in html
    assert re.search(r"<textarea[^>]*disabled", html)


# ── 상담은 본인 사주로만 ─────────────────────────────────────────────
def test_consult_uses_own_reading_even_if_other_person_registered_later(auth_client, user, reading):
    SajuReading.objects.create(
        user=user, target_type="OTHER", name="준호", calendar_type="SOLAR", birth_date_input=date(1990, 8, 2)
    )
    auth_client.post("/consult/start", {"category": "career", "question": "이직할까?"})
    r = post_json(auth_client, "/api/session", {"category_key": "LOVE"})
    sessions = ConversationSession.objects.filter(user=user)
    assert r.status_code == 200 and sessions.count() == 2
    assert {s.reading_id for s in sessions} == {reading.id}


def test_consult_needs_own_reading(auth_client, user):
    SajuReading.objects.create(
        user=user, target_type="OTHER", name="준호", calendar_type="SOLAR", birth_date_input=date(1990, 8, 2)
    )
    r = post_json(auth_client, "/api/session", {"category_key": "LOVE"})
    assert r.status_code == 409
    assert auth_client.get("/api/guard/status").json()["has_reading"] is False

"""M4 1단계: 스트리밍 경로 — 게이트웨이 `stream`, Counselor 문장 버퍼 검사, SSE 엔드포인트 (agents.md 6장·7장)."""

import json
import time
import uuid
from datetime import date

import pytest
from asgiref.sync import async_to_sync
from django.test import AsyncClient

from agents.nodes import counselor as counselor_mod
from agents.nodes.counselor import FALLBACK_REPLY, SUGGESTION_MARKER, counselor
from agents.nodes.smalltalk import SMALLTALK_REPLY
from agents.state import Evidence, LuckPeriod, RouteDecision, SajuFacts
from core.categories import CATEGORIES
from core.models import Category, ConversationMessage, ConversationSession, SajuReading
from core.turn import FALLBACK_REPLY as TURN_FALLBACK
from core.views_stream import run_turn
from llm import gateway
from llm.gateway import LLMTimeout, message_budget, override_models
from tests.fakes import Cut, FakeChat, bad_request, server_error, timed_out


@pytest.fixture(autouse=True)
def no_wait(settings):
    settings.LLM_RETRY_WAIT = 0.0
    settings.LLM_RETRIES = 2


def _read(stream) -> str:
    return "".join(stream)


# ── 게이트웨이 stream ───────────────────────────────────────────────────
def test_stream_yields_pieces_and_records_one_call():
    main = FakeChat(responses=["안녕하세요. 반가워요."], model_name="main-x", chunk_size=3)
    with override_models(main=main), message_budget() as budget:
        s = gateway.stream("시스템", "질문", label="counselor/_base@v9")
        pieces = list(s)
    assert "".join(pieces) == "안녕하세요. 반가워요." and len(pieces) > 1
    assert (s.model, s.cut) == ("main-x", False)
    usage = budget.usage()
    assert usage["calls"] == 1 and usage["detail"][0]["label"] == "counselor/_base@v9"
    assert main.user_text() == "질문"


def test_stream_retries_and_falls_back_before_the_first_piece():
    main = FakeChat(responses=[server_error()], model_name="main-x")
    fallback = FakeChat(responses=["대체 답이에요."], model_name="fb-x")
    with override_models(main=main, fallback=fallback), message_budget() as budget:
        s = gateway.stream("s", "u")
        assert _read(s) == "대체 답이에요."
    assert main.calls == 3 and fallback.calls == 1 and s.model == "fb-x"
    assert [a["ok"] for a in budget.calls[0].attempts] == [False, False, False, True]


def test_stream_bad_request_goes_straight_to_fallback():
    main, fallback = FakeChat(responses=[bad_request()]), FakeChat(responses=["대체"])
    with override_models(main=main, fallback=fallback):
        assert _read(gateway.stream("s", "u")) == "대체"
    assert (main.calls, fallback.calls) == (1, 1)


def test_stream_timeout_before_first_piece_is_not_retried():
    main, fallback = FakeChat(responses=[timed_out()]), FakeChat(responses=["대체"])
    with override_models(main=main, fallback=fallback), pytest.raises(LLMTimeout):
        _read(gateway.stream("s", "u"))
    assert (main.calls, fallback.calls) == (1, 0)


def test_failure_after_the_first_piece_stops_without_retry():
    """이미 화면에 나간 글은 되돌릴 수 없으므로 다시 부르지 않고, 받은 데까지로 마무리한다."""
    main = FakeChat(responses=[Cut("앞부분이에요. 뒷", server_error())], model_name="main-x", chunk_size=4)
    fallback = FakeChat(responses=["대체"])
    with override_models(main=main, fallback=fallback), message_budget() as budget:
        s = gateway.stream("s", "u")
        assert _read(s) == "앞부분이에요. 뒷"
    assert (s.cut, s.cut_reason, s.model) == (True, "InternalServerError", "main-x")
    assert (main.calls, fallback.calls) == (1, 0)
    [attempt] = budget.calls[0].attempts
    assert attempt["cut"] == "InternalServerError" and attempt["ok"] is True


def test_deadline_cuts_the_stream():
    main = FakeChat(responses=["가" * 50], chunk_size=1)
    with override_models(main=main), message_budget() as budget:
        s = gateway.stream("s", "u")
        got = []
        for piece in s:
            got.append(piece)
            if len(got) == 5:
                budget.deadline = time.monotonic() - 1  # 20초 상한에 닿았다
    assert len(got) == 5 and s.cut and s.cut_reason == "deadline"


def test_stream_in_mock_mode(monkeypatch):
    monkeypatch.setenv("CONSULT_MOCK", "1")
    s = gateway.stream("s", "u")
    assert _read(s) == gateway.MOCK_REPLY and s.model == "mock"


# ── Counselor 스트리밍 경로 ─────────────────────────────────────────────
SAJU = SajuFacts(
    reading_id=1,
    day_master="庚",
    pillars={"year": "甲戌", "month": "丁卯", "day": "庚子", "hour": "癸未"},
    elements={"목": 25.0, "화": 12.5, "토": 25.0, "금": 12.5, "수": 25.0},
    is_stub=False,
)


def _state(**kw):
    base = {
        "session_id": "s",
        "session_category": "MONEY",
        "user_message": "올해 돈 들어올까?",
        "streaming": True,
        "route": RouteDecision(intent="saju_question", categories=["MONEY"]),
        "saju": SAJU,
        "luck": LuckPeriod(year=2026, month=12, daeun="甲子", seun="丙午", wolun="庚子"),
        "caveats": [],
        "evidence": [Evidence(doc_id="d", title="편재", text="본문")],
        "history": [],
    }
    return {**base, **kw}


@pytest.fixture
def events(monkeypatch):
    got = []
    monkeypatch.setattr(counselor_mod, "_writer", lambda: got.append)
    return got


def _sentences(events):
    return [e["text"] for e in events if e["type"] == "sentence"]


def test_counselor_streams_checked_sentences(events):
    reply = (
        "올해는 재물운이 좋아요 [1][4].\n"
        "일간은 갑목이라서 추진력이 있어요. "
        "큰 병에 걸릴 수 있어요. "
        "무조건 잘 돼요.\n"
        f"{SUGGESTION_MARKER}\n- 언제가 좋아?\n- 조심할 점은?"
    )
    with override_models(main=FakeChat(responses=[reply], model_name="gpt-x", chunk_size=2)):
        out = counselor(_state())
    sent = _sentences(events)
    assert sent == [
        "올해는 재물운이 좋아요 [1].\n",  # 근거에 없는 [4]는 지운다 (앞 공백 없이 붙어 있던 번호)
        "일간은 경금이라서 추진력이 있어요. ",  # 엔진 값으로 교정 (조사까지)
        "대체로 잘 돼요.\n",  # 질병 예언 문장은 빼고, 단정어는 완화
    ]
    assert out["answer"] == "".join(sent).strip()
    assert out["suggestions"] == ["언제가 좋아?", "조심할 점은?"]
    assert SUGGESTION_MARKER not in "".join(sent)
    assert [f.kind for f in out["fixes"]] == ["fact", "safety", "safety"]
    assert [e["fix"]["after"] for e in events if e["type"] == "fix"][1] is None  # 삭제 기록
    assert out["answer_model"].startswith("gpt-x counselor/_base@v")
    assert out["stream"]["pieces"] == 3 and out["stream"]["cut"] is None


def test_counselor_stream_cut_keeps_sent_sentences_and_drops_suggestions(events):
    main = FakeChat(responses=[Cut(f"첫 문장이에요. 둘째 문장\n{SUGGESTION_MARKER}\n- 질", server_error())])
    with override_models(main=main):
        out = counselor(_state())
    assert _sentences(events) == ["첫 문장이에요. ", "둘째 문장\n"]
    assert out["answer"] == "첫 문장이에요. 둘째 문장" and out["suggestions"] == []
    assert out["stream"]["cut"] == "InternalServerError"


def test_counselor_stream_cut_drops_the_unfinished_sentence(events):
    main = FakeChat(responses=[Cut("첫 문장이에요. 두 번째 문장은 쓰다가", server_error())])
    with override_models(main=main):
        out = counselor(_state())
    assert _sentences(events) == ["첫 문장이에요. "]
    assert out["answer"] == "첫 문장이에요." and out["stream"]["cut"] == "InternalServerError"


def test_counselor_stream_failure_before_first_piece_sends_notice(events):
    with override_models(
        main=FakeChat(responses=[server_error()]), fallback=FakeChat(responses=[server_error()])
    ):
        out = counselor(_state())
    assert _sentences(events) == [FALLBACK_REPLY]
    assert (out["answer"], out["answer_model"]) == (FALLBACK_REPLY, "fallback")


def test_counselor_stream_all_sentences_dropped(events):
    with override_models(main=FakeChat(responses=["교통사고를 당할 수 있어요."])):
        out = counselor(_state())
    assert out["answer"] == counselor_mod.EMPTY_AFTER_FIX and _sentences(events) == [out["answer"]]


# ── SSE 엔드포인트 ──────────────────────────────────────────────────────
# 그래프는 작업 스레드에서 돌아 테스트 트랜잭션 안의 데이터를 보지 못하므로 transaction=True.
# transaction=True 테스트는 끝나면 표를 비우므로(마이그레이션이 넣은 카테고리 포함) 카테고리를 다시 넣는다.
@pytest.fixture
def stream_session(django_user_model):
    for order, (key, label, icon, color) in enumerate(CATEGORIES, start=1):
        Category.objects.update_or_create(
            key=key, defaults={"label": label, "sort_order": order, "ui_meta": {"icon": icon, "color": color}}
        )
    user = django_user_model.objects.create_user(username="streamer", password="S3cure-pass!")
    reading = SajuReading.objects.create(user=user, calendar_type="SOLAR", birth_date_input=date(1995, 3, 1))
    session = ConversationSession.objects.create(
        id=str(uuid.uuid4()), user=user, category=Category.objects.get(key="MONEY"), reading=reading
    )
    return user, session


def _post_stream(user, sid, message, **client_kw):
    async def go():
        client = AsyncClient(**client_kw)
        if user is not None:
            await client.aforce_login(user)
        resp = await client.post(
            f"/api/v2/chat/{sid}/stream",
            data=json.dumps({"message": message}),
            content_type="application/json",
        )
        body = b"".join([c async for c in resp.streaming_content]) if resp.streaming else resp.content
        return resp, body.decode()

    return async_to_sync(go)()


def _parse_sse(text):
    out = []
    for block in text.split("\n\n"):
        lines = [ln for ln in block.splitlines() if not ln.startswith(":")]
        if not lines:
            continue
        event = next(ln[7:] for ln in lines if ln.startswith("event: "))
        data = json.loads("".join(ln[6:] for ln in lines if ln.startswith("data: ")))
        out.append((event, data))
    return out


@pytest.mark.django_db(transaction=True)
def test_stream_endpoint_end_to_end(stream_session):
    user, session = stream_session
    reply = f"재물운이 좋아요. 일간은 갑목이에요.\n{SUGGESTION_MARKER}\n- 언제?"
    with override_models(main=FakeChat(responses=[reply], model_name="gpt-x", chunk_size=3)):
        resp, body = _post_stream(user, session.id, "올해 돈 들어올까?")
    assert resp.status_code == 200 and resp["Content-Type"].startswith("text/event-stream")
    events = _parse_sse(body)
    names = [e for e, _ in events]
    stages = [d["step"] for e, d in events if e == "stage"]
    # 스트리밍에서는 verify 단계를 따로 보이지 않는다 (답변이 이미 다 보인 뒤라)
    assert stages == ["route", "saju", "retrieve", "counsel"]
    # 1995-03-01생의 일간은 辛(신금) — 엔진 값으로 고쳐 나간다
    assert [d["text"] for e, d in events if e == "token"] == ["재물운이 좋아요. ", "일간은 신금이에요.\n"]
    assert "fix" not in names  # 일반 사용자 화면에는 교정 기록을 보내지 않는다
    assert names[-3:] == ["evidence", "suggestions", "done"]
    tokens = [d for e, d in events if e == "token"]
    assert "<p>재물운이 좋아요." in tokens[0]["html"]  # 지금까지의 답변을 서버가 렌더링해 보낸다
    done = events[-1][1]
    saved = ConversationMessage.objects.get(id=done["message_id"])
    assert saved.content == "재물운이 좋아요. 일간은 신금이에요."
    assert saved.cards["suggestions"] == ["언제?"] and events[-2][1] == ["언제?"]
    assert saved.trace["fixes"][0]["after"] == "일간은 신금이에요."
    assert saved.trace["stream"]["pieces"] == 2
    assert saved.trace["timing"]["first_sentence_ms"] is not None
    assert saved.trace["llm"]["calls"] == 1
    assert done["remaining_today"] == 49 and done["html"].startswith("<p>")


@pytest.mark.django_db(transaction=True)
def test_staff_sees_fix_events(stream_session):
    user, session = stream_session
    user.is_staff = True
    user.save()
    with override_models(main=FakeChat(responses=["일간은 갑목이에요."])):
        _, body = _post_stream(user, session.id, "내 일간은?")
    fixes = [d for e, d in _parse_sse(body) if e == "fix"]
    assert fixes == [{"kind": "fact", "before": "일간은 갑목이에요.", "after": "일간은 신금이에요."}]


@pytest.mark.django_db(transaction=True)
def test_one_piece_answers_are_sent_as_a_single_token(stream_session):
    """Smalltalk·Guardrail·규칙 답변은 문장 스트리밍 없이 한 조각으로 보낸다 (CONSULT_MOCK=1: 규칙 답변)."""
    user, session = stream_session
    _, body = _post_stream(user, session.id, "고마워요")
    events = _parse_sse(body)
    assert [d["text"] for e, d in events if e == "token"] == [SMALLTALK_REPLY]
    assert events[-1][0] == "done"


@pytest.mark.django_db(transaction=True)
def test_request_errors_are_json_before_streaming(stream_session, django_user_model):
    user, session = stream_session
    resp, body = _post_stream(user, session.id, "   ")
    assert resp.status_code == 400 and json.loads(body)["error"] == "empty_message"

    other = django_user_model.objects.create_user(username="other", password="S3cure-pass!")
    resp, body = _post_stream(other, session.id, "남의 세션")
    assert resp.status_code == 400 and json.loads(body)["error"] == "invalid_session"

    resp, _ = _post_stream(None, session.id, "로그인 안 함")
    assert resp.status_code == 302 and "/login" in resp["Location"]

    resp, _ = _post_stream(user, session.id, "CSRF 토큰 없음", enforce_csrf_checks=True)
    assert resp.status_code == 403
    assert not ConversationMessage.objects.filter(session=session).exists()


@pytest.mark.django_db(transaction=True)
def test_daily_limit_applies_to_streaming(stream_session, settings):
    settings.DAILY_MESSAGE_LIMIT = 1
    user, session = stream_session
    resp, _ = _post_stream(user, session.id, "첫 번째")
    assert resp.status_code == 200
    resp, body = _post_stream(user, session.id, "두 번째")
    assert resp.status_code == 429 and json.loads(body)["error"] == "daily_limit"


@pytest.mark.django_db(transaction=True)
def test_reply_is_saved_even_if_nobody_reads_the_stream(stream_session):
    """창을 닫아 연결이 끊겨도 작업 스레드가 답변을 저장한다 (이미 LLM 비용을 썼다)."""
    from core.turn import start_turn

    user, session = stream_session
    _, state = start_turn(user, session.id, "올해 돈 들어올까?", streaming=True)
    with override_models(main=FakeChat(responses=["좋은 흐름이에요."])):
        run_turn(session, user, state, lambda _item: None, show_fixes=False, received=time.monotonic())
    saved = ConversationMessage.objects.filter(session=session, role="assistant").get()
    assert saved.content == "좋은 흐름이에요."


@pytest.mark.django_db(transaction=True)
def test_graph_failure_still_saves_a_notice(stream_session, monkeypatch):
    user, session = stream_session

    def boom(state):
        raise RuntimeError("graph broke")
        yield  # pragma: no cover

    monkeypatch.setattr("core.views_stream.stream_consult", boom)
    _, body = _post_stream(user, session.id, "질문")
    events = _parse_sse(body)
    assert [d["text"] for e, d in events if e == "token"] == [TURN_FALLBACK]
    assert events[-1][0] == "done"
    assert ConversationMessage.objects.get(id=events[-1][1]["message_id"]).model == "fallback"

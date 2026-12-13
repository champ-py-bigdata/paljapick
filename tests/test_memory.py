"""F5 상담 메모리: 사용자 격리, 민감정보 필터, MemoryWriter, Retriever 연결, 관리 화면, 보관 기간."""

import json
import uuid
from datetime import date, time, timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone

from agents import memory_writer
from agents.nodes.retriever import retriever
from agents.state import RouteDecision, SajuFacts
from core import memory
from core.models import Category, ConversationMessage, ConversationSession, SajuReading, UserMemory
from core.saju import apply_analysis
from llm.gateway import override_models
from rag.embeddings import HashingEmbedder
from tests.fakes import FakeChat

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _hashing(monkeypatch):
    monkeypatch.setenv("RAG_EMBEDDER", "hashing")


@pytest.fixture
def me(user):
    """일간 戊(무토)인 사람 (체험 '봄' 예시와 같은 출생 정보)."""
    r = SajuReading.objects.create(
        user=user,
        target_type="SELF",
        calendar_type="SOLAR",
        birth_date_input=date(1994, 4, 12),
        birth_time_input=time(8, 20),
        name="김민지",
    )
    apply_analysis(r)
    assert r.raw_result["day_master"] == "戊"
    return r


def _session(user, reading, *, key="CAREER", status="OPEN"):
    return ConversationSession.objects.create(
        id=str(uuid.uuid4()),
        user=user,
        category=Category.objects.get(key=key),
        reading=reading,
        status=status,
    )


def _talk(session, *pairs, at=None):
    for q, a in pairs:
        for role, content in (("user", q), ("assistant", a)):
            m = ConversationMessage.objects.create(session=session, role=role, content=content)
            if at:
                ConversationMessage.objects.filter(id=m.id).update(created_at=at)
    return ConversationMessage.objects.filter(session=session).order_by("-id").first().id


def _remember(user, text, *, dependent=False, day_master="戊", kind="fact"):
    return memory.save_memories(
        user, None, [(kind, text, dependent)], config_hash="h", day_master=day_master
    )[0]


def _llm(**out):
    payload = {"facts": [], "summary": None, "summary_saju_dependent": False} | out
    return FakeChat(responses=[json.dumps(payload, ensure_ascii=False)])


# ── 검색: 사용자 격리 (features.md F5 완료 기준) ─────────────────────────
def test_search_never_returns_other_users_memories(user, make_user):
    other = make_user("bob")
    _remember(user, "직장인 3년차이고 이직을 고민 중")
    _remember(other, "직장인 3년차이고 이직을 고민 중")
    _remember(other, "프리랜서 디자이너로 일함")

    found = memory.search_memories(user_id=user.id, query="이직 고민", day_master="戊", k=10)
    assert len(found) == 1
    assert UserMemory.objects.get(id=found[0].id).user_id == user.id
    # 다른 사람 기억과 글이 같아도 섞이지 않는다
    assert {
        m.id for m in memory.search_memories(user_id=other.id, query="이직", day_master="戊", k=10)
    }.isdisjoint({m.id for m in found})


def test_user_id_is_required():
    with pytest.raises(TypeError):
        memory.search_memories(query="이직", day_master="戊")  # 키워드 인자가 빠지면 부를 수 없다
    for bad in (None, 0, -1, True, "1"):
        with pytest.raises(ValueError):
            memory.search_memories(user_id=bad, query="이직", day_master="戊")


def test_saju_memories_only_with_same_day_master(user):
    _remember(user, "무토 일간이라 버티는 힘이 강하다고 이야기함", dependent=True, day_master="戊")
    _remember(user, "연애 중인 상대가 있음")

    def texts(dm):
        return {m.text for m in memory.search_memories(user_id=user.id, query="연애", day_master=dm, k=10)}

    assert len(texts("戊")) == 2
    assert texts("庚") == {"연애 중인 상대가 있음"}  # 설정 변경으로 일간이 바뀌면 사주 기억은 뺀다
    assert texts(None) == {"연애 중인 상대가 있음"}  # 지금 일간을 모르면 쓰지 않는다


def test_deleted_memory_leaves_search_immediately(auth_client, user):
    m = _remember(user, "카페 창업을 준비 중")
    assert memory.search_memories(user_id=user.id, query="창업", day_master=None)
    auth_client.post(f"/memory/{m.id}/delete")
    assert memory.search_memories(user_id=user.id, query="창업", day_master=None) == []


def test_save_skips_duplicates_and_caps_per_user(user, settings):
    settings.MEMORY_MAX_PER_USER = 3
    _remember(user, "직장인 3년차")
    assert (
        memory.save_memories(user, None, [("fact", "직장인 3년차.", False)], config_hash="", day_master="")
        == []
    )
    for i in range(4):
        _remember(user, f"취미 {i}번째")
    texts = list(UserMemory.objects.filter(user=user).values_list("text", flat=True))
    assert len(texts) == 3 and "직장인 3년차" not in texts  # 오래된 것부터 지운다


# ── 민감정보 ────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "text",
    [
        "연락처는 010-1234-5678",
        "메일 minji@example.com 으로 받기로 함",
        "주민번호 950301-2345678",
        "블로그 https://blog.example.com 운영",
        "우울증 진단을 받음",
        "위암 수술 후 회복 중",
        "수면제를 복용 중",
        "남자친구 이준호와 다툼",
        "김민지라는 이름을 바꾸고 싶어 함",
    ],
)
def test_sensitive_items_are_dropped(text):
    assert memory.sensitive_reason(text, {"김민지", "이준호"})


@pytest.mark.parametrize(
    "text",
    [
        "직장인 3년차",
        "2027년 2월에 자격증 시험을 봄",
        "잠을 잘 못 자서 고민",
        "영어 단어 암기가 힘듦",
        "부모님 유산 문제로 고민",
    ],
)
def test_ordinary_facts_are_kept(text):
    assert memory.sensitive_reason(text, {"김민지"}) is None


# ── MemoryWriter ────────────────────────────────────────────────────────
def test_disabled_user_is_not_remembered(user, me):
    s = _session(user, me)
    last = _talk(s, ("직장인 3년차인데 이직할까?", "좋아"))
    chat = _llm(facts=[{"text": "직장인 3년차", "saju_dependent": False}])
    with override_models(small=chat):
        assert memory_writer.process_session(s.id) == "skipped"
    s.refresh_from_db()
    assert chat.calls == 0 and not UserMemory.objects.exists()
    assert s.memory_status == "skipped" and s.memory_cursor == last


def test_writer_saves_filtered_memories(user, me):
    memory.set_enabled(user, True)
    s = _session(user, me)
    last = _talk(
        s,
        ("직장인 3년차인데 내년에 이직해도 될까?", "올해 세운을 보면…"),
        ("연락처 남길게 010-1111-2222", "고마워"),
    )
    chat = _llm(
        facts=[
            {"text": "직장인 3년차", "saju_dependent": False},
            {"text": "이직을 고민 중", "saju_dependent": False},
            {"text": "연락처 010-1111-2222", "saju_dependent": False},  # 코드가 버린다
            {"text": "김민지 씨는 회사가 힘듦", "saju_dependent": False},  # 등록한 이름 → 버린다
            {"text": "무토 일간이라 버티는 힘이 강함", "saju_dependent": False},  # 사주 용어 → 사주 기억으로
        ],
        summary="이직 시기를 물어 2027년 상반기 준비를 이야기함",
    )
    with override_models(small=chat):
        assert memory_writer.process_session(s.id) == "done"

    rows = {m.text: m for m in UserMemory.objects.filter(user=user)}
    assert set(rows) == {
        "직장인 3년차",
        "이직을 고민 중",
        "무토 일간이라 버티는 힘이 강함",
        "이직 시기를 물어 2027년 상반기 준비를 이야기함",
    }
    assert rows["무토 일간이라 버티는 힘이 강함"].saju_dependent
    assert not rows["직장인 3년차"].saju_dependent
    assert rows["이직 시기를 물어 2027년 상반기 준비를 이야기함"].kind == "summary"
    assert {m.day_master for m in rows.values()} == {"戊"}
    assert all(m.session_id == s.id and m.embedder == HashingEmbedder.name for m in rows.values())
    s.refresh_from_db()
    assert s.memory_status == "done" and s.memory_cursor == last

    prompt = chat.seen[0][-1].content
    assert "직장인 3년차인데" in prompt and "[대화]" in prompt


def test_writer_only_reads_new_messages_and_known_memories(user, me):
    memory.set_enabled(user, True)
    s = _session(user, me)
    _talk(s, ("첫 질문은 연애 고민", "답"))
    with override_models(small=_llm(facts=[{"text": "연애 중인 상대가 있음", "saju_dependent": False}])):
        memory_writer.process_session(s.id)
    _talk(s, ("이어서 이사 계획도 물어볼게", "답"))
    chat = _llm(facts=[{"text": "이사를 계획 중", "saju_dependent": False}])
    with override_models(small=chat):
        assert memory_writer.process_session(s.id) == "done"
    prompt = chat.seen[0][-1].content
    assert "이어서 이사 계획" in prompt and "첫 질문은 연애 고민" not in prompt
    assert "[이미 기억하는 것]" in prompt and "연애 중인 상대가 있음" in prompt
    assert UserMemory.objects.filter(user=user).count() == 2


def test_enabling_does_not_remember_earlier_conversation(user, me):
    s = _session(user, me)
    last = _talk(s, ("메모리 켜기 전에 한 이야기", "답"))
    memory.set_enabled(user, True)
    s.refresh_from_db()
    assert s.memory_cursor == last
    chat = _llm(facts=[{"text": "무언가", "saju_dependent": False}])
    with override_models(small=chat):
        assert memory_writer.process_session(s.id) == "skipped"
    assert chat.calls == 0


def test_writer_failure_and_deferral_keep_cursor(user, me):
    memory.set_enabled(user, True)
    s = _session(user, me, status="ENDED")
    _talk(s, ("질문", "답"))
    with override_models(small=FakeChat(responses=[RuntimeError("boom")])):
        assert memory_writer.process_session(s.id) == "failed"
    s.refresh_from_db()
    assert s.memory_status == "failed" and s.memory_cursor == 0
    assert s.id in memory_writer.due_sessions()  # cron이 다시 시도한다

    # LLM을 쓸 수 없으면(CONSULT_MOCK=1) 미뤄 두고 커서를 넘기지 않는다
    assert memory_writer.process_session(s.id) == "deferred"
    s.refresh_from_db()
    assert s.memory_status == "pending" and s.memory_cursor == 0


def test_running_session_is_not_processed_twice(user, me):
    memory.set_enabled(user, True)
    s = _session(user, me)
    _talk(s, ("질문", "답"))
    ConversationSession.objects.filter(id=s.id).update(
        memory_status="running", memory_updated_at=timezone.now()
    )
    assert memory_writer.process_session(s.id) == "busy"
    # 오래 멈춘 작업은 다시 가져간다
    ConversationSession.objects.filter(id=s.id).update(
        memory_updated_at=timezone.now() - memory_writer.STUCK_AFTER - timedelta(minutes=1)
    )
    with override_models(small=_llm()):
        assert memory_writer.process_session(s.id) == "done"


def test_due_sessions(user, me, settings):
    settings.MEMORY_IDLE_HOURS = 6
    old = timezone.now() - timedelta(hours=7)
    idle = _session(user, me)
    _talk(idle, ("멈춘 상담", "답"), at=old)
    active = _session(user, me)
    _talk(active, ("지금 하는 상담", "답"))
    ended = _session(user, me, status="ENDED")
    _talk(ended, ("끝낸 상담", "답"))
    empty = _session(user, me, status="ENDED")
    done = _session(user, me, status="ENDED")
    ConversationSession.objects.filter(id=done.id).update(memory_cursor=_talk(done, ("처리한 상담", "답")))

    due = memory_writer.due_sessions()
    assert idle.id in due and ended.id in due
    assert active.id not in due and empty.id not in due and done.id not in due


def test_session_end_and_new_session_queue_memory_work(auth_client, user, me, settings, monkeypatch):
    settings.MEMORY_WRITE_ON_END = True
    submitted = []
    monkeypatch.setattr(memory_writer._POOL, "submit", lambda fn, ids: submitted.append(ids))
    memory.set_enabled(user, True)
    first = _session(user, me)
    _talk(first, ("질문", "답"))

    resp = auth_client.post("/consult/start", {"category": "career", "question": "새 질문"})  # 홈에서 새 상담
    assert resp.status_code == 302
    first.refresh_from_db()
    assert first.memory_status == "pending"

    second = ConversationSession.objects.exclude(id=first.id).get(user=user)
    _talk(second, ("또 질문", "답"))
    auth_client.post(f"/api/session/{second.id}/end", {}, content_type="application/json")
    second.refresh_from_db()
    assert second.memory_status == "pending"


def test_queue_runs_after_commit(user, me, settings, monkeypatch, django_capture_on_commit_callbacks):
    settings.MEMORY_WRITE_ON_END = True
    submitted = []
    monkeypatch.setattr(memory_writer._POOL, "submit", lambda fn, ids: submitted.append((fn, ids)))
    memory.set_enabled(user, True)
    s = _session(user, me)
    _talk(s, ("질문", "답"))
    with django_capture_on_commit_callbacks(execute=True):
        memory_writer.on_session_end(s)
    assert submitted == [(memory_writer._run, [s.id])]

    memory.set_enabled(user, False)  # 꺼져 있으면 작업을 띄우지 않는다
    submitted.clear()
    with django_capture_on_commit_callbacks(execute=True):
        memory_writer.on_session_end(s)
    assert submitted == []


def test_command_processes_due_sessions_and_purges(user, me, capsys):
    memory.set_enabled(user, True)
    s = _session(user, me, status="ENDED")
    _talk(s, ("이직 고민", "답"))
    with override_models(small=_llm(facts=[{"text": "이직을 고민 중", "saju_dependent": False}])):
        call_command("process_ended_sessions")
    out = capsys.readouterr().out
    assert "done 1" in out and "보관 기간" in out
    assert UserMemory.objects.filter(user=user, text="이직을 고민 중").exists()


# ── 보관 기간 ───────────────────────────────────────────────────────────
def test_purge_after_retention(user, make_user, me):
    long_ago = timezone.now() - timedelta(days=400)
    old_mem = _remember(user, "오래된 기억")
    UserMemory.objects.filter(id=old_mem.id).update(created_at=long_ago)
    ConversationSession.objects.filter(user=user).update(started_at=long_ago)
    _session(user, me)  # 최근에 다시 상담했다 → 지우지 않는다
    assert memory.purge_expired() == 0

    other = make_user("bob")
    gone = _remember(other, "1년 넘게 상담하지 않은 사람의 기억")
    UserMemory.objects.filter(id=gone.id).update(created_at=long_ago)
    assert memory.purge_expired() == 1
    assert (
        UserMemory.objects.filter(user=user).exists() and not UserMemory.objects.filter(user=other).exists()
    )


def test_account_deletion_removes_memories(user):
    _remember(user, "지워질 기억")
    user.delete()
    assert not UserMemory.objects.exists()


# ── Retriever → Counselor ───────────────────────────────────────────────
def _state(user, message="이직해도 될까?", **kw):
    return {
        "user_id": user.id,
        "session_category": "CAREER",
        "user_message": message,
        "route": RouteDecision(intent="saju_question", categories=["CAREER"]),
        "saju": SajuFacts(reading_id=1, day_master="戊", is_stub=False),
        **kw,
    }


def test_retriever_adds_only_own_memories_when_enabled(user, make_user):
    other = make_user("bob")
    _remember(user, "직장인 3년차이고 이직을 고민 중")
    _remember(other, "다른 사람: 이직을 고민 중")
    assert retriever(_state(user))["memories"] == []  # 꺼져 있으면 쓰지 않는다

    memory.set_enabled(user, True)
    memory.set_enabled(other, True)
    texts = [m.text for m in retriever(_state(user))["memories"]]
    assert texts == ["직장인 3년차이고 이직을 고민 중"]


def test_memory_reaches_counselor_prompt(auth_client, user, me):
    memory.set_enabled(user, True)
    _remember(user, "직장인 3년차이고 이직을 고민 중")
    s = _session(user, me)
    main = FakeChat(responses=["지난번에 이직을 고민한다고 했지. 올해는 준비하기 좋아."])
    with override_models(main=main):
        resp = auth_client.post(
            f"/api/session/{s.id}/messages",
            {"message": "요즘 회사 생활이 어때 보여?"},
            content_type="application/json",
        )
    assert resp.status_code == 200
    prompt = main.seen[0][-1].content
    assert "[이전 상담에서 기억할 것]" in prompt and "직장인 3년차이고 이직을 고민 중" in prompt
    trace = ConversationMessage.objects.filter(session=s, role="assistant").get().trace
    assert trace["memories"] == 1


# ── 관리 화면 ───────────────────────────────────────────────────────────
def test_memory_page_toggle_list_and_clear(auth_client, user, me, make_user):
    html = auth_client.get("/memory").content.decode()
    assert "메모리 켜기" in html and "꺼짐" in html and "이름·연락처·병명은 기억하지 않고" in html

    auth_client.post("/memory/toggle", {"enabled": "1"})
    assert memory.is_enabled(user.id)
    _remember(user, "직장인 3년차")
    _remember(user, "경금 일간 때 해석한 기억", dependent=True, day_master="庚")
    html = auth_client.get("/memory").content.decode()
    assert "메모리 끄기" in html and "직장인 3년차" in html and "기억 2개" in html
    assert html.count("이전 기준") >= 2  # 안내 + 항목 표시

    other = make_user("bob")
    theirs = _remember(other, "남의 기억")
    assert auth_client.post(f"/memory/{theirs.id}/delete").status_code == 404
    assert UserMemory.objects.filter(id=theirs.id).exists()

    auth_client.post("/memory/clear")
    assert not UserMemory.objects.filter(user=user).exists()
    assert UserMemory.objects.filter(user=other).exists()

    auth_client.post("/memory/toggle", {"enabled": "0"})
    assert not memory.is_enabled(user.id)


def test_memory_page_requires_login_and_post(client, user):
    assert client.get("/memory").status_code == 302
    client.force_login(user)
    assert client.get("/memory/clear").status_code == 405


def test_day_master_change_warns_about_stale_memories(auth_client, user):
    r = SajuReading.objects.create(
        user=user,
        target_type="SELF",
        calendar_type="SOLAR",
        birth_date_input=date(1990, 5, 5),
        birth_time_input=time(23, 40),
    )
    apply_analysis(r)
    old_dm = r.raw_result["day_master"]
    _remember(user, "일간 해석 기억", dependent=True, day_master=old_dm)
    resp = auth_client.post(f"/reading/{r.id}/settings", {"yajasi_split": "on"}, follow=True)
    r.refresh_from_db()
    assert r.raw_result["day_master"] != old_dm
    assert "상담 기억 1개는 이제 상담에 쓰지 않아요" in resp.content.decode()

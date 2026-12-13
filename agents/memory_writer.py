"""⑥ MemoryWriter — 끝난 상담에서 다음 상담에 쓸 기억을 만든다 (agents.md 3장 ⑥, features.md F5).

언제 도는가 (상담 화면에 "상담 마치기" 버튼이 없어 대부분의 세션은 명시적으로 끝나지 않는다):
- 세션 종료 API(`end_session`)를 부르면 그 세션
- 새 상담을 시작하면 그 사용자의 이전 세션들 (재방문 때 바로 맥락이 반영되게)
- `process_ended_sessions` 관리 명령(cron 하루 1회): 위에서 빠진 건, 실패한 건, 오래 멈춘(`MEMORY_IDLE_HOURS`) 세션

앞의 둘은 응답을 돌려준 뒤 작업 스레드에서 돈다 (`submit`). 세션마다 `memory_cursor`(처리한 마지막 메시지 id)를
두어, 멈췄던 세션이 이어지면 그 뒤 메시지만 다시 본다. 같은 세션을 두 곳에서 동시에 처리하지 않도록
`memory_status`를 조건부 UPDATE로 "running"으로 바꾼 쪽만 처리한다.

처리 순서: 메모리가 꺼져 있으면 기억하지 않고 커서만 넘긴다 → 소형 LLM 구조화 출력(사실 0~5개 + 한 줄 요약) →
민감정보 필터(`core.memory.sensitive_reason`) → 사주 용어가 들어간 항목은 사주 의존으로 표시 → 임베딩해 저장.
"""

from __future__ import annotations

import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from django.conf import settings
from django.db import connections, transaction
from django.db.models import F, Max, Q
from django.utils import timezone
from pydantic import BaseModel

from agents.prompts import load_prompt
from core import memory as store
from core.models import ConversationMessage, ConversationSession
from core.saju import ensure_analysis
from core.usage import record_usage, service_cap_reached
from llm import gateway
from saju_engine.tables import STEMS

logger = logging.getLogger(__name__)

MAX_MESSAGES = 30  # 한 번에 읽는 최근 메시지 수
USER_CHARS = 500
ASSISTANT_CHARS = 300  # 답변은 길고 기억할 사실이 거의 없어 앞부분만 넘긴다
KNOWN_LIMIT = 30  # 중복을 피하려고 프롬프트에 넣는 기존 기억 수
STUCK_AFTER = timedelta(minutes=30)  # running인 채로 이보다 오래되면 죽은 작업으로 본다
RETRY_FAILED_FOR = timedelta(days=7)  # 실패한 세션을 다시 시도하는 기간

# 이런 낱말이 들어간 기억은 사주 해석에 기댄다 (LLM이 표시를 빠뜨려도 코드가 붙인다).
# 일상어와 겹치는 것은 뺀다: "상관없이", "임금(월급)". 잘못 붙어도 일간이 바뀔 때 검색에서 빠질 뿐이다.
SAJU_TERMS = re.compile(
    r"(일간|일주|사주|명식|팔자|십성|오행|대운|세운|월운|신강|신약|용신|비견|겁재|식신|상관(?!없|\s*없)|편재|정재|"
    r"편관|정관|편인|정인|(?!임금)[갑을병정무기경신임계][목화토금수]|[" + "".join(STEMS) + r"])"
)


class MemoryFact(BaseModel):
    text: str
    saju_dependent: bool


class MemoryOutput(BaseModel):
    """LLM 구조화 출력. OpenAI strict 모드라 기본값 없이 모든 칸을 받는다."""

    facts: list[MemoryFact]
    summary: str | None
    summary_saju_dependent: bool


# ── 처리 ────────────────────────────────────────────────────────────────
def _claim(session_id: str) -> bool:
    now = timezone.now()
    free = ~Q(memory_status="running") | Q(memory_updated_at__lt=now - STUCK_AFTER)
    claimed = ConversationSession.objects.filter(free, id=session_id).update(
        memory_status="running", memory_updated_at=now
    )
    return claimed == 1


def _finish(session_id: str, status: str, cursor: int | None = None) -> None:
    fields = {"memory_status": status, "memory_updated_at": timezone.now()}
    if cursor is not None:
        fields["memory_cursor"] = cursor
    ConversationSession.objects.filter(id=session_id).update(**fields)


def _clip(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit] + "…"


def _items(out: MemoryOutput, names: set[str]) -> tuple[list[tuple[str, str, bool]], list[str]]:
    """LLM 출력 → 저장할 (kind, text, saju_dependent) 목록과 버린 이유."""
    items, dropped = [], []
    candidates = [("fact", f.text, f.saju_dependent) for f in out.facts[:5]]
    if out.summary:
        candidates.append(("summary", out.summary, out.summary_saju_dependent))
    for kind, text, dependent in candidates:
        text = _clip(text.strip().strip("\"'“”-· "), store.MAX_TEXT)
        if not text:
            continue
        reason = store.sensitive_reason(text, names)
        if reason:
            dropped.append(reason)
            continue
        items.append((kind, text, dependent or bool(SAJU_TERMS.search(text))))
    return items, dropped


def process_session(session_id: str) -> str:
    """세션 하나를 처리한다. 결과: done | skipped | failed | deferred(LLM을 지금 쓸 수 없음) | busy(다른 곳에서 처리 중).

    예상하지 못한 오류는 세션을 failed로 표시한 뒤 다시 올린다 (running으로 남지 않게).
    """
    if not _claim(session_id):
        return "busy"
    try:
        return _process(session_id)
    except Exception:
        _finish(session_id, "failed")
        raise


def _process(session_id: str) -> str:
    session = ConversationSession.objects.select_related("user", "category", "reading").get(id=session_id)
    rows = list(
        ConversationMessage.objects.filter(
            session=session, id__gt=session.memory_cursor, is_deleted=False, role__in=("user", "assistant")
        )
        .order_by("-id")
        .values("id", "role", "content")[:MAX_MESSAGES]
    )[::-1]
    last_id = max((r["id"] for r in rows), default=session.memory_cursor)

    if not store.is_enabled(session.user_id) or not any(r["role"] == "user" for r in rows):
        _finish(session_id, "skipped", last_id)
        return "skipped"
    if not gateway.llm_enabled() or service_cap_reached():
        _finish(session_id, "pending")  # 커서를 넘기지 않는다: LLM을 쓸 수 있게 되면 cron이 다시 처리
        return "deferred"

    raw = ensure_analysis(session.reading) if session.reading else None
    context = {
        "today": timezone.localdate(),
        "category": session.category.label,
        "known": list(
            store.UserMemory.objects.filter(user_id=session.user_id).values_list("text", flat=True)[
                :KNOWN_LIMIT
            ]
        ),
        "messages": [
            {
                "role": r["role"],
                "content": _clip(r["content"], USER_CHARS if r["role"] == "user" else ASSISTANT_CHARS),
            }
            for r in rows
        ],
    }
    with gateway.message_budget() as budget:
        try:
            out, model = gateway.generate_structured(load_prompt("memory", "write"), MemoryOutput, **context)
        except Exception:
            logger.exception("memory_writer: LLM failed (session=%s)", session_id)
            _finish(session_id, "failed")
            return "failed"
        finally:
            record_usage(budget.usage())

    items, dropped = _items(out, store.known_names(session.user))
    try:
        with transaction.atomic():
            if not store.is_enabled(session.user_id):  # 처리하는 사이에 메모리를 껐다
                _finish(session_id, "skipped", last_id)
                return "skipped"
            created = store.save_memories(
                session.user,
                session,
                items,
                config_hash=(raw or {}).get("config_hash", ""),
                day_master=(raw or {}).get("day_master", ""),
            )
            _finish(session_id, "done", last_id)
    except Exception:
        logger.exception("memory_writer: save failed (session=%s)", session_id)
        _finish(session_id, "failed")
        return "failed"
    logger.info(
        "memory_writer: session=%s model=%s saved=%d dropped=%s", session_id, model, len(created), dropped
    )
    return "done"


# ── 처리할 세션 고르기 ──────────────────────────────────────────────────
def _with_last_message(qs):
    return qs.annotate(
        last_id=Max("messages__id", filter=Q(messages__is_deleted=False)),
        last_at=Max("messages__created_at", filter=Q(messages__is_deleted=False)),
    ).filter(last_id__gt=F("memory_cursor"))


def unprocessed(user_id: int | None = None):
    """아직 기억으로 옮기지 않은 메시지가 있는 세션 (처리 중인 것은 뺀다)."""
    qs = ConversationSession.objects.exclude(memory_status="running")
    if user_id is not None:
        qs = qs.filter(user_id=user_id)
    return _with_last_message(qs)


def due_sessions(now=None) -> list[str]:
    """cron이 처리할 세션: 끝났거나 오래 멈춘 세션, 대기·실패(최근)·멈춘 작업."""
    now = now or timezone.now()
    idle = now - timedelta(hours=settings.MEMORY_IDLE_HOURS)
    ready = Q(status="ENDED") | Q(last_at__lt=idle) | Q(memory_status="pending")
    retry_ok = ~Q(memory_status="failed") | Q(memory_updated_at__gte=now - RETRY_FAILED_FOR)
    fresh = list(unprocessed().filter(ready & retry_ok).order_by("last_at").values_list("id", flat=True))
    stuck = list(
        _with_last_message(
            ConversationSession.objects.filter(
                memory_status="running", memory_updated_at__lt=now - STUCK_AFTER
            )
        ).values_list("id", flat=True)
    )
    return fresh + [s for s in stuck if s not in fresh]


# ── 백그라운드 실행 ─────────────────────────────────────────────────────
_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="memory")


def _run(session_ids: list[str]) -> None:
    try:
        for sid in session_ids:
            try:
                process_session(sid)
            except Exception:
                logger.exception("memory_writer: session %s", sid)
    finally:
        connections.close_all()  # 이 작업 스레드의 DB 연결


def submit(session_ids: list[str]) -> None:
    """응답을 돌려준 뒤(트랜잭션이 커밋된 뒤) 작업 스레드에서 처리한다. 대기 표시는 바로 남긴다."""
    if not session_ids:
        return
    ConversationSession.objects.filter(id__in=session_ids).exclude(memory_status="running").update(
        memory_status="pending", memory_updated_at=timezone.now()
    )
    if settings.MEMORY_WRITE_ON_END:
        transaction.on_commit(lambda: _POOL.submit(_run, list(session_ids)))


def on_session_end(session: ConversationSession) -> None:
    if store.is_enabled(session.user_id):
        submit([session.id])


def on_new_session(user_id: int, new_session_id: str) -> None:
    """새 상담을 열면 이전 세션들에서 아직 기억하지 않은 대화를 처리한다."""
    if store.is_enabled(user_id):
        submit(list(unprocessed(user_id).exclude(id=new_session_id).values_list("id", flat=True)[:5]))

"""F5 상담 메모리 저장소 (`mem_user`, design.md 5.1, features.md F5).

- **켜기·끄기** (`is_enabled`, `set_enabled`): 기본은 꺼짐. 꺼져 있으면 새로 기억하지도, 상담에 쓰지도 않는다.
- **검색** (`search_memories`): `user_id`가 **필수 키워드 인자**라 빠뜨릴 수 없다 (다른 사람의 기억이 섞이면 개인정보
  사고). 사주에 기대는 기억은 만들 때의 일간이 지금 일간과 같을 때만 쓴다. 지금 일간을 모르면 쓰지 않는다.
- **민감정보 필터** (`sensitive_reason`): MemoryWriter 프롬프트가 먼저 거르고, 저장 직전에 코드로 한 번 더 거른다.
  연락처·이메일·주민번호·계좌·주소 링크, 진단명, 등록한 사람 이름이 들어간 항목은 고치지 않고 통째로 버린다.
- **보관** (`purge_expired`): 마지막 상담 후 1년이 지나면 그 사용자의 기억을 지운다.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import timedelta

import numpy as np
from django.conf import settings
from django.db import connection, transaction
from django.db.models import Max
from django.utils import timezone

from .models import ConversationSession, MemorySetting, SajuReading, UserMemory

logger = logging.getLogger(__name__)

MAX_TEXT = 200


# ── 켜기·끄기 ───────────────────────────────────────────────────────────
def is_enabled(user_id: int) -> bool:
    return MemorySetting.objects.filter(user_id=user_id, enabled=True).exists()


def has_memories(user_id: int) -> bool:
    """상담에 기억을 쓸 수 있는가: 메모리를 켰고, 기억이 하나라도 있다."""
    return is_enabled(user_id) and UserMemory.objects.filter(user_id=user_id).exists()


def set_enabled(user, enabled: bool) -> MemorySetting:
    """켜면 그 전의 대화는 기억하지 않는다: 모든 세션의 처리 위치(memory_cursor)를 지금 마지막 메시지로 옮긴다."""
    with transaction.atomic():
        setting, _ = MemorySetting.objects.select_for_update().get_or_create(user=user)
        if enabled and not setting.enabled:
            setting.enabled_at = timezone.now()
            last = (
                ConversationSession.objects.filter(user=user)
                .annotate(last_id=Max("messages__id"))
                .values_list("id", "last_id")
            )
            for sid, last_id in last:
                if last_id:
                    ConversationSession.objects.filter(id=sid).update(memory_cursor=last_id)
        setting.enabled = enabled
        setting.save()
    return setting


# ── 검색 ────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class FoundMemory:
    id: int
    kind: str
    text: str
    score: float


def usable(qs, day_master: str | None):
    """지금 쓸 수 있는 기억: 사주와 무관한 것 + (일간을 알면) 같은 일간 때 만든 사주 기억."""
    from django.db.models import Q

    keep = Q(saju_dependent=False)
    if day_master:
        keep |= Q(saju_dependent=True, day_master=day_master)
    return qs.filter(keep)


def search_memories(
    *,
    user_id: int,
    day_master: str | None,
    query: str | None = None,
    vector: np.ndarray | None = None,
    embedder=None,
    k: int = 3,
) -> list[FoundMemory]:
    """그 사용자의 기억 중 질문과 가까운 k개. `user_id`는 반드시 넘겨야 한다 (기본값 없음).

    query 대신 이미 임베딩한 vector를 넘길 수 있다 (Retriever가 지식 검색어와 한 번에 임베딩). 그때는 그 벡터를
    만든 embedder도 넘긴다 — 같은 임베딩으로 저장한 기억만 비교할 수 있다.
    """
    if not isinstance(user_id, int) or isinstance(user_id, bool) or user_id <= 0:
        raise ValueError("search_memories: user_id가 필요하다")
    if vector is None and query is None:
        raise ValueError("search_memories: query나 vector가 필요하다")
    if embedder is None:
        from rag.embeddings import get_embedder

        embedder = get_embedder()
    rows = usable(UserMemory.objects.filter(user_id=user_id, embedder=embedder.name), day_master)
    if not rows.exists():
        return []
    if vector is None:
        vector = embedder.embed([query])[0]
    if connection.vendor == "postgresql":
        from pgvector.django import CosineDistance

        found = (
            rows.annotate(distance=CosineDistance("embedding", list(map(float, vector))))
            .order_by("distance", "-created_at")
            .values_list("id", "kind", "text", "distance")[:k]
        )
        return [FoundMemory(i, kind, text, round(1.0 - float(d), 5)) for i, kind, text, d in found]
    # SQLite(로컬·테스트): 한 사용자의 기억은 많아야 수백 개라 메모리에서 계산한다
    items = list(rows.values_list("id", "kind", "text", "embedding"))
    sims = np.array([np.asarray(e, dtype=np.float32) for *_, e in items]) @ np.asarray(
        vector, dtype=np.float32
    )
    order = np.argsort(-sims, kind="stable")[:k]
    return [FoundMemory(items[i][0], items[i][1], items[i][2], round(float(sims[i]), 5)) for i in order]


# ── 민감정보 ────────────────────────────────────────────────────────────
_PATTERNS = [
    (re.compile(r"01[016789][-\s.]?\d{3,4}[-\s.]?\d{4}"), "연락처"),
    (re.compile(r"\d{2,4}[-\s.]\d{3,4}[-\s.]\d{4}"), "연락처"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "이메일"),
    (re.compile(r"\d{6}\s*-\s*[1-4]\d{6}"), "주민등록번호"),
    (re.compile(r"\d{3,6}-\d{2,6}-\d{2,8}"), "계좌·번호"),
    (re.compile(r"https?://|www\.", re.IGNORECASE), "주소 링크"),
    (re.compile(r"\d{7,}"), "긴 번호"),
    (re.compile(r"(?:카톡|카카오톡|인스타|텔레그램)\s*(?:아이디|ID)", re.IGNORECASE), "연락처"),
]
# 건강 진단명 (features.md F5 "기억하지 않는 것"). 생활 고민("잠을 잘 못 잔다")은 남기고 병명은 버린다.
_DIAGNOSES = re.compile(
    r"((?:위|폐|간|췌장|대장|유방|갑상선|자궁|전립선|피부|혈액)암|암\s*(?:진단|수술|치료|투병|환자|판정)|백혈병|종양|"
    r"우울증|조울증|양극성|공황장애|불안장애|강박증|조현병|ADHD|자폐|치매|파킨슨|뇌졸중|"
    r"당뇨|고혈압|갑상선|디스크|난임|불임|임신|HIV|에이즈|간염|결핵|섭식장애|거식증|폭식증|"
    r"진단|처방|복용|약을\s*먹)",
    re.IGNORECASE,
)


def sensitive_reason(text: str, names: set[str]) -> str | None:
    """기억하면 안 되는 내용이면 그 이유, 아니면 None. 고쳐 쓰지 않고 항목을 버린다."""
    for pattern, reason in _PATTERNS:
        if pattern.search(text):
            return reason
    if _DIAGNOSES.search(text):
        return "건강 진단"
    for name in names:
        if name and name in text:
            return "이름"
    return None


def known_names(user) -> set[str]:
    """그 사용자가 등록한 이름들 (내 사주·함께 볼 사람)과 아이디. 두 글자 이상만 본다 (한 글자는 오탐이 많다)."""
    names = {n.strip() for n in SajuReading.objects.filter(user=user).values_list("name", flat=True)}
    names.add(user.get_username())
    return {n for n in names if len(n) >= 2}


# ── 저장 ────────────────────────────────────────────────────────────────
def _normalized(text: str) -> str:
    return re.sub(r"[\s.,!?·~]+", "", text)


def save_memories(
    user,
    session: ConversationSession | None,
    items: list[tuple[str, str, bool]],
    *,
    config_hash: str,
    day_master: str,
) -> list[UserMemory]:
    """(kind, text, saju_dependent) 목록을 임베딩해 저장한다. 같은 내용이 이미 있으면 건너뛰고, 사용자당 상한을
    넘으면 오래된 것부터 지운다."""
    from rag.embeddings import get_embedder

    existing = {_normalized(t) for t in UserMemory.objects.filter(user=user).values_list("text", flat=True)}
    fresh: list[tuple[str, str, bool]] = []
    for kind, text, dependent in items:
        text = " ".join(text.split())[:MAX_TEXT]
        key = _normalized(text)
        if text and key not in existing:
            existing.add(key)
            fresh.append((kind, text, dependent))
    if not fresh:
        return []
    embedder = get_embedder()
    vectors = embedder.embed([t for _, t, _ in fresh])
    with transaction.atomic():
        created = UserMemory.objects.bulk_create(
            [
                UserMemory(
                    user=user,
                    session=session,
                    kind=kind,
                    text=text,
                    saju_dependent=dependent,
                    config_hash=config_hash,
                    day_master=day_master,
                    embedder=embedder.name,
                    embedding=list(map(float, vec)),
                )
                for (kind, text, dependent), vec in zip(fresh, vectors, strict=True)
            ]
        )
        overflow = UserMemory.objects.filter(user=user).order_by("-created_at", "-id")[
            settings.MEMORY_MAX_PER_USER :
        ]
        UserMemory.objects.filter(id__in=list(overflow.values_list("id", flat=True))).delete()
    return created


# ── 보관 기간 ───────────────────────────────────────────────────────────
def purge_expired(now=None) -> int:
    """마지막 상담(가장 최근 세션 시작) 후 보관 기간이 지난 사용자의 기억을 모두 지운다. 지운 개수."""
    now = now or timezone.now()
    cutoff = now - timedelta(days=settings.MEMORY_RETENTION_DAYS)
    stale_users = (
        UserMemory.objects.values("user_id")
        .annotate(last_session=Max("user__conversation_sessions__started_at"), last_memory=Max("created_at"))
        .filter(last_memory__lt=cutoff)
        .values_list("user_id", "last_session")
    )
    users = [uid for uid, last in stale_users if last is None or last < cutoff]
    if not users:
        return 0
    deleted, _ = UserMemory.objects.filter(user_id__in=users).delete()
    logger.info("memory: 보관 기간이 지난 기억 %d개 삭제 (사용자 %d명)", deleted, len(users))
    return deleted

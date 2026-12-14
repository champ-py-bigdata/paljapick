"""상담 메시지 한 번(질문 → 답변)의 시작과 저장. 비스트리밍 `/messages`와 스트리밍 `/api/v2/chat/<sid>/stream`이
같은 검사·저장 규칙을 쓰도록 한곳에 둔다.

- `start_turn`: 입력 검사 → 세션 주인·열림 확인 → 하루 한도·서비스 상한 → 질문 저장 → 그래프 입력 상태.
- `finish_turn`: 그래프 결과(또는 실패)로 답변 메시지·근거 카드·실행 기록을 저장하고 사용량을 기록한다.
  응답 JSON(비스트리밍)과 `done` 이벤트(스트리밍)에 같은 값을 쓴다.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from django.conf import settings

from agents import judge
from agents.cards import knowledge_cards, saju_basis
from agents.graph import initial_state, trace_of
from agents.state import ConsultState

from . import eval_candidates
from .limits import daily_limit_reached, remaining_today
from .markdown import render as render_markdown
from .models import ConversationMessage, ConversationSession
from .partner import dialog
from .usage import SERVICE_LIMIT_REPLY, record_usage, service_cap_reached

logger = logging.getLogger(__name__)

FALLBACK_REPLY = "지금은 답변을 생성할 수 없어요. 잠시 후 다시 시도해 주세요."
LIMIT_REPLY = "오늘 보낼 수 있는 메시지를 모두 사용했어요. 내일 다시 이야기해요."
MAX_MESSAGE_CHARS = 2000


@dataclass(eq=False)
class TurnError(Exception):
    code: str
    message: str
    status: int = 400
    extra: dict = field(default_factory=dict)


def read_message(body: dict | None) -> str:
    if body is None:
        raise TurnError("invalid_json", "요청 형식이 올바르지 않습니다.")
    text = str(body.get("message") or body.get("content") or "").strip()
    if not text:
        raise TurnError("empty_message", "메시지를 입력해 주세요.")
    if len(text) > MAX_MESSAGE_CHARS:
        raise TurnError("too_long", f"메시지는 {MAX_MESSAGE_CHARS}자 이하로 보내 주세요.")
    return text


def start_turn(user, sid: str, text: str, *, streaming: bool) -> tuple[ConversationSession, ConsultState]:
    session = (
        ConversationSession.objects.filter(id=sid, user=user, status="OPEN")
        .select_related("category", "reading")
        .first()
    )
    if not session:
        raise TurnError("invalid_session", "종료되었거나 없는 상담 세션입니다.")
    if daily_limit_reached(user):
        raise TurnError("daily_limit", LIMIT_REPLY, status=429)
    if service_cap_reached():
        raise TurnError("service_limit", SERVICE_LIMIT_REPLY, status=429)

    ConversationMessage.objects.create(session=session, role="user", content=text)
    history = list(
        dialog(session.messages.filter(is_deleted=False))  # F8 안내 메시지는 LLM에 보내지 않는다
        .order_by("-created_at")
        .values("role", "content")[: settings.CHAT_HISTORY_LIMIT]
    )[::-1]
    state = initial_state(
        session_id=session.id,
        user_id=user.id,
        reading_id=session.reading_id,
        session_category=session.category.key,
        user_message=text,
        history=history[:-1],  # 방금 저장한 질문은 user_message로 따로 넘긴다
        streaming=streaming,
        partner_reading_id=session.partner_reading_id,  # F8 함께 보는 사람
    )
    return session, state


def finish_turn(
    session: ConversationSession,
    user,
    result: ConsultState | None,
    error: BaseException | None = None,
    *,
    timing: dict | None = None,
) -> tuple[ConversationMessage, dict]:
    """답변을 저장하고 화면에 줄 값을 돌려준다. 그래프가 실패했으면(result=None) 안내 문구를 저장한다.
    실패해도 이미 부른 LLM 호출은 비용·하루 상한에 들어가야 하므로 예외에 붙은 사용량을 기록한다."""
    cards: dict = {}
    trace: dict = {}
    if result is not None:
        ai_text = (result.get("answer") or "").strip() or FALLBACK_REPLY
        model = (result.get("answer_model") or "")[:50]
        route = result.get("route")
        # F4 근거 카드: 사주 근거는 엔진 값, 지식 근거는 답변이 [n]으로 인용한 조각 (번호 그대로)
        # F8: 함께 보는 사람에 관한 답변이면 궁합 근거(두 사주 비교)도
        compat = result.get("compat") if route and route.about_partner else None
        cards = {
            "saju": saju_basis(
                result.get("saju"), result.get("luck"), ai_text, route.intent if route else None, compat
            ),
            "knowledge": knowledge_cards(result.get("evidence") or [], ai_text),
            "suggestions": list(result.get("suggestions") or []),
        }
        trace = trace_of(result)
        record_usage(result.get("llm_usage"))
    else:
        ai_text, model = FALLBACK_REPLY, "fallback"
        record_usage(getattr(error, "llm_usage", None))
    if timing:
        trace["timing"] = timing

    reply = ConversationMessage.objects.create(
        session=session, role="assistant", content=ai_text, model=model, trace=trace, cards=cards
    )
    eval_candidates.record_for_message(
        reply
    )  # 교정·재작성·(비스트리밍) LLM 판정 문제가 있었으면 평가셋 후보로
    if result is not None and result.get("streaming"):
        route = result.get("route")
        if judge.enabled() and judge.should_judge(ai_text, model, route.intent if route else None):
            judge.submit(reply.id)  # 이미 보낸 답변이라 기다리지 않고 판정한다
    payload = {
        "message_id": reply.id,
        "reply": ai_text,
        "html": render_markdown(ai_text),
        "model": model,
        "saju_basis": cards.get("saju", []),
        "evidence": cards.get("knowledge", []),
        "suggestions": cards.get("suggestions", []),
        "remaining_today": remaining_today(user),
    }
    return reply, payload

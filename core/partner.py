"""F8 궁합: 상담에 함께 볼 사람을 불러오고 빼기, 그 사람을 지울 때 함께 지울 것 (features.md F8).

- 불러올 수 있는 사람: 같은 사용자가 등록한 함께 볼 사람(`target_type=OTHER`)이고, 등록할 때 본인 동의를 확인한 경우만.
- 불러오거나 빼면 대화에 안내 메시지(`role="system"`)를 남긴다. 불러올 때는 두 명식을 나란히 보여 주는 카드를 함께
  저장해, 대화를 다시 열어도 그 자리에 보인다. 안내 메시지는 LLM에 보내는 대화 이력에 넣지 않는다 (`dialog`).
- 지우기: 그 사람을 한 번이라도 불러온 상담과, 그 상담에서 만든 기억을 함께 지운다. 상담 내용에 그 사람 이야기가
  있어서다 (개인정보처리방침 "지우면 그 사람으로 나눈 상담도 함께 지워요").
"""

from __future__ import annotations

from dataclasses import dataclass

from django.db import transaction
from django.db.models import Q, QuerySet

from agents.compat import pair_card

from .models import ConversationMessage, ConversationSession, SajuReading, UserMemory

DIALOG_ROLES = ("user", "assistant")


def dialog(qs: QuerySet[ConversationMessage]) -> QuerySet[ConversationMessage]:
    """질문과 답변만 (안내 메시지 빼고). LLM에 보내는 이력·미리 보기에 쓴다."""
    return qs.filter(role__in=DIALOG_ROLES)


@dataclass(eq=False)
class PartnerError(Exception):
    code: str
    message: str
    status: int = 400


def display_name(reading: SajuReading) -> str:
    return reading.name or "함께 볼 사람"


def candidates(user) -> QuerySet[SajuReading]:
    """+ 메뉴에 보이는 사람: 이 사용자가 등록하고 동의를 확인한 함께 볼 사람."""
    return SajuReading.objects.filter(user=user, target_type="OTHER", consent_at__isnull=False)


def set_partner(session: ConversationSession, reading_id: int | None) -> ConversationMessage | None:
    """상담에 사람을 불러오거나(reading_id) 뺀다(None). 바뀐 게 없으면 None, 바뀌었으면 남긴 안내 메시지."""
    if session.status != "OPEN":
        raise PartnerError("session_closed", "끝난 상담에는 사람을 불러올 수 없어요.", 409)
    if reading_id is None:
        current = session.partner_reading
        if current is None:
            return None
        with transaction.atomic():
            session.partner_reading = None
            session.save(update_fields=["partner_reading"])
            return ConversationMessage.objects.create(
                session=session,
                role="system",
                content=f"{display_name(current)}님을 이 상담에서 뺐어요.",
                cards={"partner": {"action": "off", "name": display_name(current)}},
            )

    reading = candidates(session.user).filter(id=reading_id).first()
    if reading is None:
        raise PartnerError("invalid_partner", "불러올 수 없는 사람이에요.", 404)
    if session.partner_reading_id == reading.id:
        return None
    card = pair_card(session.reading, reading)
    if card is None:
        raise PartnerError("no_facts", "사주를 계산할 수 없는 출생 정보예요.", 409)
    with transaction.atomic():
        session.partner_reading = reading
        session.save(update_fields=["partner_reading"])
        session.partners_used.add(reading)
        return ConversationMessage.objects.create(
            session=session,
            role="system",
            content=f"{display_name(reading)}님과 함께 보기 시작했어요.",
            cards={"partner": {"action": "on", "name": display_name(reading)}, "pair": card},
        )


def sessions_with(reading: SajuReading) -> QuerySet[ConversationSession]:
    """이 사람을 불러온 적이 있는 상담 (예전 방식으로 이 사람의 사주로 열린 상담 포함)."""
    return ConversationSession.objects.filter(
        Q(partners_used=reading) | Q(partner_reading=reading) | Q(reading=reading), user=reading.user
    ).distinct()


def delete_partner(reading: SajuReading) -> int:
    """함께 볼 사람을 지운다. 그 사람을 불러온 상담과 그 상담에서 만든 기억도 지운다. 지운 상담 수."""
    with transaction.atomic():
        session_ids = list(sessions_with(reading).values_list("id", flat=True))
        UserMemory.objects.filter(user=reading.user, session_id__in=session_ids).delete()
        ConversationSession.objects.filter(id__in=session_ids).delete()
        reading.delete()
    return len(session_ids)

"""사용량 제한 (platform.md 4장). Redis 없이 DB 카운트로 구현한다."""

from datetime import datetime, time

from django.conf import settings
from django.utils import timezone

from .models import ConversationMessage


def _today_start():
    now = timezone.localtime()
    return timezone.make_aware(datetime.combine(now.date(), time.min), now.tzinfo)


def messages_sent_today(user) -> int:
    return ConversationMessage.objects.filter(
        session__user=user, role="user", created_at__gte=_today_start()
    ).count()


def daily_limit_for(user) -> int:
    """하루 질문 상한: 체험 계정 20건, 일반 50건 (platform.md 4장)."""
    from .trial import is_trial

    return settings.TRIAL_DAILY_MESSAGE_LIMIT if is_trial(user) else settings.DAILY_MESSAGE_LIMIT


def daily_limit_reached(user) -> bool:
    return messages_sent_today(user) >= daily_limit_for(user)


def remaining_today(user) -> int:
    """오늘 더 보낼 수 있는 질문 수 (상담 화면 입력창 아래에 보여 준다)."""
    return max(0, daily_limit_for(user) - messages_sent_today(user))

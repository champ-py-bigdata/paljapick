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


def daily_limit_reached(user) -> bool:
    return messages_sent_today(user) >= settings.DAILY_MESSAGE_LIMIT

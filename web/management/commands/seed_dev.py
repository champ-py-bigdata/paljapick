"""로컬 개발용 계정과 예시 데이터를 만든다. DEBUG일 때만 동작한다.

uv run python manage.py seed_dev
"""

import uuid
from datetime import date, time

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from core.models import Category, ConversationMessage, ConversationSession, SajuReading
from web.utils import apply_stub_analysis

DEV_USERNAME = "devuser"
DEV_PASSWORD = "dev-only-Paljapick-2026"  # noqa: S105 — 로컬 개발 DB 전용


class Command(BaseCommand):
    help = "로컬 개발용 계정(devuser)과 예시 사주·상담 기록을 만든다."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_dev는 DEBUG=True(로컬 개발)에서만 실행할 수 있습니다.")

        User = get_user_model()
        user, created = User.objects.get_or_create(
            username=DEV_USERNAME, defaults={"email": "dev@example.com"}
        )
        user.set_password(DEV_PASSWORD)
        user.save()

        if not SajuReading.objects.filter(user=user).exists():
            reading = SajuReading.objects.create(
                user=user,
                calendar_type="SOLAR",
                birth_date_input=date(1998, 4, 17),
                birth_time_input=time(9, 30),
            )
            apply_stub_analysis(reading)
            session = ConversationSession.objects.create(
                id=str(uuid.uuid4()), user=user, category=Category.objects.get(key="CAREER"), reading=reading
            )
            ConversationMessage.objects.create(
                session=session, role="user", content="올해 이직해도 괜찮을까?"
            )
            ConversationMessage.objects.create(
                session=session, role="assistant", content="데모 응답: (LLM 없이) 통합 경로 확인용입니다."
            )

        self.stdout.write(
            self.style.SUCCESS(f"{'생성' if created else '갱신'}: {DEV_USERNAME} (비밀번호는 이 파일 참고)")
        )

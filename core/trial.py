"""체험 계정 (platform.md 3장 "체험 계정", 4장 "데모 운영 규칙").

- "체험해 보기" → 예시 사주 4개 중 하나를 고르면, 그 사주가 든 임시 계정으로 바로 로그인한다. 가입·개인정보 입력 없음.
- 하루 질문 `TRIAL_DAILY_MESSAGE_LIMIT`(20)건, 새 사주 등록은 막는다 (체험에서 실제 출생 정보를 받지 않기 위해).
- `TRIAL_DAYS`(7)일 뒤 계정과 사주·상담 기록을 모두 지운다. `manage.py purge_trials`(cron)와 함께, 새 체험 계정을
  만들 때마다 만료된 것을 먼저 지워서 cron이 없어도 쌓이지 않는다.
- 남용 막기: 같은 IP에서 하루 `TRIAL_PER_IP_PER_DAY`개, 서비스 전체 하루 `TRIAL_CREATE_PER_DAY`개까지.
  IP는 그대로 저장하지 않고 SECRET_KEY로 HMAC한 값만 남긴다.
- 비밀번호는 쓸 수 없게 둔다 (`set_unusable_password`). 로그아웃하면 다시 들어올 수 없다.

예시 사주는 지어낸 생년월일이다. 실제 인물과 관계없다.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
from dataclasses import dataclass
from datetime import date, time, timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from .models import SajuReading, TrialAccount
from .saju import apply_analysis

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Sample:
    key: str
    glyph: str  # 고르는 카드의 도장 글자
    title: str
    desc: str
    birth_date: date
    birth_time: time | None
    gender: str


SAMPLES: tuple[Sample, ...] = (
    Sample(
        "spring",
        "春",
        "봄에 태어난 직장인",
        "이직을 고민하는 5년 차 · 1994년 4월 12일 오전 8시 20분",
        date(1994, 4, 12),
        time(8, 20),
        "F",
    ),
    Sample(
        "summer",
        "夏",
        "여름에 태어난 대학원생",
        "새 연애를 시작한 · 1999년 7월 28일 오후 2시",
        date(1999, 7, 28),
        time(14, 0),
        "M",
    ),
    Sample(
        "autumn",
        "秋",
        "가을에 태어난 창업 준비생",
        "돈과 진로가 함께 걱정인 · 1988년 10월 3일 밤 9시 40분",
        date(1988, 10, 3),
        time(21, 40),
        "M",
    ),
    Sample(
        "winter",
        "冬",
        "겨울에 태어난 프리랜서",
        "태어난 시각을 모르는 · 1991년 1월 15일 (시각 모름)",
        date(1991, 1, 15),
        None,
        "F",
    ),
)
SAMPLE_BY_KEY = {s.key: s for s in SAMPLES}


class TrialUnavailable(Exception):
    """지금은 체험 계정을 만들 수 없다. 메시지는 화면에 그대로 보여 준다."""


def ip_hash(ip: str | None) -> str:
    if not ip:
        return ""
    return hmac.new(settings.SECRET_KEY.encode(), ip.encode(), hashlib.sha256).hexdigest()[:32]


def trial_of(user) -> TrialAccount | None:
    if not getattr(user, "is_authenticated", False):
        return None
    try:
        return user.trial
    except TrialAccount.DoesNotExist:
        return None


def is_trial(user) -> bool:
    return trial_of(user) is not None


def purge_expired(now=None) -> int:
    """만료된 체험 계정을 사주·상담·피드백과 함께 지운다 (CASCADE). 지운 계정 수."""
    now = now or timezone.now()
    users = get_user_model().objects.filter(trial__expires_at__lte=now)
    count = users.count()
    if count:
        users.delete()
        logger.info("만료된 체험 계정 %d개 삭제", count)
    return count


def create_trial(sample_key: str, ip: str | None):
    """예시 사주가 든 체험 계정을 만든다. 반환: 사용자. TrialUnavailable: 고를 수 없는 예시·한도."""
    sample = SAMPLE_BY_KEY.get(sample_key)
    if sample is None:
        raise TrialUnavailable("예시 사주를 하나 골라 주세요.")

    purge_expired()
    since = timezone.now() - timedelta(days=1)
    hashed = ip_hash(ip)
    if hashed and (
        TrialAccount.objects.filter(ip_hash=hashed, created_at__gte=since).count()
        >= settings.TRIAL_PER_IP_PER_DAY
    ):
        raise TrialUnavailable(
            "이 곳에서 오늘 만들 수 있는 체험 계정을 모두 만들었어요. 내일 다시 찾아 주세요."
        )
    if TrialAccount.objects.filter(created_at__gte=since).count() >= settings.TRIAL_CREATE_PER_DAY:
        raise TrialUnavailable("오늘 준비한 체험 계정이 모두 나갔어요. 내일 다시 찾아 주세요.")

    User = get_user_model()
    now = timezone.now()  # 만든 시각과 만료 시각을 같은 기준으로
    with transaction.atomic():
        user = User(username=f"trial-{secrets.token_hex(5)}")
        user.set_unusable_password()
        user.save()
        reading = SajuReading.objects.create(
            user=user,
            target_type="SELF",
            calendar_type="SOLAR",
            birth_date_input=sample.birth_date,
            birth_time_input=sample.birth_time,
            gender=sample.gender,
            name=sample.title[:20],
        )
        apply_analysis(reading)
        TrialAccount.objects.create(
            user=user,
            sample=sample.key,
            ip_hash=hashed,
            created_at=now,
            expires_at=now + timedelta(days=settings.TRIAL_DAYS),
        )
    return user

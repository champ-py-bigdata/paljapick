"""서비스 전체 LLM 사용량: 하루 상한과 비용 기록 (platform.md 4장, design.md 10장 "메시지당 비용 실측").

- **하루 상한** (`service_cap_reached`): 오늘 공급자에 보낸 LLM 요청 수가 `SERVICE_DAILY_LLM_CALLS`를 넘으면
  새 상담 메시지를 받지 않는다. 예산을 정하기 전까지의 핵심 안전장치다. 0이면 끈다.
- **기록** (`record_usage`): 메시지 하나를 처리한 뒤 게이트웨이 예산의 사용량(`Budget.usage()`)을 날짜별 행에
  F() 더하기로 올린다. 동시에 들어온 요청끼리 값을 덮어쓰지 않는다.
- **비용**: 시도마다 실제로 답한 모델의 단가(`LLM_PRICES`, 100만 토큰당 USD)로 계산한 추정값.
  단가표에 없는 모델은 0으로 세고 경고를 남긴다 (리포트에서 "단가 없음"으로 보인다).

상한은 요청을 받기 전에 한 번 확인하므로, 마지막 몇 요청은 상한을 조금 넘을 수 있다 (메시지당 최대 호출 4회 ×
동시 요청 수). 정확한 차단보다 "하루 비용이 예상 밖으로 커지지 않게"가 목적이라 이 정도는 받아들인다.
"""

from __future__ import annotations

import logging
from decimal import Decimal

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone

from .models import DailyLlmUsage

logger = logging.getLogger(__name__)

SERVICE_LIMIT_REPLY = "오늘 서비스 전체 체험 한도가 다 찼어요. 내일 다시 찾아 주세요."
_MILLION = Decimal(1_000_000)


def today():
    return timezone.localdate()


def price_for(model: str | None) -> tuple[Decimal, Decimal] | None:
    """모델 이름 → (입력, 출력) 100만 토큰당 USD. 'openai:gpt-4o-mini'·'gpt-4o-mini-2024-07-18' 모두 받는다.

    가장 길게 맞는 접두어를 고른다 (gpt-4o-mini가 gpt-4o보다 먼저 맞도록).
    """
    if not model:
        return None
    name = model.split(":", 1)[-1].strip().lower()
    best = None
    for key in settings.LLM_PRICES:
        if name.startswith(key.lower()) and (best is None or len(key) > len(best)):
            best = key
    if best is None:
        return None
    pin, pout = settings.LLM_PRICES[best]
    return Decimal(str(pin)), Decimal(str(pout))


def attempt_cost(attempt: dict) -> Decimal | None:
    """시도 하나의 추정 비용. 단가를 모르면 None (토큰이 없는 실패 시도는 0)."""
    tin = attempt.get("input_tokens") or 0
    tout = attempt.get("output_tokens") or 0
    if not tin and not tout:
        return Decimal(0)
    price = price_for(attempt.get("model"))
    if price is None:
        return None
    return (price[0] * tin + price[1] * tout) / _MILLION


def usage_cost(usage: dict | None) -> tuple[Decimal, list[str]]:
    """`Budget.usage()` 하나의 추정 비용과 단가를 모르는 모델 목록."""
    total, unknown = Decimal(0), []
    for call in (usage or {}).get("detail") or []:
        for attempt in call.get("attempts") or []:
            cost = attempt_cost(attempt)
            if cost is None:
                unknown.append(str(attempt.get("model")))
            else:
                total += cost
    return total, sorted(set(unknown))


def record_usage(usage: dict | None, *, request: bool = True) -> None:
    """요청 하나의 LLM 사용량을 오늘 행에 더한다. LLM을 한 번도 부르지 않았으면(mock·규칙) 요청 수만 센다.

    `request=False`: 이미 센 요청에 딸린 호출 (스트리밍 답변의 사후 판정). 요청 수는 늘리지 않는다.

    기록 실패가 상담 답변을 막으면 안 되므로 예외는 로그만 남긴다.
    """
    usage = usage or {}
    cost, unknown = usage_cost(usage)
    if unknown:
        logger.warning("LLM 단가표에 없는 모델: %s (LLM_PRICES에 추가)", ", ".join(unknown))
    delta = {
        "requests": F("requests") + (1 if request else 0),
        "calls": F("calls") + int(usage.get("attempts") or 0),
        "input_tokens": F("input_tokens") + int(usage.get("input_tokens") or 0),
        "output_tokens": F("output_tokens") + int(usage.get("output_tokens") or 0),
        "cost_usd": F("cost_usd") + cost,
    }
    day = today()
    try:
        if not DailyLlmUsage.objects.filter(day=day).update(**delta):
            try:
                with transaction.atomic():
                    DailyLlmUsage.objects.create(day=day)
            except IntegrityError:
                pass  # 다른 요청이 먼저 만들었다
            DailyLlmUsage.objects.filter(day=day).update(**delta)
    except Exception:
        logger.exception("LLM 사용량 기록 실패")


def calls_today() -> int:
    return DailyLlmUsage.objects.filter(day=today()).values_list("calls", flat=True).first() or 0


def service_cap_reached() -> bool:
    cap = settings.SERVICE_DAILY_LLM_CALLS
    return cap > 0 and calls_today() >= cap

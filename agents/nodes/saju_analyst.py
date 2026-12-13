"""② SajuAnalyst (코드) — 사주 엔진 결과를 상태에 싣는다. 본인 계정의 사주만 읽는다."""

from datetime import date

from django.utils import timezone

from agents.nodes._stage import emit_stage
from agents.state import ConsultState, LuckPeriod, SajuFacts, TimeRef
from core.models import SajuReading
from core.saju import ensure_analysis
from saju_engine import SajuConfig, seun, wolun


def current_luck(raw: dict, today: date, *, with_month: bool = True) -> LuckPeriod:
    iso = today.isoformat()
    daeun = None
    for p in raw.get("daeun") or []:
        if p["start"] <= iso:
            daeun = p["pillar"]["text"]
    return LuckPeriod(
        year=today.year,
        month=today.month if with_month else None,
        daeun=daeun,
        seun=seun(today.year).text,
        wolun=wolun(today.year, today.month).text if with_month else None,
    )


def luck_for(raw: dict, today: date, time_ref: TimeRef | None) -> LuckPeriod:
    """질문 속 시기("내년", "2028년 3월")의 대운·세운·월운. 시기가 없으면 오늘 기준.

    연도만 있으면 그 해 가운데(7월)로 대운을 정하고 월운은 비운다. 달을 모르는데 월운을 말하면 틀린 사실이 되기 때문이다.
    """
    if not time_ref or not time_ref.year or not (1900 <= time_ref.year <= 2200):
        return current_luck(raw, today)
    if time_ref.month:
        return current_luck(raw, date(time_ref.year, time_ref.month, 15))
    if time_ref.year == today.year:
        return current_luck(raw, today)
    return current_luck(raw, date(time_ref.year, 7, 1), with_month=False)


POSITION_KO = {"year": "연", "month": "월", "day": "일", "hour": "시"}


def _relation_text(r: dict) -> str:
    """엔진의 합·충 기록을 한 줄로. 예: 천간합 연-월 甲己(토)"""
    a, b = (POSITION_KO.get(r.get(k), r.get(k)) for k in ("a", "b"))
    element = f"({r['element']})" if r.get("element") else ""
    return f"{r['kind']} {a}-{b} {r['chars']}{element}"


def facts_for(reading: SajuReading, raw: dict) -> SajuFacts:
    """저장된 엔진 결과(raw)에서 Counselor·Verifier가 쓰는 값만 옮긴다. F2 한 줄 풀이도 같이 쓴다."""
    return SajuFacts(
        reading_id=reading.id,
        name=reading.name,
        birth_date=reading.birth_date_input.isoformat(),
        birth_time=reading.birth_time_input.strftime("%H:%M") if reading.birth_time_input else None,
        calendar_type=reading.calendar_type,
        is_leap_month=reading.is_leap_month,
        gender=reading.gender,
        day_master=raw.get("day_master"),
        pillars={k: (raw[k] or {}).get("text") if raw.get(k) else None for k in POSITION_KO},
        pillar_ten_gods=raw.get("pillar_ten_gods"),
        strength=raw.get("strength"),
        relations=[_relation_text(r) for r in raw.get("relations") or []],
        elements=raw["elements"],
        ten_gods=raw["ten_gods"],
        summary=reading.summary_text,
        config_line=SajuConfig(**raw["config"]).describe(),
        is_stub=False,
    )


def saju_analyst(state: ConsultState) -> dict:
    emit_stage("saju")
    reading_id = state.get("reading_id")
    reading = (
        SajuReading.objects.filter(id=reading_id, user_id=state["user_id"]).first() if reading_id else None
    )
    if reading is None:
        return {"saju": None, "luck": None, "caveats": ["사주 정보 없음"]}

    raw = ensure_analysis(reading)
    if raw is None:
        return {"saju": None, "luck": None, "caveats": ["사주를 계산할 수 없는 출생 정보"]}

    facts = facts_for(reading, raw)
    return {
        "saju": facts,
        "luck": luck_for(raw, timezone.localdate(), state["route"].time_ref if state.get("route") else None),
        "caveats": list(raw.get("caveats") or []),
    }

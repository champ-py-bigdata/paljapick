"""② SajuAnalyst (코드) — 사주 엔진 결과를 상태에 싣는다. 본인 계정의 사주만 읽는다."""

from datetime import date

from django.utils import timezone

from agents.nodes._stage import emit_stage
from agents.state import ConsultState, LuckPeriod, SajuFacts
from core.models import SajuReading
from core.saju import ensure_analysis
from saju_engine import SajuConfig, seun, wolun


def current_luck(raw: dict, today: date) -> LuckPeriod:
    iso = today.isoformat()
    daeun = None
    for p in raw.get("daeun") or []:
        if p["start"] <= iso:
            daeun = p["pillar"]["text"]
    return LuckPeriod(
        year=today.year,
        daeun=daeun,
        seun=seun(today.year).text,
        wolun=wolun(today.year, today.month).text,
    )


POSITION_KO = {"year": "연", "month": "월", "day": "일", "hour": "시"}


def _relation_text(r: dict) -> str:
    """엔진의 합·충 기록을 한 줄로. 예: 천간합 연-월 甲己(토)"""
    a, b = (POSITION_KO.get(r.get(k), r.get(k)) for k in ("a", "b"))
    element = f"({r['element']})" if r.get("element") else ""
    return f"{r['kind']} {a}-{b} {r['chars']}{element}"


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

    facts = SajuFacts(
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
    return {
        "saju": facts,
        "luck": current_luck(raw, timezone.localdate()),
        "caveats": list(raw.get("caveats") or []),
    }

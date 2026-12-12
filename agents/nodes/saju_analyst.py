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

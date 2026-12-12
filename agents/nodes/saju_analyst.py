"""② SajuAnalyst (코드) — 지금은 SajuReading에 저장된 값을 그대로 읽는다. M1 끝에 saju_engine으로 바꾼다."""

from agents.nodes._stage import emit_stage
from agents.state import ConsultState, SajuFacts
from core.models import SajuReading


def config_line(reading: SajuReading) -> str:
    jasi = "야자시/조자시 적용" if reading.yajasi_split else "자시부터 다음 날"
    return f"30분 보정 · {jasi}"


def saju_analyst(state: ConsultState) -> dict:
    emit_stage("saju")
    reading_id = state.get("reading_id")
    reading = (
        SajuReading.objects.filter(id=reading_id, user_id=state["user_id"]).first() if reading_id else None
    )
    if reading is None:
        return {"saju": None, "caveats": ["사주 정보 없음"]}

    facts = SajuFacts(
        reading_id=reading.id,
        name=reading.name,
        birth_date=reading.birth_date_input.isoformat(),
        birth_time=reading.birth_time_input.strftime("%H:%M") if reading.birth_time_input else None,
        calendar_type=reading.calendar_type,
        is_leap_month=reading.is_leap_month,
        gender=reading.gender,
        elements=reading.elements_ratio,
        ten_gods=reading.ten_gods_ratio,
        summary=reading.summary_text,
        config_line=config_line(reading),
        is_stub=reading.is_stub,
    )
    caveats = [] if reading.birth_time_input else ["시주 미상"]
    return {"saju": facts, "caveats": caveats}

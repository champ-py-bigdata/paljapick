"""SajuReading ↔ 사주 엔진 연결.

calc_json["raw"]에 엔진 결과 전체(SajuFacts.to_json)를 저장하고, 캐시 키는 engine_version + config_hash다.
엔진 버전이나 설정이 바뀌면 화면·상담에서 읽을 때 다시 계산한다 (ensure_analysis).
"""

from __future__ import annotations

from saju_engine import ENGINE_VERSION, BirthInput, SajuConfig, SajuFacts, compute
from saju_engine.cities import CITIES, DEFAULT_CITY
from saju_engine.tables import ELEMENT_HANJA, ELEMENTS, STEM_ELEMENT

from .models import SajuReading

MODEL_VERSION = f"engine-{ENGINE_VERSION}"


SETTING_FIELDS = ["yajasi_split", "true_solar", "hap_transform", "johu_gungseong"]


def self_reading(user) -> SajuReading | None:
    """상담에 쓰는 "내 사주" (가장 최근에 등록한 본인 사주). 함께 볼 사람(OTHER)은 고르지 않는다."""
    return SajuReading.objects.filter(user=user, target_type="SELF").order_by("-created_at").first()


def _longitude(city: str) -> float | None:
    """서울·빈 값·모르는 도시는 None (엔진 기본 서울 경도)."""
    return None if city == DEFAULT_CITY else CITIES.get(city)


def config_for(reading: SajuReading) -> SajuConfig:
    return SajuConfig(
        time_correction="true_solar" if reading.true_solar else "kr_30min",
        # 시태양시는 태어난 도시의 경도로. 서울·빈 값은 None(엔진 기본 서울)이라 기존 계산 해시가 그대로다
        birth_longitude=_longitude(reading.birth_city) if reading.true_solar else None,
        day_boundary="yajasi_split" if reading.yajasi_split else "jasi_23",
        hap_transform=reading.hap_transform,
        johu_gungseong=reading.johu_gungseong,
    )


def birth_for(reading: SajuReading) -> BirthInput:
    return BirthInput(
        birth_date=reading.birth_date_input,
        birth_time=reading.birth_time_input,
        calendar="LUNAR" if reading.calendar_type == "LUNAR" else "SOLAR",
        is_leap_month=reading.is_leap_month,
        gender=reading.gender if reading.gender in ("M", "F") else "",
    )


def compute_for(reading: SajuReading) -> SajuFacts:
    """ValueError: 없는 음력 날짜 등."""
    return compute(birth_for(reading), config_for(reading))


def summary_text(f: SajuFacts) -> str:
    """상담 프롬프트에 넣는 사주 요약 (사실만, 해석 없음)."""
    pillars = " ".join(
        f"{n} {p.text}({p.ko})"
        for n, p in zip(["연주", "월주", "일주"], [f.year, f.month, f.day], strict=True)
    )
    hour = f"시주 {f.hour.text}({f.hour.ko})" if f.hour else "시주 미상"
    strong = [e for e in ELEMENTS if f.elements[e] >= 25]
    missing = [e for e in ELEMENTS if f.elements[e] == 0]
    gods = sorted(((v, k) for k, v in f.ten_gods.items() if v > 0), reverse=True)[:3]
    parts = [
        f"{pillars} {hour}.",
        f"일간 {f.day_master}({ELEMENT_HANJA[STEM_ELEMENT[f.day_master]]}).",
        f"신강·신약: {f.strength} ({f.strength_detail.level or f.strength}, {f.strength_detail.total}점, 팔자픽 기준).",
        "오행: " + ", ".join(f"{e} {f.elements[e]:g}%" for e in ELEMENTS) + ".",
    ]
    if f.yongsin:
        y = f.yongsin
        parts.append(
            f"용신: {y.yongsin}({y.yongsin_god}), 희신: {y.huisin}({y.huisin_god}), {y.method} 기준."
        )
        if y.joseup:
            parts.append("조습: " + ", ".join(y.joseup) + ".")
    if strong:
        parts.append(f"많은 오행: {'·'.join(strong)}.")
    if missing:
        parts.append(f"없는 오행: {'·'.join(missing)}.")
    if gods:
        parts.append("두드러진 십성: " + ", ".join(k for _, k in gods) + ".")
    parts.append(f"적용 기준: {f.config.describe()}.")
    if f.caveats:
        parts.append("주의: " + ", ".join(f.caveats) + ".")
    return " ".join(parts)


def apply_analysis(reading: SajuReading, facts: SajuFacts | None = None, *, save: bool = True) -> SajuFacts:
    facts = facts or compute_for(reading)
    reading.set_analysis(
        elements_ratio=facts.elements,
        ten_gods_ratio=facts.ten_gods,
        summary_text=summary_text(facts),
        raw_result=facts.to_json(),
        model_version=MODEL_VERSION,
        save=save,
    )
    return facts


def is_fresh(reading: SajuReading) -> bool:
    raw = reading.raw_result or {}
    return (
        reading.model_version == MODEL_VERSION
        and raw.get("engine_version") == ENGINE_VERSION
        and raw.get("config_hash") == config_for(reading).hash()
    )


def ensure_analysis(reading: SajuReading) -> dict | None:
    """최신 엔진 결과(raw dict)를 돌려준다. 오래됐으면 다시 계산해 저장한다. 계산할 수 없으면 None."""
    if not is_fresh(reading):
        try:
            apply_analysis(reading)
        except ValueError:
            return None
    return reading.raw_result

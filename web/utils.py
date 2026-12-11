from core.models import SajuReading

# M1에서 saju_engine으로 교체할 때까지 쓰는 고정 분석값.
# 원본도 외부 사주 API가 없으면 같은 고정값을 넣었다. 화면에서 실제 계산처럼 보이지 않게
# model_version을 "stub"으로 표시한다.
STUB_ANALYSIS = {
    "elements_ratio": {"목": 25, "화": 25, "토": 25, "금": 15, "수": 10},
    "ten_gods_ratio": {
        "비견": 20,
        "겁재": 10,
        "식신": 15,
        "상관": 15,
        "정재": 20,
        "편재": 10,
        "정관": 5,
        "편관": 5,
    },
    "summary": "(예시 결과) 사주 계산 엔진을 준비하고 있어요. 지금 보이는 값은 실제 계산 결과가 아닙니다.",
}


def apply_stub_analysis(reading: SajuReading) -> None:
    reading.set_analysis(
        elements_ratio=STUB_ANALYSIS["elements_ratio"],
        ten_gods_ratio=STUB_ANALYSIS["ten_gods_ratio"],
        summary_text=STUB_ANALYSIS["summary"],
        raw_result={"source": "stub"},
        model_version="stub",
    )


def build_chat_context(user, session):
    """채팅 화면 공통 컨텍스트: 최신 사주 1건과 선택한 카테고리."""
    latest = SajuReading.objects.filter(user=user).order_by("-created_at").first()
    return {
        "category_key": session.get("consult_category"),
        "reading": latest.to_prompt_dict() if latest else None,
        "latest_reading_id": latest.id if latest else None,
        "has_reading": bool(latest),
    }

# web/utils.py
from core.models import SajuReading

def build_chat_context(user, session):
    """
    챗봇 템플릿/프런트가 공통으로 쓰는 컨텍스트 빌더.
    - 최신 SajuReading 1건을 user_id 기준으로 조회
    - 모델에 to_prompt_dict()가 있으면 그대로 사용, 없으면 최소 스키마로 폴백
    - 카테고리 세션 값도 함께 반환
    """
    # ✅ FieldError 수정: user -> user_id 로 조회
    latest = (
        SajuReading.objects
        .filter(user_id=user.id)
        .order_by("-created_at")
        .first()
    )

    # 읽기 페이로드 구성
    if latest and hasattr(latest, "to_prompt_dict"):
        reading_payload = latest.to_prompt_dict()
    elif latest:
        reading_payload = {
            "id": latest.id,
            "target_type": getattr(latest, "target_type", None),
            "calendar_type": getattr(latest, "calendar_type", None),
            "birth_date": getattr(latest, "birth_date_input", None),
            "birth_time": getattr(latest, "birth_time_input", None),
            "elements": getattr(latest, "elements_ratio", None),
            "ten_gods": getattr(latest, "ten_gods_ratio", None),
            "summary": getattr(latest, "summary_text", None),
        }
    else:
        reading_payload = None

    # 🔹 주의: 여기서 sid를 넣으면 /web/views.py 의 ctx["sid"]를 덮을 수 있어 빼둡니다.
    return {
        "category_key": session.get("category_key"),
        "category_label": session.get("category_label"),
        "reading": reading_payload,
        "latest_reading_id": latest.id if latest else None,
        "has_reading": bool(latest),
    }
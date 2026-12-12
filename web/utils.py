from core.models import SajuReading


def build_chat_context(user, session):
    """채팅 화면 공통 컨텍스트: 최신 사주 1건과 선택한 카테고리."""
    latest = SajuReading.objects.filter(user=user).order_by("-created_at").first()
    return {
        "category_key": session.get("consult_category"),
        "reading": latest.to_prompt_dict() if latest else None,
        "latest_reading_id": latest.id if latest else None,
        "has_reading": bool(latest),
    }

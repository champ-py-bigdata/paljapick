"""상담 카테고리 정의.

화면 URL 슬러그(love), DB 키(LOVE), 프롬프트 템플릿 키(love)를 하나로 맞췄다.
원본에서는 API가 STUDY·PERSONALITY 같은 다른 키를 써서 일부 카테고리가 전용 프롬프트를 쓰지 못했다.
"""

CATEGORIES = [
    # key, label, icon, color
    ("LOVE", "연애/인간관계", "heart", "#E56A6A"),
    ("MONEY", "금전/재물", "coin", "#E0C04B"),
    ("CAREER", "진로/학업", "book", "#6CA7C9"),
    ("HEALTH", "건강/생활습관", "pulse", "#61A9A3"),
    ("SELF", "성격/자아성찰", "user", "#7C7C7C"),
    ("MIND", "심리/감정관리", "smile", "#E1906E"),
    ("FUTURE", "미래예측", "crystal-ball", "#9C88CC"),
    ("DECIDE", "결정도우미", "scales", "#5C5C5C"),
    ("READING", "사주풀이", "yin-yang", "#3F3F3F"),
]

CATEGORY_KEYS = {key for key, *_ in CATEGORIES}

# 원본 API가 쓰던 키 → 현재 키 (이전 프런트 코드 호환)
LEGACY_KEY_MAP = {
    "STUDY": "CAREER",
    "PERSONALITY": "SELF",
    "EMOTION": "MIND",
    "DECISION": "DECIDE",
}


def normalize_category_key(raw: str | None) -> str | None:
    key = (raw or "").strip().upper()
    key = LEGACY_KEY_MAP.get(key, key)
    return key if key in CATEGORY_KEYS else None

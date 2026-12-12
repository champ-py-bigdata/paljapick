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

# 홈의 주제 카드에 붙이는 질문. 라벨만으로는 고르기 어려워서 "이런 고민이면 여기"를 한 줄로 보여 준다.
# (CATEGORIES 튜플은 0002 마이그레이션이 그대로 풀어 쓰므로 모양을 바꾸지 않고 따로 둔다)
CATEGORY_QUESTIONS = {
    "LOVE": "그 사람과 나, 잘 맞을까?",
    "MONEY": "올해 돈 관리는 어떻게 해야 할까?",
    "CAREER": "버틸까, 옮길까? 지금 내 길이 맞을까?",
    "HEALTH": "요즘 쉽게 지치는 이유, 사주로 보면?",
    "SELF": "나는 원래 어떤 사람일까?",
    "MIND": "자꾸 불안한 마음, 어떻게 다룰까?",
    "FUTURE": "올해와 내년, 흐름은 어떻게 흘러갈까?",
    "DECIDE": "A와 B 사이, 나한테 맞는 선택은?",
    "READING": "내 사주팔자, 처음부터 풀어 줘",
}


# 홈 주제 카드의 도장 글자. 주제를 한 글자 한자로 줄여 명조로 찍는다. (장식이라 화면 낭독기에서는 숨긴다)
CATEGORY_GLYPHS = {
    "LOVE": "緣",  # 인연 연
    "MONEY": "財",  # 재물 재
    "CAREER": "業",  # 일 업
    "HEALTH": "康",  # 편안할 강
    "SELF": "我",  # 나 아
    "MIND": "心",  # 마음 심
    "FUTURE": "運",  # 운 운
    "DECIDE": "擇",  # 가릴 택
    "READING": "命",  # 목숨 명
}


def home_topics() -> list[dict]:
    """홈 주제 카드: 슬러그(URL), 라벨, 질문, 도장 글자."""
    return [
        {
            "slug": key.lower(),
            "label": label,
            "question": CATEGORY_QUESTIONS[key],
            "glyph": CATEGORY_GLYPHS[key],
        }
        for key, label, *_ in CATEGORIES
    ]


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

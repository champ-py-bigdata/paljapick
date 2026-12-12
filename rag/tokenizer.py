"""한국어 검색용 토큰화 (Kiwi 형태소 분석). BM25 색인과 질문에 같은 규칙을 쓴다.

- 명리 용어를 사용자 사전에 넣는다. 넣지 않으면 "재성"이 "재/성"으로 잘려 검색이 흐려진다.
- 묶음 용어("재성", "관성")는 낱 십성으로 넓힌다. "나는 왜 재성이 없어?"가 편재·정재 문서를 찾게 하려는 것이다.
"""

from __future__ import annotations

import functools
import re

# 사용자 사전에 넣을 명리 용어 (일반 명사로 등록)
DOMAIN_TERMS = [
    # 십성과 묶음
    "비견", "겁재", "식신", "상관", "편재", "정재", "편관", "정관", "편인", "정인",
    "비겁", "식상", "재성", "관성", "인성", "칠살", "편관성", "정관성", "재물운",
    # 오행·음양
    "오행", "음양", "목기운", "화기운", "토기운", "금기운", "수기운", "상생", "상극",
    # 원국
    "사주", "팔자", "일간", "일주", "월주", "연주", "시주", "천간", "지지", "원국", "명식",
    "월지", "일지", "득령", "득지", "득세", "신강", "신약", "중화", "용신", "희신", "조후",
    # 관계
    "천간합", "지지합", "육합", "삼합", "방합", "반합", "천간충", "지지충", "육충", "합충", "형충",
    # 운
    "대운", "세운", "월운", "교운기", "운세", "올해운",
    # 궁합
    "궁합", "속궁합",
]  # fmt: skip

# 묶음 용어 → 낱 용어 (질문과 문서 양쪽에 같은 규칙을 쓴다)
EXPANSIONS = {
    "비겁": ["비견", "겁재"],
    "식상": ["식신", "상관"],
    "재성": ["편재", "정재"],
    "관성": ["편관", "정관"],
    "인성": ["편인", "정인"],
    "칠살": ["편관"],
    "합충": ["합", "충"],
}

# 검색에 쓰는 품사: 명사·고유명사·수사·동사/형용사 어간·어근·외국어·한자·일반 부사
_KEEP_TAGS = ("NNG", "NNP", "NR", "VV", "VA", "XR", "SL", "SH", "MAG")
_DROP_WORDS = {
    "것",
    "수",
    "때",
    "등",
    "거",
    "좀",
    "왜",
    "어떻",
    "하",
    "되",
    "있",
    "없",
    "이",
    "그",
    "저",
    "잘",
    "더",
    "많이",
}
_FALLBACK = re.compile(r"[가-힣]+|[A-Za-z]+|[0-9]+|[一-鿿]+")


@functools.cache
def _kiwi():
    from kiwipiepy import Kiwi

    kiwi = Kiwi()
    for word in DOMAIN_TERMS:
        kiwi.add_user_word(word, "NNG", 0)
    return kiwi


def tokenize(text: str) -> list[str]:
    """검색용 토큰 목록. 같은 토큰이 여러 번 나오면 그대로 둔다 (BM25가 빈도를 쓴다)."""
    try:
        tokens = [t.form for t in _kiwi().tokenize(text) if t.tag.startswith(_KEEP_TAGS)]
    except ImportError:  # pragma: no cover - kiwipiepy가 없는 환경 (형태소 분석 없이 어절 단위)
        tokens = _FALLBACK.findall(text)
    out: list[str] = []
    for tok in tokens:
        tok = tok.lower()
        if tok in _DROP_WORDS:
            continue
        out.append(tok)
        out.extend(EXPANSIONS.get(tok, ()))
    return out

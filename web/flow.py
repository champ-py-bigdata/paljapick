"""F7 운세 흐름 타임라인 (features.md F7): 대운(10년) · 세운(올해 앞뒤 2년) · 월운(올해 12개월).

구간마다 "확장 / 유지 / 정비"를 붙이는 규칙 (팔자픽 기준, 억부 관점을 단순화):
- 그 시기 천간과 지지(정기)의 십성을 내 일간 기준으로 본다.
- 신약이면 힘을 보태는 기운(비겁 · 인성), 신강이면 힘을 빼 쓰는 기운(식상 · 재성 · 관성)이 균형을 맞춰 준다.
- 천간 · 지지 둘 다 균형 쪽이면 확장, 둘 다 반대면 정비, 갈리면 유지. 중화는 모두 유지.

LLM을 부르지 않는 계산 규칙이라 결과가 늘 같다. 구간을 누르면 그 시기를 넣은 질문으로 상담(F3)을 시작한다.
"""

from __future__ import annotations

from datetime import date

from saju_engine import seun, wolun
from saju_engine.tables import STEM_KO, main_stem, ten_god

SEUN_SPAN = 2  # 세운: 올해 앞뒤 2년 (모두 5년)

TEN_GOD_KEYWORDS = {
    "비견": "자립 · 주관",
    "겁재": "경쟁 · 승부",
    "식신": "표현 · 여유",
    "상관": "재능 · 변화",
    "편재": "기회 · 활동",
    "정재": "안정 · 관리",
    "편관": "도전 · 압박",
    "정관": "책임 · 자리",
    "편인": "직관 · 탐구",
    "정인": "배움 · 도움",
}
GROUP = {
    "비견": "비겁",
    "겁재": "비겁",
    "식신": "식상",
    "상관": "식상",
    "편재": "재성",
    "정재": "재성",
    "편관": "관성",
    "정관": "관성",
    "편인": "인성",
    "정인": "인성",
}
SUPPORT = {"비겁", "인성"}  # 일간에 힘을 보태는 기운

PHASES = ("확장", "유지", "정비")
PHASE_CSS = {"확장": "up", "유지": "keep", "정비": "down"}
PHASE_TEXT = {
    "확장": "균형을 맞춰 주는 기운이 와요. 하고 싶던 일을 벌여 보기 좋은 흐름이에요.",
    "유지": "돕는 기운과 부담이 섞여 와요. 하던 일을 꾸준히 이어 가기 좋은 흐름이에요.",
    "정비": "한쪽으로 기우는 기운이 와요. 속도를 줄이고 준비와 정리에 힘을 쓰기 좋은 흐름이에요.",
}
BALANCED_TEXT = "사주가 중화라 어느 기운이 와도 크게 기울지 않아요. 십성의 핵심어를 참고해 보세요."


def balances(strength: str | None, god: str) -> bool | None:
    """이 십성이 내 사주의 균형을 맞추는 쪽인가. 중화(또는 모름)면 None."""
    if strength == "신약":
        return GROUP[god] in SUPPORT
    if strength == "신강":
        return GROUP[god] not in SUPPORT
    return None


def phase(strength: str | None, stem_god: str, branch_god: str) -> str:
    a, b = balances(strength, stem_god), balances(strength, branch_god)
    if a is None or b is None or a != b:
        return "유지"
    return "확장" if a else "정비"


def period(dm: str, stem: str, branch: str, strength: str | None, **extra) -> dict:
    """한 구간: 천간 · 지지와 십성, 핵심어, 확장/유지/정비와 한 줄 설명."""
    stem_god = ten_god(dm, stem)
    branch_god = ten_god(dm, main_stem(branch))
    ph = phase(strength, stem_god, branch_god)
    return {
        "stem": stem,
        "branch": branch,
        "stem_god": stem_god,
        "branch_god": branch_god,
        "keyword": TEN_GOD_KEYWORDS[stem_god],
        "phase": ph,
        "phase_css": PHASE_CSS[ph],
        "text": PHASE_TEXT[ph] if strength in ("신강", "신약") else BALANCED_TEXT,
        **extra,
    }


def flow_for(raw: dict, today: date) -> dict:
    """엔진 결과(raw)에서 세 줄 타임라인. 대운은 성별이 없으면 빈 목록."""
    dm, strength = raw["day_master"], raw.get("strength")
    iso = today.isoformat()

    daeun = []
    periods = raw.get("daeun") or []
    for n, d in enumerate(periods):
        nxt = periods[n + 1]["start"] if n + 1 < len(periods) else None
        start_year = int(d["start"][:4])
        end_year = int(nxt[:4]) - 1 if nxt else None
        p = d["pillar"]
        daeun.append(
            period(
                dm,
                p["stem"],
                p["branch"],
                strength,
                key=f"d{start_year}",
                when=f"{start_year}~{end_year or ''}",
                age=d["start_age"],
                now=d["start"] <= iso and (nxt is None or iso < nxt),
                question=f"{start_year}년부터 시작하는 {p.get('ko') or p['text']} 대운은 나한테 어떤 흐름이야?",
            )
        )

    years = []
    for y in range(today.year - SEUN_SPAN, today.year + SEUN_SPAN + 1):
        p = seun(y)
        years.append(
            period(
                dm,
                p.stem,
                p.branch,
                strength,
                key=f"y{y}",
                when=f"{y}",
                now=y == today.year,
                past=y < today.year,
                question=f"{y}년({p.ko}년)은 나한테 어떤 흐름이야?",
            )
        )

    months = []
    for m in range(1, 13):
        p = wolun(today.year, m)
        months.append(
            period(
                dm,
                p.stem,
                p.branch,
                strength,
                key=f"m{m}",
                when=f"{m}월",
                now=m == today.month,
                past=m < today.month,
                question=f"{today.year}년 {m}월({p.ko}월)은 나한테 어떤 흐름이야?",
            )
        )

    return {
        "day_master": dm,
        "day_master_ko": STEM_KO.get(dm, ""),
        "strength": strength,
        "balanced": strength not in ("신강", "신약"),
        "daeun": daeun,
        "seun": years,
        "wolun": months,
        "year": today.year,
        "counts": {ph: sum(p["phase"] == ph for p in years + months) for ph in PHASES},
    }

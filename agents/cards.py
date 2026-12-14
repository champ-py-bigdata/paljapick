"""F4 근거 카드 — 답변 아래에 붙는 "사주 근거"와 "지식 근거" (features.md F4).

- **사주 근거:** 엔진 결과에서 가져온다 (LLM이 만들지 않는다). 답변이 실제로 언급한 사주 요소만 카드로 만든다.
  예: 답변에 "정재"가 나오면 원국에서 정재가 있는 자리("월지 卯 · 정재"), "대운"이 나오면 질문 시기의 대운.
  아무것도 걸리지 않은 사주 질문이면 일간과 질문 시기의 세운을 기본으로 보여 준다.
- **지식 근거:** 답변이 `[n]`으로 인용한 지식 조각만. 번호는 답변 속 번호와 같게 둔다.

카드 문구는 정해진 표(TEN_GOD_MEANING 등)에서만 가져온다. 해석을 지어내지 않는다.
"""

from __future__ import annotations

import re

from agents.state import CompatibilityFacts, Evidence, LuckPeriod, SajuFacts
from saju_engine.tables import BRANCH_KO, ELEMENT_HANJA, STEM_ELEMENT, STEM_KO, ten_god

MAX_SAJU_CARDS = 5
SUMMARY_CHARS = 90

POSITION_KO = {"year": "연", "month": "월", "day": "일", "hour": "시"}
GROUP_OF = {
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
# 십성 한 줄 뜻. 지식 문서(knowledge/tengod-*.md)의 첫 정의와 맞춘다
TEN_GOD_MEANING = {
    "비견": "나와 같은 기운 · 자립심",
    "겁재": "나와 겨루는 기운 · 경쟁심",
    "식신": "표현하고 누리는 기운 · 꾸준한 결과",
    "상관": "드러내고 바꾸는 기운 · 말솜씨",
    "편재": "움직이며 버는 재물 · 활동성",
    "정재": "모으고 지키는 재물 · 안정 추구",
    "편관": "나를 단련하는 압박 · 결단",
    "정관": "규칙과 책임 · 명예",
    "편인": "독특한 생각 · 직관",
    "정인": "배움과 보살핌 · 수용",
}
GROUP_MEANING = {
    "비겁": "나와 같은 기운(비겁)",
    "식상": "표현하고 드러내는 기운(식상)",
    "재성": "재물과 결실의 기운(재성)",
    "관성": "책임과 압박의 기운(관성)",
    "인성": "배움과 도움의 기운(인성)",
}
STRENGTH_MEANING = {
    "신강": "일간의 힘이 강한 편 (팔자픽 기준 점수)",
    "신약": "일간의 힘이 약한 편 (팔자픽 기준 점수)",
    "중화": "일간의 힘이 고른 편 (팔자픽 기준 점수)",
}
_ELEMENT_TALK = re.compile(r"(목|화|토|금|수|木|火|土|金|水)\s*(?:\([木火土金水]\))?\s*(?:기운|오행)|오행")
# 합·충은 명리 용어로 쓴 경우만 (합격·충분·종합·준비해 같은 일상어를 거르려고 낱말을 정해 둔다)
_RELATION_TALK = re.compile(
    r"천간합|지지합|천간충|지지충|삼합|육합|반합|방합|형살|원진|합충|합·충|합과 충|(?:합|충)이 (?:있|들|생|일어)"
)
_CITATION = re.compile(r"\[(\d{1,2})\]")


def stem_label(stem: str) -> str:
    """庚 → 庚金. 천간이 아니면(빈 값·잘못된 값) 받은 그대로 돌려준다."""
    element = STEM_ELEMENT.get(stem)
    return f"{stem}{ELEMENT_HANJA[element]}" if element else stem


def _mentions(answer: str, *words: str) -> bool:
    return any(w and w in answer for w in words)


def _pillar_mentioned(answer: str, pillar: str) -> bool:
    ko = "".join(STEM_KO.get(c) or BRANCH_KO.get(c) or c for c in pillar)
    return _mentions(answer, pillar, ko)


def _luck_desc(day_master: str, pillar: str, when: str) -> str:
    group = GROUP_OF[ten_god(day_master, pillar[0])]
    return f"{when} 들어오는 {GROUP_MEANING[group]}"


def _day_master_card(saju: SajuFacts) -> dict:
    return {"label": f"일간 {stem_label(saju.day_master)}", "desc": "나를 나타내는 글자"}


def _luck_cards(saju: SajuFacts, luck: LuckPeriod | None, answer: str, *, force: bool = False) -> list[dict]:
    if not luck or not saju.day_master:
        return []
    out = []
    if luck.daeun and (force or _mentions(answer, "대운") or _pillar_mentioned(answer, luck.daeun)):
        out.append(
            {"label": f"{luck.daeun} 대운", "desc": _luck_desc(saju.day_master, luck.daeun, "10년 동안")}
        )
    if luck.seun and luck.year:
        said = _mentions(answer, "세운", f"{luck.year}", "올해", "내년", "작년") or _pillar_mentioned(
            answer, luck.seun
        )
        if force or said:
            out.append(
                {
                    "label": f"{luck.year} {luck.seun} 세운",
                    "desc": _luck_desc(saju.day_master, luck.seun, f"{luck.year}년에"),
                }
            )
    if luck.wolun and luck.month and (_mentions(answer, "월운") or _pillar_mentioned(answer, luck.wolun)):
        out.append(
            {
                "label": f"{luck.month}월 {luck.wolun} 월운",
                "desc": _luck_desc(saju.day_master, luck.wolun, f"{luck.month}월에"),
            }
        )
    return out


def _ten_god_cards(saju: SajuFacts, answer: str) -> list[dict]:
    """답변이 말한 십성(또는 묶음: 재성 등)이 원국 어디에 있는지."""
    out = []
    for pos, gods in (saju.pillar_ten_gods or {}).items():
        pillar = (saju.pillars or {}).get(pos)
        if not pillar:
            continue
        for part, god in gods.items():
            if god not in TEN_GOD_MEANING or not _mentions(answer, god, GROUP_OF[god]):
                continue
            char = pillar[0] if part == "stem" else pillar[1]
            where = f"{POSITION_KO[pos]}{'간' if part == 'stem' else '지'}"
            out.append({"label": f"{where} {char} · {god}", "desc": TEN_GOD_MEANING[god]})
    return out


def compat_basis(compat: CompatibilityFacts, answer: str) -> list[dict]:
    """F8 궁합 근거 카드: 두 일간의 관계와 서로의 십성은 늘, 합·충과 오행 보완은 답변이 말했을 때만.
    모두 `compare_saju` 결과에서 가져온다."""
    me, partner = compat.day_masters["me"], compat.day_masters["partner"]
    cards = [
        {"label": f"두 일간 {stem_label(me)} · {stem_label(partner)}", "desc": compat.day_master_flow},
        {
            "label": "서로의 십성",
            "desc": f"상대는 나에게 {compat.partner_for_me}, 나는 상대에게 {compat.me_for_partner}",
        },
    ]
    if compat.relations and (_RELATION_TALK.search(answer) or _mentions(answer, "일지", "천간합", "지지합")):
        cards += [{"label": r, "desc": "두 사람의 원국 사이의 합·충"} for r in compat.relations[:2]]
    if _ELEMENT_TALK.search(answer):
        cards += [{"label": "오행 보완", "desc": c} for c in (compat.complements + compat.shared)[:1]]
    return cards


def saju_basis(
    saju: SajuFacts | None,
    luck: LuckPeriod | None,
    answer: str,
    intent: str | None,
    compat: CompatibilityFacts | None = None,
) -> list[dict]:
    """사주 근거 카드 [{label, desc}]. 사주가 없거나 사주와 무관한 답변(잡담·안내)이면 [].
    F8: 함께 보는 사람에 관한 답변이면(`compat`) 궁합 근거를 앞에 둔다."""
    if saju is None or saju.is_stub or not saju.day_master or not answer:
        return []
    if intent not in {"saju_question", "followup", "concept_question"}:
        return []
    cards: list[dict] = compat_basis(compat, answer) if compat else []
    if _mentions(
        answer, "일간", stem_label(saju.day_master), STEM_KO[saju.day_master] + STEM_ELEMENT[saju.day_master]
    ):
        cards.append(_day_master_card(saju))
    cards += _ten_god_cards(saju, answer)
    if saju.strength and _mentions(answer, "신강", "신약", "중화"):
        cards.append(
            {"label": f"신강·신약 · {saju.strength}", "desc": STRENGTH_MEANING.get(saju.strength, "")}
        )
    if saju.elements and _ELEMENT_TALK.search(answer):
        ranked = sorted(saju.elements.items(), key=lambda kv: -kv[1])
        cards.append(
            {"label": "오행 분포", "desc": " · ".join(f"{k}({ELEMENT_HANJA[k]}) {v:g}%" for k, v in ranked)}
        )
    if saju.relations and _RELATION_TALK.search(answer):
        cards += [{"label": r, "desc": "원국 안의 합·충"} for r in saju.relations[:2]]
    cards += _luck_cards(saju, luck, answer)
    if not cards and intent in {"saju_question", "followup"}:  # compat이 있으면 cards가 이미 있다
        cards = [_day_master_card(saju), *_luck_cards(saju, luck, answer, force=True)[1:2]]

    seen, unique = set(), []
    for c in cards:
        if c["label"] not in seen:
            seen.add(c["label"])
            unique.append(c)
    return unique[:MAX_SAJU_CARDS]


def summarize(text: str, limit: int = SUMMARY_CHARS) -> str:
    """지식 조각의 첫 문장 정도. 마크다운 기호를 걷어 낸다."""
    plain = re.sub(r"^#+ .*$", "", text, flags=re.MULTILINE)  # 소제목 줄은 뺀다
    plain = re.sub(r"^\s*[-*]\s+|\*\*|`", "", plain, flags=re.MULTILINE)
    plain = " ".join(plain.split())
    first = re.split(r"(?<=[.!?다요])\s", plain, maxsplit=1)[0]
    return first if len(first) <= limit else first[: limit - 1].rstrip() + "…"


def knowledge_cards(evidence: list[Evidence], answer: str) -> list[dict]:
    """답변이 [n]으로 인용한 지식 조각만, 답변 속 번호 그대로."""
    cited = sorted({int(n) for n in _CITATION.findall(answer or "")})
    return [
        {
            "n": n,
            "doc_id": evidence[n - 1].doc_id,
            "title": evidence[n - 1].title,
            "heading": evidence[n - 1].heading,
            "summary": summarize(evidence[n - 1].text),
        }
        for n in cited
        if 1 <= n <= len(evidence)
    ]


__all__ = ["compat_basis", "knowledge_cards", "saju_basis", "stem_label", "summarize"]

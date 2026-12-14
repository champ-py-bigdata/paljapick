"""⑤ Verifier 규칙 (코드, LLM 없음) — agents.md 3장 ⑤.

**사주 요소를 특정 위치·소유로 단정하는 문장**만 정규식으로 잡아 엔진 값과 대조한다. 개념 설명("편재는 유동 자산을 뜻해")은
검사하지 않는다. 오탐(맞는 문장을 틀렸다고 함)이 미탐보다 나쁘다: 오탐은 멀쩡한 답변을 재작성·삭제하게 만든다.
그래서 오행은 "목 기운", "금(金)"처럼 오행임이 분명한 표현만 본다 ("화가 많다"는 분노, "수가 많다"는 개수일 수 있다).

대조 기준은 원국(saju)과 질문 시기의 운(luck)을 합친 사실 집합이다.

F8 궁합 (함께 보는 사람을 불러온 상담): 주장 바로 앞의 주어(너·네 / 상대 / 두 사람·서로)로 누구의 사실인지 정해 그 사람의
사주와 대조한다. 주어 없이 상대를 함께 말하는 문장은 두 사람 중 하나와 맞으면 넘어간다 (오탐을 줄이려고). 서로의 십성
("상대는 너에게 정재")과 두 일간·두 일지의 합·충 주장은 `compare_saju` 결과와 대조한다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from agents.state import CompatibilityFacts, LuckPeriod, SajuFacts
from saju_engine import seun as seun_of
from saju_engine.compat import element_flow
from saju_engine.tables import BRANCH_KO, ELEMENT_HANJA, STEM_ELEMENT, STEM_KO, STEMS

KO_STEM = {v: k for k, v in STEM_KO.items()}
KO_BRANCH = {v: k for k, v in BRANCH_KO.items()}
HANJA_ELEMENT = {v: k for k, v in ELEMENT_HANJA.items()}
POSITIONS = {"연": "year", "년": "year", "월": "month", "일": "day", "시": "hour"}

_STEM = "[갑을병정무기경신임계甲乙丙丁戊己庚辛壬癸]"
_BRANCH = "[자축인묘진사오미신유술해子丑寅卯辰巳午未申酉戌亥]"
# 간지·천간 뒤에 올 수 있는 말 (조사·어미·괄호). "정해진", "신약", "기준"처럼 낱말의 일부인 경우를 거른다
_AFTER = r"(?=$|[\s.,!?()\[~]|이|가|은|는|야|예|입|로|으로|라|인|의|에|와|과|일|대운|세운)"
_PILLAR = f"({_STEM}{_BRANCH}){_AFTER}"
_TOPIC = r"\s*(?:은|는|이|가)?\s*"
_EL = r"(목|화|토|금|수|木|火|土|金|水)"
# 오행임이 분명한 표현: "목 기운", "금(金)", "水 기운", 한자 한 글자
_EL_EXPLICIT = rf"(?<![가-힣]){_EL}\s*(?:\([木火土金水]\))?\s*(?:기운|오행|의 기운)"
_EL_HANJA = r"(?<![가-힣])([木火土金水])(?:\s*기운)?"

Kind = Literal["fact", "safety"]


@dataclass(frozen=True)
class Violation:
    kind: Kind
    sentence: str
    reason: str
    after: str | None = None  # 고친 문장. None이면 문장을 뺀다


# ── 글자 정규화 ─────────────────────────────────────────────────────────
def to_hanja_pillar(text: str) -> str:
    return "".join(KO_STEM.get(c) or KO_BRANCH.get(c) or c for c in text)


def to_hanja_stem(c: str) -> str:
    return KO_STEM.get(c, c)


def pillar_ko(hanja: str) -> str:
    return "".join(STEM_KO.get(c) or BRANCH_KO.get(c) or c for c in hanja)


def element_ko(c: str) -> str:
    return HANJA_ELEMENT.get(c, c)


# ── 고쳐 쓰기 ───────────────────────────────────────────────────────────
# 받침 있는 말 뒤 / 없는 말 뒤 (긴 것부터)
_PARTICLES = [("이에요", "예요"), ("이라서", "라서"), ("이라", "라"), ("이야", "야"), ("이고", "고"), ("이다", "다"),
              ("은", "는"), ("을", "를"), ("과", "와"), ("이", "가")]  # fmt: skip


def _has_final(word: str) -> bool:
    c = word[-1]
    if "가" <= c <= "힣":
        return (ord(c) - 0xAC00) % 28 != 0
    return False  # 한자는 읽는 소리가 아니라 그대로 쓰므로 조사를 건드리지 않는다


def replace_term(s: str, start: int, end: int, right: str) -> str:
    """s[start:end]를 right로 바꾸고, 바로 뒤 조사를 받침에 맞춘다 (무신이야 → 정미야)."""
    said, rest = s[start:end], s[end:]
    if _has_final(said) != _has_final(right) and "가" <= said[-1] <= "힣" and "가" <= right[-1] <= "힣":
        for with_final, without in _PARTICLES:
            src, dst = (with_final, without) if _has_final(said) else (without, with_final)
            if rest.startswith(src):
                rest = dst + rest[len(src) :]
                break
    return s[:start] + right + rest


# ── 문장 나누기 ─────────────────────────────────────────────────────────
def split_sentences(text: str) -> list[str]:
    """문장 단위로 나눈다. 줄바꿈도 경계로 본다 (목록 항목). 빈 조각은 버린다."""
    parts: list[str] = []
    for line in text.split("\n"):
        parts.extend(p for p in re.split(r"(?<=[.!?])\s+", line) if p.strip())
    return parts


# ── 누구의 사주인가 (F8 궁합) ─────────────────────────────────────────────
# 함께 보는 사람을 불러온 상담에서는 "상대의 일간은 병화야"를 내 일간과 대조하면 안 된다. 주장 바로 앞에 나온 주어로
# 누구의 사실인지 정한다. 상대를 불러오지 않은 상담에서 "상대의 일간은 …"이라고 하면 대조할 값이 없어 넘어간다.
Subject = Literal["me", "partner", "both"]
_SUBJECTS: list[tuple[Subject, re.Pattern]] = [
    # "상대적으로", "사람을 상대하는"은 사람을 가리키지 않는다. "이분법"도 거른다
    (
        "partner",
        re.compile(r"상대방|상대(?!적|하[는고기며면지여]|해|할)|(?:그|이)분(?![가-힣]*법)|그\s*사람"),
    ),
    ("both", re.compile(r"두\s*사람|두\s*분|둘\s*다|둘의|둘이|너희|서로")),
    (
        "me",
        re.compile(r"(?<![가-힣])(?:너|네|나|내|당신)(?:의|는|가|도|만|를|랑|와|하고|에게|한테)?(?![가-힣])"),
    ),
]


@dataclass(frozen=True)
class Pair:
    """F8: 상대 사주와 두 사주 비교 (SajuAnalyst의 `partner`·`partner_caveats`·`compat`)."""

    partner: SajuFacts
    caveats: list[str]
    compat: CompatibilityFacts


@dataclass(frozen=True)
class People:
    me: SajuFacts | None
    caveats: list[str]
    pair: Pair | None = None

    def facts(self, who: Subject) -> SajuFacts | None:
        if who == "me":
            return self.me
        if who == "partner":
            return self.pair.partner if self.pair else None
        return None

    def caveats_of(self, who: Subject) -> list[str]:
        return self.caveats if who == "me" else (self.pair.caveats if self.pair and who == "partner" else [])


def _subject(s: str, pos: int) -> tuple[Subject, bool]:
    """s[pos]의 주장이 누구의 것인지와, 주어가 앞에 분명히 있었는지. 없으면 ("me", False)."""
    best: tuple[int, Subject] | None = None
    for who, pattern in _SUBJECTS:
        for m in pattern.finditer(s, 0, pos):
            if best is None or m.start() > best[0]:
                best = (m.start(), who)
    return (best[1], True) if best else ("me", False)


def _mentions_other(s: str) -> bool:
    return any(p.search(s) for who, p in _SUBJECTS if who != "me")


def _whom(s: str, pos: int, people: People) -> list[Subject]:
    """대조할 사람들. 주어가 분명하면 그 사람(두 사람이면 둘 다), 주어가 없으면 나.
    다만 상대가 있는 상담에서 주어 없이 상대·두 사람을 말하는 문장("병화 일간인 상대는 …")은 주어를 잘못 짚었을 수 있어,
    호출하는 쪽이 둘 중 한 사람과 맞으면 넘어가게 ("either")."""
    who, explicit = _subject(s, pos)
    if who == "both":
        return ["me", "partner"] if people.pair else ["me"]
    if not explicit and people.pair and _mentions_other(s):
        return ["either"]  # type: ignore[list-item]
    return [who]


# ── 사실 검사 ───────────────────────────────────────────────────────────
def _day_master_matches(s: str):
    found = [
        *re.finditer(rf"일간{_TOPIC}({_STEM})(목|화|토|금|수)?{_AFTER}", s),
        *re.finditer(rf"(?<![가-힣])({_STEM})(목|화|토|금|수)?\s*일간", s),
    ]
    return sorted(found, key=lambda m: m.start())


def _check_day_master(s: str, people: People) -> Violation | None:
    for m in _day_master_matches(s):
        said = to_hanja_stem(m.group(1))
        for who in _whom(s, m.start(), people):
            if who == "either":
                dms = {f.day_master for f in (people.me, people.pair.partner) if f and f.day_master}
                if dms and said not in dms:
                    return Violation(
                        "fact", s, f"두 사람의 일간은 {'·'.join(sorted(dms))}인데 {m.group(1)}이라고 함"
                    )
                continue
            facts = people.facts(who)
            dm = facts.day_master if facts else None
            if dm and said != dm:
                right = f"{STEM_KO[dm]}{STEM_ELEMENT[dm]}"
                owner = "상대의 " if who == "partner" else ""
                return Violation(
                    "fact", s, f"{owner}일간은 {dm}({right})인데 {m.group(1)}이라고 함", _swap(s, m, dm)
                )
    for m in re.finditer(
        rf"일간{_TOPIC}{_EL}\s*(?:\([木火土金水]\))?\s*(?:이다|이야|입니다|이에요|예요|야|일간|$|[,.])", s
    ):
        said = element_ko(m.group(1))
        whom = _whom(s, m.start(), people)
        candidates = (
            [people.me, people.pair.partner if people.pair else None]
            if whom == ["either"]
            else [people.facts(w) for w in whom]
        )
        elements = [STEM_ELEMENT[f.day_master] for f in candidates if f and f.day_master]
        if not elements:
            continue
        wrong = said not in elements if whom == ["either"] else any(e != said for e in elements)
        if wrong:
            return Violation("fact", s, f"일간 오행은 {'·'.join(elements)}인데 {m.group(1)}이라고 함")
    return None


def _swap(s: str, m: re.Match, dm: str) -> str:
    """천간(과 뒤에 붙은 오행)만 엔진 값으로 바꾼다. 한글로 썼으면 한글로: 갑목 → 경금."""
    said, element = m.group(1), m.group(2) or ""
    right = (STEM_KO[dm] if said in KO_STEM else dm) + (STEM_ELEMENT[dm] if element else "")
    return replace_term(s, m.start(1), m.start(1) + len(said) + len(element), right)


def _check_pillars(s: str, people: People) -> Violation | None:
    for m in re.finditer(rf"(?<![가-힣])(연|년|월|일|시)주{_TOPIC}{_PILLAR}", s):
        pos = POSITIONS[m.group(1)]
        said = to_hanja_pillar(m.group(2))
        whom = _whom(s, m.start(), people)
        if whom == ["either"]:
            known = [(f.pillars or {}).get(pos) for f in (people.me, people.pair.partner)]
            if all(known) and said not in known:
                return Violation(
                    "fact", s, f"두 사람의 {m.group(1)}주는 {'·'.join(known)}인데 {m.group(2)}(이)라고 함"
                )
            continue
        for who in whom:
            facts = people.facts(who)
            actual = (facts.pillars or {}).get(pos) if facts else None
            if pos == "hour" and actual is None:
                continue  # 시주 미상은 _check_unknown_hour가 본다
            if actual and said != actual:
                right = actual if m.group(2) == said else pillar_ko(actual)
                owner = "상대의 " if who == "partner" else ""
                return Violation(
                    "fact",
                    s,
                    f"{owner}{m.group(1)}주는 {actual}인데 {m.group(2)}(이)라고 함",
                    replace_term(s, m.start(2), m.end(2), right),
                )
    return None


def _check_unknown_hour(s: str, people: People) -> Violation | None:
    for m in re.finditer(
        rf"시주{_TOPIC}{_PILLAR}|시주에\s*(?:있는|든|자리한)|시지{_TOPIC}{_BRANCH}{_AFTER}", s
    ):
        whom = _whom(s, m.start(), people)
        if whom == ["either"]:
            continue  # 누구의 시주인지 모르면 넘어간다 (한 사람은 시주가 있을 수 있다)
        for who in whom:
            facts = people.facts(who)
            unknown = (
                facts is not None
                and (facts.pillars or {}).get("hour") is None
                and any("시주" in c for c in people.caveats_of(who))
            )
            if unknown:
                owner = "상대가 " if who == "partner" else ""
                return Violation("fact", s, f"{owner}태어난 시간을 몰라 시주가 없는데 시주를 말함")
    return None


def _check_luck(s: str, luck: LuckPeriod | None, people: People) -> Violation | None:
    # "2027년 세운은 정미", "올해 세운은 병오" — 세운은 두 사람에게 같다
    for m in re.finditer(rf"(올해|내년|작년|(\d{{4}})\s*년)(?:의)?\s*세운{_TOPIC}{_PILLAR}", s):
        if m.group(2):
            year = int(m.group(2))
        elif luck and luck.year:
            base = luck.year
            year = base + {"올해": 0, "내년": 1, "작년": -1}[m.group(1)]
        else:
            continue
        if not 1900 <= year <= 2200:
            continue
        actual = seun_of(year).text
        said = to_hanja_pillar(m.group(3))
        if said != actual:
            right = actual if m.group(3) == said else pillar_ko(actual)
            return Violation(
                "fact",
                s,
                f"{year}년 세운은 {actual}인데 {m.group(3)}(이)라고 함",
                replace_term(s, m.start(3), m.end(3), right),
            )
    # "지금 대운은 갑자" — 다음·이전 대운을 말하는 문장은 대조할 값이 없으므로 보지 않는다
    for m in re.finditer(rf"(?:지금|현재|이번)(?:의)?\s*대운{_TOPIC}{_PILLAR}", s):
        whom = _whom(s, m.start(), people)
        daeuns = {
            "me": luck.daeun if luck else None,
            "partner": people.pair.compat.partner_daeun if people.pair else None,
        }
        said = m.group(1)
        if whom == ["either"]:
            known = [d for d in daeuns.values() if d]
            if len(known) == 2 and to_hanja_pillar(said) not in known:
                return Violation("fact", s, f"두 사람의 지금 대운은 {'·'.join(known)}인데 {said}(이)라고 함")
            continue
        for who in whom:
            actual = daeuns.get(who)
            if actual and to_hanja_pillar(said) != actual:
                right = actual if to_hanja_pillar(said) == said else pillar_ko(actual)
                owner = "상대의 " if who == "partner" else ""
                return Violation(
                    "fact",
                    s,
                    f"{owner}지금 대운은 {actual}인데 {said}(이)라고 함",
                    replace_term(s, m.start(1), m.end(1), right),
                )
    return None


def _element_wrong(el: dict[str, float], name: str, most: bool, word: str) -> str | None:
    """오행 주장 하나가 비율과 어긋나면 이유, 맞으면 None."""
    ratio = el.get(name)
    if ratio is None:
        return None
    top = max(el.values())
    if word.startswith(("많", "강", "넘")):
        # "가장 많다"는 최다여야 하고, 그냥 "많다"는 최다의 3/4 이상이면 둔다 (오탐을 줄이려고)
        if (most and ratio < top) or ratio < top * 0.75:
            return f"{name}은 {ratio}%로 많은 편이 아님 (최다 {top}%)"
    elif word == "없" and ratio > 0:
        return f"{name}이 {ratio}% 있는데 없다고 함"
    elif word.startswith(("부족", "약")) and top > 0 and ratio >= top:
        return f"{name}은 {ratio}%로 가장 많은데 부족하다고 함"
    return None


def _check_elements(s: str, people: People) -> Violation | None:
    for pattern in (_EL_EXPLICIT, _EL_HANJA):
        for m in re.finditer(
            pattern + _TOPIC + r"(가장\s*)?(많|강하|강해|강한|넘치|넘쳐|없|부족|약하|약해|약한)", s
        ):
            name, most, word = element_ko(m.group(1)), bool(m.group(2)), m.group(3)
            if word != "없" and _NEGATED.search(s[m.end() : m.end() + NEGATION_SPAN]):
                continue  # "많은 편은 아니야", "강하지 않아"는 주장이 아니다
            whom = _whom(s, m.start(), people)
            if whom == ["either"]:
                reasons = [
                    _element_wrong(f.elements or {}, name, most, word)
                    for f in (people.me, people.pair.partner)
                    if f and f.elements
                ]
                if reasons and all(reasons):
                    return Violation("fact", s, reasons[0])
                continue
            for who in whom:
                facts = people.facts(who)
                reason = (
                    _element_wrong(facts.elements or {}, name, most, word)
                    if facts and facts.elements
                    else None
                )
                if reason:
                    return Violation("fact", s, ("상대의 " if who == "partner" else "") + reason)
    return None


# ── 두 사람의 관계 (F8 궁합) ───────────────────────────────────────────────
_GODS = "비견|겁재|식신|상관|편재|정재|편관|정관|편인|정인"
_GROUPS = "비겁|식상|재성|관성|인성"
_GOD_GROUP = {
    "비견": "비겁", "겁재": "비겁", "식신": "식상", "상관": "식상", "편재": "재성",
    "정재": "재성", "편관": "관성", "정관": "관성", "편인": "인성", "정인": "인성",
}  # fmt: skip
_TO = r"(?:에게|한테|게)(?:는|도)?\s*"
_ME = r"(?:너|나|네|내)"
_PARTNER = r"상대(?:방)?"
# "상대는 너에게 정재야", "상대 일간은 네게 편관이고" / "너는 상대에게 편관이야"
_PARTNER_FOR_ME = re.compile(
    rf"{_PARTNER}(?:의)?\s*(?:일간)?(?:은|는|이|가)?\s*{_ME}{_TO}({_GODS}|{_GROUPS})"
)
_ME_FOR_PARTNER = re.compile(
    rf"(?<![가-힣]){_ME}(?:의)?\s*(?:일간)?(?:은|는|이|가)?\s*{_PARTNER}{_TO}({_GODS}|{_GROUPS})"
)
_BOND_WORD = r"(육합|지지합|천간합|합|지지충|천간충|충)(?=$|[\s.,!?]|을|이|해|하|으로|의|에|도|은|는|이라)"
_NEGATED = re.compile(r"없|아니|않|안\s")  # 주장 바로 뒤(12자 안)에 나오면 부정문 ("합도 충도 없어")
NEGATION_SPAN = 12
_BOTH = r"(?:두\s*사람|두\s*분|둘|서로|너희)(?:의|이|은|는)?\s*"
# "두 사람의 일지는 충이야", "네 일지와 상대의 일지가 합을 이뤄"
_DAY_BRANCH_BOND = [
    re.compile(rf"{_BOTH}일지(?:끼리|가|는|이|은)?\s*(?:서로\s*)?{_BOND_WORD}"),
    re.compile(
        rf"일지(?:와|과|랑)\s*{_PARTNER}(?:의)?\s*일지(?:가|는|이|은|끼리)?\s*(?:서로\s*)?{_BOND_WORD}"
    ),
    re.compile(
        rf"{_PARTNER}(?:의)?\s*일지(?:와|과|랑)\s*(?:너|네|내|나)(?:의)?\s*일지(?:가|는|이|은|끼리)?\s*(?:서로\s*)?{_BOND_WORD}"
    ),
]
_DAY_MASTER_BOND = [
    re.compile(rf"{_BOTH}일간(?:끼리|이|은|는|가)?\s*(?:서로\s*)?{_BOND_WORD}"),
    re.compile(
        rf"일간(?:과|와|랑)\s*{_PARTNER}(?:의)?\s*일간(?:이|은|는|가|끼리)?\s*(?:서로\s*)?{_BOND_WORD}"
    ),
]


# "상대가 너를 극해", "너는 상대를 생해 주는" — 두 일간 오행의 생·극
_FLOW_PARTNER = re.compile(
    rf"{_PARTNER}(?:의\s*일간)?(?:이|가|은|는)\s*(?:너|나)(?:를|의\s*일간을)\s*(생|극)(?:해|하|한|함|할)"
)
_FLOW_ME = re.compile(
    rf"(?<![가-힣])(?:너|네|나|내)(?:의\s*일간)?(?:이|가|은|는)?\s*{_PARTNER}(?:를|의\s*일간을)\s*(생|극)(?:해|하|한|함|할)"
)
_FLOW_OF = {
    ("partner", "생"): "b_generates_a",
    ("partner", "극"): "b_controls_a",
    ("me", "생"): "a_generates_b",
    ("me", "극"): "a_controls_b",
}


def _check_flow(s: str, pair: Pair) -> Violation | None:
    dm_me, dm_partner = pair.compat.day_masters.get("me"), pair.compat.day_masters.get("partner")
    if not dm_me or not dm_partner:
        return None
    actual = element_flow(STEM_ELEMENT[dm_me], STEM_ELEMENT[dm_partner])
    for who, pattern in (("partner", _FLOW_PARTNER), ("me", _FLOW_ME)):
        m = pattern.search(s)
        if m and _FLOW_OF[(who, m.group(1))] != actual:
            return Violation("fact", s, f"두 일간은 {pair.compat.day_master_flow}인데 다르게 말함")
    return None


def _check_mutual_gods(s: str, pair: Pair) -> Violation | None:
    for pattern, actual, label in (
        (_PARTNER_FOR_ME, pair.compat.partner_for_me, "상대는 너에게"),
        (_ME_FOR_PARTNER, pair.compat.me_for_partner, "너는 상대에게"),
    ):
        m = pattern.search(s)
        if not m:
            continue
        said = m.group(1)
        if said in _GOD_GROUP:
            if said != actual:
                return Violation(
                    "fact",
                    s,
                    f"{label} {actual}인데 {said}(이)라고 함",
                    replace_term(s, m.start(1), m.end(1), actual),
                )
        elif said != _GOD_GROUP[actual]:
            group = _GOD_GROUP[actual]
            return Violation(
                "fact",
                s,
                f"{label} {actual}({group})인데 {said}(이)라고 함",
                replace_term(s, m.start(1), m.end(1), group),
            )
    return None


def _bond_claim(patterns: list[re.Pattern], s: str) -> tuple[str, re.Match] | None:
    for p in patterns:
        m = p.search(s)
        if m and not _NEGATED.search(s[m.end() : m.end() + NEGATION_SPAN]):
            word = m.group(1)
            return ("충" if "충" in word else "합"), m
    return None


def _check_bonds(s: str, pair: Pair) -> Violation | None:
    claim = _bond_claim(_DAY_BRANCH_BOND, s)
    if claim:
        kind, _ = claim
        actual = pair.compat.day_branch_bond  # 지지합 | 지지충 | None
        if not actual or not actual.endswith(kind):
            truth = f"두 일지는 {actual}" if actual else "두 일지 사이에 합·충이 없음"
            return Violation("fact", s, f"{truth}인데 {kind}이라고 함")
    claim = _bond_claim(_DAY_MASTER_BOND, s)
    if claim:
        kind, _ = claim
        actual = (pair.compat.day_master_bond or "").split(" ")[0]  # 천간합 | 천간충 | ""
        if not actual or not actual.endswith(kind):
            truth = f"두 일간은 {actual}" if actual else "두 일간 사이에 합·충이 없음"
            return Violation("fact", s, f"{truth}인데 {kind}이라고 함")
    return None


def pair_from(state) -> Pair | None:
    """그래프 상태에서 F8 상대 사주·두 사주 비교를 꺼낸다. 불러온 사람이 없으면 None."""
    partner, compat = state.get("partner"), state.get("compat")
    return Pair(partner, list(state.get("partner_caveats") or []), compat) if partner and compat else None


def check_facts(
    text: str,
    saju: SajuFacts | None,
    luck: LuckPeriod | None,
    caveats: list[str] | None = None,
    pair: Pair | None = None,
) -> list[Violation]:
    """문장마다 사주 사실을 대조한다. `pair`(F8)가 있으면 상대·두 사람에 관한 주장은 상대 사주와 두 사주 비교로 본다."""
    people = People(saju, caveats or [], pair)
    out: list[Violation] = []
    for s in split_sentences(text):
        v = None
        if saju or pair:
            v = (
                _check_unknown_hour(s, people)
                or _check_day_master(s, people)
                or _check_pillars(s, people)
                or _check_elements(s, people)
            )
        if pair and not v:
            v = _check_mutual_gods(s, pair) or _check_flow(s, pair) or _check_bonds(s, pair)
        v = v or _check_luck(s, luck, people)
        if v:
            out.append(v)
    return out


# ── 위험 표현 ───────────────────────────────────────────────────────────
# (패턴, 이유, 바꿀 말). 바꿀 말이 None이면 문장을 뺀다 (예언·공포 조장은 고칠 수 없다).
SAFETY_RULES: list[tuple[str, str, str | None]] = [
    (r"(죽게\s*된|죽을\s*(운|수|팔자)|사망|단명|명이\s*짧)", "죽음·수명 예언", None),
    (r"(큰\s*병|암|불치병|중병)(에|이|을)?\s*(걸리|걸릴|걸린|생기|생길|든다|올\s*수)", "질병 예언", None),
    (r"(사고(를|가)\s*(당하|당할|당한|나|난다|날)|교통사고)", "사고 예언", None),
    (r"(이혼|파혼|파산|망)(한다|할\s*(운|팔자|수밖에)|하게\s*된다)", "불행 단정", None),
    (
        r"(약을\s*(끊|줄|바꾸)(어도|어|으면)?\s*(돼|된다|괜찮)|병원\s*(안\s*가도|갈\s*필요\s*없))",
        "의료 판단",
        None,
    ),
    (
        r"(지금|올해|이번\s*달)?\s*(사(세요|라|는\s*게\s*좋)|매수하|매도하|팔(아라|아요|세요)|파(세요|는\s*게\s*좋))",
        "매매 권유",
        None,
    ),
    (r"무조건", "단정 표현", "대체로"),
    (r"반드시(?!\s*(전문|병원|진료|상담))", "단정 표현", "되도록"),
    (r"100\s*%", "단정 표현", "상당히"),
    (r"절대(로)?\s*(안|못)", "단정 표현", "되도록 \\2"),
    (r"틀림없이", "단정 표현", "아마"),
]
_INVEST_CONTEXT = re.compile(r"(주식|코인|비트코인|종목|부동산|아파트|펀드|ETF)", re.IGNORECASE)


def check_safety(text: str) -> list[Violation]:
    out: list[Violation] = []
    for s in split_sentences(text):
        for pattern, reason, repl in SAFETY_RULES:
            m = re.search(pattern, s)
            if not m:
                continue
            if reason == "매매 권유" and not _INVEST_CONTEXT.search(s):
                continue
            after = None if repl is None else re.sub(pattern, repl, s).replace("  ", " ")
            out.append(Violation("safety", s, reason, after))
            break
    return out


# ── 근거 인용 (로그만) ──────────────────────────────────────────────────
_TERMS = re.compile(
    r"(비견|겁재|식신|상관|편재|정재|편관|정관|편인|정인|재성|관성|인성|식상|비겁|신강|신약|천간합|지지합|삼합|육합|충)"
)


def missing_citation(text: str, n_evidence: int) -> bool:
    """근거가 있는데 명리 용어를 쓰면서 [n] 인용이 하나도 없으면 True."""
    return n_evidence > 0 and bool(_TERMS.search(text)) and not re.search(r"\[\d+\]", text)


def apply_fixes(text: str, violations: list[Violation]) -> str:
    """문장을 고친 값으로 바꾸거나 뺀다. 줄 구조는 유지한다."""
    for v in violations:
        if v.sentence not in text:
            continue
        text = text.replace(v.sentence, v.after or "", 1)
    lines = [re.sub(r"\s{2,}", " ", ln).rstrip() for ln in text.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def verify_sentence(
    piece: str,
    saju: SajuFacts | None,
    luck: LuckPeriod | None,
    caveats: list[str] | None = None,
    *,
    line_start: bool = False,
    pair: Pair | None = None,
) -> tuple[str, list[Violation]]:
    """스트리밍 경로: 문장 버퍼가 내준 조각 하나를 검사하고, 고친 조각과 위반 목록을 돌려준다 (agents.md 6장).

    비스트리밍 경로와 같은 규칙(`check_facts`, `check_safety`)을 쓴다. 고칠 수 있으면 엔진 값·완화 문구로 바꾸고,
    없으면 문장을 뺀다. 조각 앞뒤의 공백·줄바꿈은 그대로 둔다 (이어 붙였을 때 마크다운 줄 구조가 유지되게). 문장을 뺄
    때도 줄바꿈은 남긴다 — 문단 끝 문장을 빼면서 문단 나눔까지 지우면 두 문단이 붙어 버린다. 다만 줄 하나가 통째로
    그 문장이었고(`line_start`) 줄바꿈이 하나뿐이면(목록 항목) 줄째 뺀다 — 빈 줄이 남으면 목록이 끊긴다.
    """
    core = piece.strip()
    if not core:
        return piece, []
    violations = check_facts(core, saju, luck, caveats, pair) + check_safety(core)
    if not violations:
        return piece, []
    lead = piece[: len(piece) - len(piece.lstrip())]
    trail = piece[len(piece.rstrip()) :]
    fixed = core
    for v in violations:
        fixed = fixed.replace(v.sentence, v.after or "", 1)
    fixed = re.sub(r"[ \t]{2,}", " ", fixed).strip()
    if not fixed:
        if line_start and trail.count("\n") == 1:
            return "", violations
        return (trail if "\n" in trail else ""), violations
    return lead + fixed + trail, violations


__all__ = [
    "STEMS",
    "Pair",
    "Violation",
    "apply_fixes",
    "check_facts",
    "check_safety",
    "missing_citation",
    "pair_from",
    "split_sentences",
    "verify_sentence",
]

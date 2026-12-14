"""두 사주의 관계 (F8 궁합, features.md F8 "계산"). LLM 없이 표로만 계산한다.

계산하는 것 (features.md F8: 일간 관계·합충, 오행 보완, 서로의 십성, 올해 세운이 두 사람에게 주는 영향):
- **일간 관계:** 두 일간 오행의 생·극·같음, 두 일간끼리의 천간합·천간충.
- **서로의 십성:** 상대 일간이 내 일간 기준으로 어떤 십성인지, 그 반대.
- **두 원국 사이의 합·충:** A의 기둥과 B의 기둥을 모두 짝지어 천간합·천간충·지지합(육합)·지지충. 한 사람 안의 합·충
  (`engine.relations`)과 같은 표를 쓴다. 시주를 모르는 사람의 시주는 보지 않는다.
- **오행 보완:** 한쪽에 적은 오행을 다른 쪽이 넉넉히 가진 경우, 두 사람 모두 많거나 모두 적은 오행.
- **세운:** 그해 세운 천간·지지가 각자에게 무슨 십성인지, 세운 지지가 각자의 일지와 합·충을 이루는지.

입력은 저장된 엔진 결과에서 꺼낸 기둥 글자("甲子", 시주 미상은 None)와 오행 비율(%)이라 엔진을 다시 돌리지 않는다.
결과는 "A"(나)·"B"(상대) 기준의 값이고, 화면·프롬프트에 쓸 말("나"·"상대")은 부르는 쪽이 붙인다.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from saju_engine import tables as T
from saju_engine.engine import seun

POSITIONS = ("year", "month", "day", "hour")
# 오행 보완 기준 (%). 단순 세기(8글자)에서 한 글자가 12.5%라, "적다"는 0~1글자, "넉넉하다"는 2글자 이상,
# "많다"는 3글자 이상이다. 시주를 몰라 6글자면 한 글자가 16.7%라 "적다"는 0글자뿐이다.
LACK_AT = 12.5  # 이하면 적다
PLENTY_AT = 25.0  # 이상이면 넉넉하다
EXCESS_AT = 37.5  # 이상이면 많다 (두 사람 모두 많으면 함께 치우친다)


@dataclass(frozen=True)
class CrossRelation:
    kind: str  # 천간합 | 천간충 | 지지합 | 지지충
    a: str  # A의 기둥 이름 (year …)
    b: str  # B의 기둥 이름
    chars: str  # A 글자 + B 글자
    element: str | None = None  # 합이면 합해서 되는 오행


@dataclass(frozen=True)
class SeunEffect:
    stem_god: str  # 세운 천간이 이 사람에게 무슨 십성인지
    branch_god: str  # 세운 지지(본기)가 무슨 십성인지
    day_branch: str | None  # 세운 지지와 일지의 관계: 지지합 | 지지충 | None


@dataclass
class Compatibility:
    day_master_a: str
    day_master_b: str
    # 일간 오행 관계: same | a_generates_b | b_generates_a | a_controls_b | b_controls_a
    day_master_flow: str
    day_master_bond: CrossRelation | None  # 두 일간의 천간합·천간충
    b_for_a: str  # B 일간이 A에게 무슨 십성인지
    a_for_b: str
    relations: list[CrossRelation]  # 두 원국 사이의 합·충 (일간끼리 포함)
    a_lacks_b_fills: list[str]  # A에게 적은데 B에게 넉넉한 오행
    b_lacks_a_fills: list[str]
    both_excess: list[str]  # 두 사람 모두 많은 오행
    both_lack: list[str]  # 두 사람 모두 적은 오행
    seun_year: int
    seun_pillar: str
    seun_a: SeunEffect
    seun_b: SeunEffect
    notes: list[str] = field(default_factory=list)  # 시주 미상처럼 비교에 한계가 있는 점


def element_flow(a: str, b: str) -> str:
    """두 오행의 관계. a·b는 "목" 같은 오행 이름."""
    if a == b:
        return "same"
    if T.generates(a, b):
        return "a_generates_b"
    if T.generates(b, a):
        return "b_generates_a"
    if T.controls(a, b):
        return "a_controls_b"
    return "b_controls_a"


def _weight(r: CrossRelation) -> int:
    """중요한 것부터: 두 일주끼리(일간·일지) → 한쪽이 일주 → 나머지."""
    return -(r.a == "day") - (r.b == "day")


def cross_relations(
    pillars_a: dict[str, str | None], pillars_b: dict[str, str | None]
) -> list[CrossRelation]:
    """A의 기둥과 B의 기둥 사이의 천간합·천간충·지지합(육합)·지지충. 두 일주끼리의 관계를 먼저, 같은 무게면
    기둥 순서(연→시)대로 — 화면·프롬프트가 앞에서부터 몇 개만 쓰기 때문이다."""
    out: list[CrossRelation] = []
    for ka in POSITIONS:
        pa = pillars_a.get(ka)
        if not pa:
            continue
        for kb in POSITIONS:
            pb = pillars_b.get(kb)
            if not pb:
                continue
            stems, branches = frozenset(pa[0] + pb[0]), frozenset(pa[1] + pb[1])
            if stems in T.STEM_COMBOS:
                out.append(CrossRelation("천간합", ka, kb, pa[0] + pb[0], T.STEM_COMBOS[stems]))
            if stems in T.STEM_CLASHES:
                out.append(CrossRelation("천간충", ka, kb, pa[0] + pb[0]))
            if branches in T.BRANCH_COMBOS:
                out.append(CrossRelation("지지합", ka, kb, pa[1] + pb[1], T.BRANCH_COMBOS[branches]))
            if branches in T.BRANCH_CLASHES:
                out.append(CrossRelation("지지충", ka, kb, pa[1] + pb[1]))
    return sorted(out, key=_weight)  # 안정 정렬이라 같은 무게 안의 순서는 그대로


def _seun_effect(day_master: str, day_branch: str, pillar: str) -> SeunEffect:
    pair = frozenset(day_branch + pillar[1])
    bond = "지지합" if pair in T.BRANCH_COMBOS else "지지충" if pair in T.BRANCH_CLASHES else None
    return SeunEffect(
        stem_god=T.ten_god(day_master, pillar[0]),
        branch_god=T.ten_god(day_master, T.main_stem(pillar[1])),
        day_branch=bond,
    )


def compare(
    pillars_a: dict[str, str | None],
    elements_a: dict[str, float],
    pillars_b: dict[str, str | None],
    elements_b: dict[str, float],
    year: int,
) -> Compatibility:
    """두 사주(기둥 글자 + 오행 비율)를 비교한다. 일주는 둘 다 있어야 한다."""
    day_a, day_b = pillars_a.get("day"), pillars_b.get("day")
    if not day_a or not day_b:
        raise ValueError("일주가 없는 사주는 비교할 수 없다")
    dm_a, dm_b = day_a[0], day_b[0]
    relations = cross_relations(pillars_a, pillars_b)
    bond = next((r for r in relations if r.a == "day" and r.b == "day" and r.kind.startswith("천간")), None)

    def lacks(el: dict[str, float], name: str) -> bool:
        return el.get(name, 0) <= LACK_AT

    def plenty(el: dict[str, float], name: str, at: float = PLENTY_AT) -> bool:
        return el.get(name, 0) >= at

    pillar = seun(year).text
    notes = []
    if not pillars_a.get("hour") or not pillars_b.get("hour"):
        notes.append("시주 미상 — 시주가 낀 합·충은 볼 수 없음")
    return Compatibility(
        day_master_a=dm_a,
        day_master_b=dm_b,
        day_master_flow=element_flow(T.STEM_ELEMENT[dm_a], T.STEM_ELEMENT[dm_b]),
        day_master_bond=bond,
        b_for_a=T.ten_god(dm_a, dm_b),
        a_for_b=T.ten_god(dm_b, dm_a),
        relations=relations,
        a_lacks_b_fills=[e for e in T.ELEMENTS if lacks(elements_a, e) and plenty(elements_b, e)],
        b_lacks_a_fills=[e for e in T.ELEMENTS if lacks(elements_b, e) and plenty(elements_a, e)],
        both_excess=[
            e for e in T.ELEMENTS if plenty(elements_a, e, EXCESS_AT) and plenty(elements_b, e, EXCESS_AT)
        ],
        both_lack=[e for e in T.ELEMENTS if lacks(elements_a, e) and lacks(elements_b, e)],
        seun_year=year,
        seun_pillar=pillar,
        seun_a=_seun_effect(dm_a, day_a[1], pillar),
        seun_b=_seun_effect(dm_b, day_b[1], pillar),
        notes=notes,
    )

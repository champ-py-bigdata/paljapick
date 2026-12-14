"""`compare_saju` 도구 (features.md 4장, F8 궁합) — 두 사주의 관계를 엔진(saju_engine/compat.py)으로 계산해
`CompatibilityFacts`로 옮긴다. LLM을 쓰지 않는다.

- 말은 "나"(상담하는 사용자)·"상대"(불러온 사람) 기준이다. 이름·생년월일은 넣지 않는다 (LLM에 보내는 값이라).
- 상대 명식은 등록한 사용자의 상담에서만 쓴다: `compare_saju`는 두 사주가 모두 그 사용자의 것일 때만 계산한다.
"""

from __future__ import annotations

from datetime import date

from django.utils import timezone

from agents.state import CompatibilityFacts
from core.models import SajuReading
from core.saju import ensure_analysis
from saju_engine.compat import Compatibility, CrossRelation, compare
from saju_engine.tables import BRANCH_ELEMENT, BRANCH_KO, STEM_ELEMENT, STEM_KO

POSITION_KO = {"year": "연", "month": "월", "day": "일", "hour": "시"}
MAX_PAIR_LINES = 3  # 카드에 보여 주는 두 원국 사이의 합·충 수
_FLOW = {
    "same": "{a}와 {b}는 같은 오행",
    "a_generates_b": "{a}가 {b}를 생해 줌",
    "b_generates_a": "{b}가 {a}를 생해 줌",
    "a_controls_b": "{a}가 {b}를 극함",
    "b_controls_a": "{b}가 {a}를 극함",
}


def _dm(who: str, stem: str) -> str:
    return f"{who}({stem} {STEM_ELEMENT[stem]})"


def relation_text(r: CrossRelation) -> str:
    """ "내 일지-상대 일지 子午 지지충", "내 월간-상대 일간 乙庚 천간합(금)"."""
    part = "간" if r.kind.startswith("천간") else "지"
    element = f"({r.element})" if r.element else ""
    return f"내 {POSITION_KO[r.a]}{part}-상대 {POSITION_KO[r.b]}{part} {r.chars} {r.kind}{element}"


def _seun_text(c: Compatibility, me: bool) -> str:
    effect = c.seun_a if me else c.seun_b
    who = "나" if me else "상대"
    text = (
        f"세운 천간 {c.seun_pillar[0]}은 {who}에게 {effect.stem_god}, "
        f"지지 {c.seun_pillar[1]}는 {effect.branch_god}"
    )
    if effect.day_branch:
        text += f" · {'내' if me else '상대'} 일지와 {effect.day_branch}"
    return text


def facts_from(
    c: Compatibility,
    *,
    partner_reading_id: int,
    relation: str,
    elements_me: dict[str, float],
    elements_partner: dict[str, float],
    partner_daeun: str | None,
) -> CompatibilityFacts:
    def ratio(name: str) -> str:
        return f"나 {elements_me.get(name, 0):g}% · 상대 {elements_partner.get(name, 0):g}%"

    bond = c.day_master_bond
    day_branch = next(
        (r for r in c.relations if r.a == "day" and r.b == "day" and r.kind.startswith("지지")), None
    )
    return CompatibilityFacts(
        partner_reading_id=partner_reading_id,
        relation=relation,
        day_masters={"me": c.day_master_a, "partner": c.day_master_b},
        day_master_flow=_FLOW[c.day_master_flow].format(
            a=_dm("나", c.day_master_a), b=_dm("상대", c.day_master_b)
        ),
        day_master_bond=f"{bond.kind} {bond.chars}{f'({bond.element})' if bond.element else ''}"
        if bond
        else None,
        partner_for_me=c.b_for_a,
        me_for_partner=c.a_for_b,
        relations=[relation_text(r) for r in c.relations],
        complements=[f"나에게 적은 {e}를 상대가 채워 줌 ({ratio(e)})" for e in c.a_lacks_b_fills]
        + [f"상대에게 적은 {e}를 내가 채워 줌 ({ratio(e)})" for e in c.b_lacks_a_fills],
        shared=[f"두 사람 모두 {e}가 많음 ({ratio(e)})" for e in c.both_excess]
        + [f"두 사람 모두 {e}가 적음 ({ratio(e)})" for e in c.both_lack],
        seun={
            "year": str(c.seun_year),
            "pillar": c.seun_pillar,
            "me": _seun_text(c, True),
            "partner": _seun_text(c, False),
        },
        partner_daeun=partner_daeun,
        notes=list(c.notes),
        day_branch_bond=day_branch.kind if day_branch else None,
    )


def pillars_of(raw: dict) -> dict[str, str | None]:
    return {k: (raw.get(k) or {}).get("text") if raw.get(k) else None for k in POSITION_KO}


def compat_for(
    me: dict, partner_reading: SajuReading, partner_raw: dict, *, year: int, partner_daeun: str | None
) -> CompatibilityFacts:
    """SajuAnalyst용: 이미 읽어 둔 두 엔진 결과(raw)로 비교한다."""
    c = compare(pillars_of(me), me["elements"], pillars_of(partner_raw), partner_raw["elements"], year)
    return facts_from(
        c,
        partner_reading_id=partner_reading.id,
        relation=partner_reading.get_relation_display() if partner_reading.relation else "",
        elements_me=me["elements"],
        elements_partner=partner_raw["elements"],
        partner_daeun=partner_daeun,
    )


def compare_saju(
    user_id: int, reading_id_a: int, reading_id_b: int, *, on: date
) -> CompatibilityFacts | None:
    """도구 표(features.md 4장)의 `compare_saju(reading_id_a, reading_id_b)`. 두 사주가 모두 이 사용자의 것이고
    계산할 수 있을 때만 결과를 준다. A가 "나", B가 "상대"다."""
    from agents.nodes.saju_analyst import current_luck  # 순환 import를 피하려고 여기서

    rows = {r.id: r for r in SajuReading.objects.filter(user_id=user_id, id__in=[reading_id_a, reading_id_b])}
    a, b = rows.get(reading_id_a), rows.get(reading_id_b)
    if a is None or b is None or a.id == b.id:
        return None
    raw_a, raw_b = ensure_analysis(a), ensure_analysis(b)
    if raw_a is None or raw_b is None:
        return None
    return compat_for(
        raw_a, b, raw_b, year=on.year, partner_daeun=current_luck(raw_b, on, with_month=False).daeun
    )


ELEMENT_CSS = {"목": "wood", "화": "fire", "토": "earth", "금": "metal", "수": "water"}  # 화면의 el-* 색


def _pillar_cell(pos: str, pillar: dict | None) -> dict:
    if not pillar:
        return {"pos": f"{POSITION_KO[pos]}주", "stem": None, "branch": None, "ko": "모름"}
    stem, branch = pillar["stem"], pillar["branch"]
    return {
        "pos": f"{POSITION_KO[pos]}주",
        "stem": stem,
        "branch": branch,
        "stem_el": ELEMENT_CSS[STEM_ELEMENT[stem]],
        "branch_el": ELEMENT_CSS[BRANCH_ELEMENT[branch]],
        "ko": STEM_KO[stem] + BRANCH_KO[branch],
    }


def pair_card(me: SajuReading, partner: SajuReading) -> dict | None:
    """상담 화면에 넣는 "두 명식 나란히" 카드 값 (features.md F8). 이름은 화면에만 쓴다."""
    raw_me, raw_partner = ensure_analysis(me), ensure_analysis(partner)
    if raw_me is None or raw_partner is None:
        return None

    def side(reading: SajuReading, raw: dict, label: str) -> dict:
        dm = raw["day_master"]
        return {
            "label": label,
            "detail": reading.get_relation_display() if reading.target_type == "OTHER" else "",
            "day_master": dm,
            "day_master_ko": f"{STEM_KO[dm]}{STEM_ELEMENT[dm]}",
            "day_master_el": ELEMENT_CSS[STEM_ELEMENT[dm]],
            # 명식표처럼 시·일·월·연 순서. 시주를 모르면 글자 없이
            "pillars": [_pillar_cell(k, raw.get(k)) for k in ("hour", "day", "month", "year")],
        }

    facts = compat_for(raw_me, partner, raw_partner, year=timezone.localdate().year, partner_daeun=None)
    # 두 일간의 천간합·충은 relations 맨 앞에 있으므로 따로 넣지 않는다
    lines = [
        f"상대는 나에게 {facts.partner_for_me}, 나는 상대에게 {facts.me_for_partner}",
        facts.day_master_flow,
        *facts.relations[:MAX_PAIR_LINES],
    ]
    return {
        "me": side(me, raw_me, "나"),
        "partner": side(partner, raw_partner, partner.name or "함께 볼 사람"),
        "lines": lines,
    }

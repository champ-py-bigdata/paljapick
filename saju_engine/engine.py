"""만세력 계산 엔진 (design.md 4장).

입력: 출생 정보(달력 날짜·시계 시각) + 성별 + SajuConfig
출력: SajuFacts — 네 기둥, 오행·십성 비율, 지장간, 신강·신약, 12운성, 대운, 합·충

흐름
1. 음력이면 양력으로 바꾼다 (윤달 포함).
2. 시계 시각을 Asia/Seoul tz로 해석해 UTC로 바꾼다 (1908~1911·1954~1961 UTC+8:30, 서머타임 반영).
3. 연주·월주는 UTC 순간을 절기 표와 비교한다 (입춘에 해가, 절입에 달이 바뀐다).
4. 일주·시주는 "보정 시각"으로 정한다. 기본은 UTC+8:30 (30분 보정).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from korean_lunar_calendar import KoreanLunarCalendar

from saju_engine import tables as T
from saju_engine.astro import equation_of_time_minutes
from saju_engine.terms import JIE_INDEXES, next_jie, previous_jie

ENGINE_VERSION = "1.3.0"
SEOUL = ZoneInfo("Asia/Seoul")

# 신강·신약 (design.md 4.1 "팔자픽 기준"). 바꾸면 ENGINE_VERSION을 올린다.
STRENGTH_POINTS = {
    "month_branch": 30,
    "day_branch": 15,
    "year_stem": 10,
    "month_stem": 10,
    "hour_stem": 10,
    "year_branch": 10,
    "hour_branch": 15,
}
STRONG_AT, WEAK_AT = 55, 45
# 지지 뿌리 (1.2.0): 월지를 뺀 지지는 지장간 가운데 일간을 돕는 글자가 있으면 그 자리(정기·중기·여기)만큼 점수를 준다.
# 여럿이 도우면 가장 큰 것 하나만 센다. 월지는 사령으로 본다 (득령).
ROOT_WEIGHT = {"정기": 1.0, "중기": 0.5, "여기": 0.3}
# 점수 단계 (1.2.0). 판정(신강·중화·신약)은 그대로 두고, 화면·상담에는 단계를 함께 보여 준다.
STRENGTH_LEVELS = [
    (15, "극신약"),
    (30, "태약"),
    (WEAK_AT, "신약"),
    (STRONG_AT - 0.1, "중화"),
    (70 - 0.1, "신강"),
    (85 - 0.1, "태강"),
]
TOP_LEVEL = "극신강"
DAEUN_COUNT = 10


@dataclass(frozen=True)
class SajuConfig:
    time_correction: Literal["kr_30min", "none", "longitude", "true_solar"] = "kr_30min"
    day_boundary: Literal["jasi_23", "yajasi_split", "midnight"] = "jasi_23"
    strength_method: Literal["weighted", "three_criteria"] = "weighted"
    element_count: Literal["simple", "hidden_weighted"] = "hidden_weighted"  # 1.2.0부터 지장간 가중이 기본
    twelve_stages: Literal["yang_saeng_eum_sa", "eum_yang_dong_saeng"] = "yang_saeng_eum_sa"
    birth_longitude: float | None = None  # longitude·true_solar일 때만 (서울 126.98)
    # 오행 해석 보정 (4.3, 팔자픽 기준). 네 기둥은 바꾸지 않고 오행 비율만 바꾼다.
    hap_transform: bool = False  # 합에 따른 오행 변화
    johu_gungseong: bool = True  # 조후·궁성 (1.2.0부터 기본으로 켬)

    def hash(self) -> str:
        raw = json.dumps(asdict(self), sort_keys=True)
        return hashlib.sha1(raw.encode()).hexdigest()[:12]  # noqa: S324 — 캐시 키일 뿐

    def describe(self) -> str:
        """Counselor 프롬프트·화면에 넣는 한 줄."""
        corr = {
            "kr_30min": "30분 보정",
            "none": "보정 없음",
            "longitude": "경도 보정",
            "true_solar": "진태양시",
        }
        jasi = {"jasi_23": "자시부터 다음 날", "yajasi_split": "야자시/조자시 적용", "midnight": "0시 기준"}
        parts = [corr[self.time_correction], jasi[self.day_boundary]]
        if self.hap_transform:
            parts.append("합 오행 변화")
        if self.johu_gungseong:
            parts.append("조후·궁성")
        return " · ".join(parts)


@dataclass(frozen=True)
class BirthInput:
    birth_date: date  # 사용자가 입력한 날짜 (음력이면 음력 날짜)
    birth_time: time | None  # 시계 시각. 모르면 None
    calendar: Literal["SOLAR", "LUNAR"] = "SOLAR"
    is_leap_month: bool = False
    gender: Literal["M", "F", ""] = ""


@dataclass(frozen=True)
class Pillar:
    stem: str
    branch: str

    @property
    def text(self) -> str:
        return self.stem + self.branch

    @property
    def ko(self) -> str:
        return T.STEM_KO[self.stem] + T.BRANCH_KO[self.branch]

    @property
    def index(self) -> int:
        return T.ganzhi_index(self.stem, self.branch)

    @classmethod
    def from_index(cls, i: int) -> Pillar:
        g = T.ganzhi(i % 60)
        return cls(g[0], g[1])


@dataclass(frozen=True)
class StrengthItem:
    key: str  # month_branch …
    label: str  # 득령 / 득지 / 득세
    char: str
    helps: bool  # 돕는 글자(뿌리 포함)가 하나라도 있는지
    points: float
    max_points: int
    note: str = ""


@dataclass(frozen=True)
class StrengthDetail:
    items: list[StrengthItem]
    total: float  # 100점 만점으로 환산한 점수 (시주를 모르면 75점 만점을 환산)
    deukryeong: bool
    deukji: bool
    deukse: bool
    commander: str  # 사령 천간
    commander_role: str  # 여기·중기·정기
    level: str = ""  # 극신약 · 태약 · 신약 · 중화 · 신강 · 태강 · 극신강 (세 기준 방식이면 판정과 같다)


@dataclass(frozen=True)
class DaeunPeriod:
    pillar: Pillar
    start: date  # 이 대운이 시작하는 날
    start_age: int  # 시작할 때 만 나이
    ten_god_stem: str
    ten_god_branch: str


@dataclass(frozen=True)
class Relation:
    kind: Literal["천간합", "천간충", "지지합", "지지충"]
    a: str  # 기둥 이름
    b: str
    chars: str
    element: str | None = None


@dataclass(frozen=True)
class Yongsin:
    """용신·희신 (팔자픽 기준: 억부 우선 + 조후 확인, design.md 4.1)."""

    yongsin: str  # 오행 (목화토금수)
    huisin: str
    yongsin_god: str  # 일간 기준 묶음 (비겁·식상·재성·관성·인성)
    huisin_god: str
    method: str  # 억부 | 조후
    reason: str
    johu: str | None = None  # 계절상 필요한 오행 (여름 수, 겨울 화). 봄·가을은 None
    johu_agrees: bool | None = None  # 용신·희신에 조후 오행이 들어 있는지
    joseup: list[str] = field(default_factory=list)  # 원국 조토·습토가 더위·추위에 주는 영향 (1.3.0)


@dataclass
class SajuFacts:
    year: Pillar
    month: Pillar
    day: Pillar
    hour: Pillar | None
    day_master: str
    elements: dict[str, float]  # 목화토금수 비율 (%). 설정의 해석 보정을 적용한 값
    elements_plain: dict[str, float]  # 보정 전 비율 (element_count 방식만 적용)
    element_notes: list[str]  # 적용된 보정 설명 ("甲己 합 → 토", "월지 2배" …)
    ten_gods: dict[str, float]  # 십성 비율 (%), 일간 제외
    hidden_stems: dict[str, list[str]]  # 기둥별 지장간
    pillar_ten_gods: dict[str, dict[str, str]]  # 기둥별 {"stem": 십성, "branch": 십성}
    strength: Literal["신강", "신약", "중화"]
    strength_detail: StrengthDetail
    twelve_stages: dict[str, str]  # 일간 기준 기둥별 12운성
    daeun: list[DaeunPeriod]
    daeun_forward: bool | None
    relations: list[Relation]
    solar_date: date  # 양력으로 바꾼 출생일
    corrected_time: datetime | None  # 일주·시주 판단에 쓴 보정 시각 (tz 없음)
    birth_utc: datetime | None
    config: SajuConfig
    caveats: list[str] = field(default_factory=list)
    yongsin: Yongsin | None = None
    jasi_alternative: SajuFacts | None = None
    engine_version: str = ENGINE_VERSION

    @property
    def pillars(self) -> dict[str, Pillar | None]:
        return {"year": self.year, "month": self.month, "day": self.day, "hour": self.hour}

    def to_json(self) -> dict:
        """calc_json에 저장하는 모양 (date는 문자열로)."""

        def conv(o):
            if isinstance(o, datetime | date | time):
                return o.isoformat()
            if isinstance(o, Pillar):
                return {"stem": o.stem, "branch": o.branch, "text": o.text, "ko": o.ko}
            if isinstance(o, dict):
                return {k: conv(v) for k, v in o.items()}
            if isinstance(o, list | tuple):
                return [conv(v) for v in o]
            if hasattr(o, "__dataclass_fields__"):
                return {k: conv(getattr(o, k)) for k in o.__dataclass_fields__}
            return o

        data = conv(self)
        data["config_hash"] = self.config.hash()
        if self.jasi_alternative is not None:
            alt = self.jasi_alternative
            data["jasi_alternative"] = {
                "day": conv(alt.day),
                "hour": conv(alt.hour),
                "config": conv(alt.config),
            }
        return data


# ── 1. 날짜·시각 ─────────────────────────────────────────────────────
def to_solar(b: BirthInput) -> date:
    if b.calendar == "SOLAR":
        return b.birth_date
    cal = KoreanLunarCalendar()
    ok = cal.setLunarDate(b.birth_date.year, b.birth_date.month, b.birth_date.day, b.is_leap_month)
    if not ok:
        raise ValueError("없는 음력 날짜예요. 윤달 여부를 확인해 주세요.")
    return date.fromisoformat(cal.SolarIsoFormat())


def to_utc(solar: date, clock: time) -> datetime:
    """시계 시각 → UTC. 서머타임이 끝나며 같은 시각이 두 번 오면 앞의 것(fold=0)으로 본다."""
    local = datetime.combine(solar, clock).replace(tzinfo=SEOUL)
    return local.astimezone(UTC)


def corrected_local(birth_utc: datetime, cfg: SajuConfig) -> datetime:
    """일주·시주를 정하는 보정 시각 (tz 없는 datetime)."""
    if cfg.time_correction == "kr_30min":
        offset = timedelta(hours=8, minutes=30)
    elif cfg.time_correction == "none":
        offset = timedelta(hours=9)
    else:
        lon = cfg.birth_longitude if cfg.birth_longitude is not None else 126.98
        offset = timedelta(hours=lon / 15)
        if cfg.time_correction == "true_solar":
            offset += timedelta(minutes=equation_of_time_minutes(birth_utc))
    return (birth_utc + offset).replace(tzinfo=None)


# ── 2. 기둥 ──────────────────────────────────────────────────────────
def day_index(d: date) -> int:
    """그날의 60갑자 번호. 1949-10-01 = 甲子(0)."""
    return (d - date(1949, 10, 1)).days % 60


def year_month_pillars(moment_utc: datetime) -> tuple[Pillar, Pillar, datetime, int]:
    """절기 기준 연주·월주. 반환: (연주, 월주, 직전 절입 시각, 그 절기 index)"""
    jie_at, jie_year, jie_idx = previous_jie(moment_utc)
    # 절 순서: 소한(0)=丑월, 입춘(2)=寅월, … 대설(22)=子월
    branch_idx = (JIE_INDEXES.index(jie_idx) + 1) % 12  # 丑=1, 寅=2 …
    # 연은 입춘에 바뀐다. 소한(丑월)은 아직 전해다.
    saju_year = jie_year - 1 if jie_idx == 0 else jie_year
    year_idx = (saju_year - 4) % 60
    year = Pillar.from_index(year_idx)
    # 월간: 연간 × 2 + 2가 寅월 천간 (甲己년 → 丙寅)
    months_from_yin = (branch_idx - 2) % 12
    stem_idx = ((year_idx % 10) * 2 + 2 + months_from_yin) % 10
    month = Pillar(T.STEMS[stem_idx], T.BRANCHES[branch_idx])
    return year, month, jie_at, jie_idx


def hour_branch_index(t: datetime) -> int:
    return ((t.hour + 1) // 2) % 12


def hour_pillar(day_stem_idx: int, branch_idx: int) -> Pillar:
    """시두법: 일간 × 2가 子시 천간 (甲己일 → 甲子시)."""
    stem_idx = (day_stem_idx * 2 + branch_idx) % 10
    return Pillar(T.STEMS[stem_idx], T.BRANCHES[branch_idx])


def day_hour_pillars(local: datetime, cfg: SajuConfig) -> tuple[Pillar, Pillar]:
    d = local.date()
    branch_idx = hour_branch_index(local)
    late_rat = local.hour == 23  # 23:00~23:59 (보정 시각)
    if cfg.day_boundary == "jasi_23":
        if late_rat:
            d += timedelta(days=1)
        day = Pillar.from_index(day_index(d))
        return day, hour_pillar(T.STEMS.index(day.stem), branch_idx)
    day = Pillar.from_index(day_index(d))
    if cfg.day_boundary == "yajasi_split" and late_rat:
        # 야자시: 일주는 그대로, 시주는 다음 날 子시
        next_day = Pillar.from_index(day_index(d + timedelta(days=1)))
        return day, hour_pillar(T.STEMS.index(next_day.stem), branch_idx)
    return day, hour_pillar(T.STEMS.index(day.stem), branch_idx)


# ── 3. 오행·십성·지장간·12운성 ───────────────────────────────────────
POSITIONS = ["year", "month", "day", "hour"]
POSITION_KO = {"year": "연주", "month": "월주", "day": "일주", "hour": "시주"}


def _ratio(counts: dict[str, float], keys: list[str]) -> dict[str, float]:
    total = sum(counts.values()) or 1
    return {k: round(counts.get(k, 0) * 100 / total, 1) for k in keys}


SEASON_OF = {
    b: season
    for season, bs in {"봄": "寅卯辰", "여름": "巳午未", "가을": "申酉戌", "겨울": "亥子丑"}.items()
    for b in bs
}
JOHU_ELEMENT = {"여름": "화", "겨울": "수"}  # 한난이 치우친 계절만 보정한다
JOHU_POINTS = 1.0
# 조습 (1.3.0): 토 지지 가운데 戌未는 마른 흙(조토), 辰丑은 젖은 흙(습토). 조후에만 반영한다.
DRY_EARTH, WET_EARTH = "戌未", "辰丑"
JOSEUP_POINTS = 0.5
GUNGSEONG_MONTH_WEIGHT = 2.0
ADJACENT = [("year", "month"), ("month", "day"), ("day", "hour")]


def _clashed(char: str, pillars: dict[str, Pillar | None], stem: bool) -> bool:
    chars = [(p.stem if stem else p.branch) for p in pillars.values() if p is not None]
    table = T.STEM_CLASHES if stem else T.BRANCH_CLASHES
    return any(frozenset(char + other) in table for other in chars if other != char)


def hap_transforms(pillars: dict[str, Pillar | None]) -> list[tuple[str, str, str, str, str]]:
    """합화가 성립한 짝. 반환: [(위치a, 위치b, "stem"|"branch", 두 글자, 바뀐 오행)]

    팔자픽 기준 (design.md 4.3):
    - 붙어 있는 기둥끼리의 천간합·지지 육합만 본다.
    - 월지 오행이 바뀔 오행과 같거나 그 오행을 생해야 한다 (월령의 도움).
    - 두 글자 중 하나라도 충을 받으면 성립하지 않는다.
    - 일간은 바뀌지 않는다 (일간이 낀 천간합은 보지 않는다).
    """
    month = pillars["month"]
    out = []
    for a, b in ADJACENT:
        pa, pb = pillars[a], pillars[b]
        if pa is None or pb is None:
            continue
        for kind in ("stem", "branch"):
            ca, cb = (pa.stem, pb.stem) if kind == "stem" else (pa.branch, pb.branch)
            if kind == "stem" and "day" in (a, b):
                continue
            table = T.STEM_COMBOS if kind == "stem" else T.BRANCH_COMBOS
            el = table.get(frozenset(ca + cb))
            if el is None:
                continue
            season = T.BRANCH_ELEMENT[month.branch]
            if not (season == el or T.generates(season, el)):
                continue
            if _clashed(ca, pillars, kind == "stem") or _clashed(cb, pillars, kind == "stem"):
                continue
            out.append((a, b, kind, ca + cb, el))
    return out


def joseup(pillars: dict[str, Pillar | None]) -> tuple[float, list[str]]:
    """여름·겨울생의 조후 보정을 원국의 조토·습토로 얼마나 늘리고 줄일지와 설명.

    여름: 戌未(조토)는 더위를 더하고, 辰丑(습토)는 더위를 식힌다.
    겨울: 辰丑(습토)는 추위를 더하고, 戌未(조토)는 추위를 덜어 준다.
    봄·가을은 보지 않는다. 오행 비율·신강·신약에는 토 그대로 센다.
    """
    season = SEASON_OF[pillars["month"].branch]
    if season not in JOHU_ELEMENT:
        return 0.0, []
    feel = "더위" if season == "여름" else "추위"
    adds = DRY_EARTH if season == "여름" else WET_EARTH
    delta, notes = 0.0, []
    for pos in POSITIONS:
        p = pillars[pos]
        if p is None or p.branch not in DRY_EARTH + WET_EARTH:
            continue
        kind = "조토" if p.branch in DRY_EARTH else "습토"
        if p.branch in adds:
            delta += JOSEUP_POINTS
            notes.append(f"{p.branch} {kind}가 {feel}를 더함")
        else:
            delta -= JOSEUP_POINTS
            notes.append(f"{p.branch} {kind}가 {feel}를 {'식힘' if season == '여름' else '덜어 줌'}")
    return delta, notes


def element_ratio(
    pillars: dict[str, Pillar | None], method: str, cfg: SajuConfig | None = None
) -> tuple[dict[str, float], list[str]]:
    """오행 비율과 적용한 보정 설명. cfg가 없으면 해석 보정 없이 센다 (보정 전 비율 · 명식표 토글용)."""
    cfg = cfg or SajuConfig(hap_transform=False, johu_gungseong=False)
    notes: list[str] = []
    changed: dict[tuple[str, str], str] = {}
    if cfg.hap_transform:
        for a, b, kind, chars, el in hap_transforms(pillars):
            changed[(a, kind)] = changed[(b, kind)] = el
            notes.append(f"{chars} {'천간합' if kind == 'stem' else '지지합'} → {el}")
        if not changed:
            notes.append("합 오행 변화: 조건을 갖춘 합 없음")
    counts: dict[str, float] = {}

    def add(e: str, w: float) -> None:
        counts[e] = counts.get(e, 0) + w

    for pos, p in pillars.items():
        if p is None:
            continue
        add(changed.get((pos, "stem"), T.STEM_ELEMENT[p.stem]), 1)
        weight = GUNGSEONG_MONTH_WEIGHT if (cfg.johu_gungseong and pos == "month") else 1
        if (pos, "branch") in changed:
            add(changed[(pos, "branch")], weight)
        elif method == "hidden_weighted":
            for stem, days in T.HIDDEN_STEMS[p.branch]:
                add(T.STEM_ELEMENT[stem], weight * days / 30)
        else:
            add(T.BRANCH_ELEMENT[p.branch], weight)
    if cfg.johu_gungseong:
        notes.append(f"궁성: 월지 {GUNGSEONG_MONTH_WEIGHT:g}배")
        season = SEASON_OF[pillars["month"].branch]
        if season in JOHU_ELEMENT:
            delta, why = joseup(pillars)
            points = max(0.0, JOHU_POINTS + delta)
            add(JOHU_ELEMENT[season], points)
            extra = f" ({', '.join(why)})" if why else ""
            notes.append(f"조후: {season} 출생 → {JOHU_ELEMENT[season]} +{points:g}{extra}")
    return _ratio(counts, T.ELEMENTS), notes


def ten_god_maps(pillars: dict[str, Pillar | None], dm: str) -> tuple[dict, dict[str, float]]:
    per: dict[str, dict[str, str]] = {}
    counts: dict[str, float] = {}
    for pos, p in pillars.items():
        if p is None:
            continue
        stem_god = "일간" if pos == "day" else T.ten_god(dm, p.stem)
        branch_god = T.ten_god(dm, T.main_stem(p.branch))
        per[pos] = {"stem": stem_god, "branch": branch_god}
        for g in (stem_god, branch_god):
            if g != "일간":
                counts[g] = counts.get(g, 0) + 1
    return per, _ratio(counts, T.TEN_GODS)


# ── 4. 신강·신약 ─────────────────────────────────────────────────────
def commander_stem(month_branch: str, since_jie: timedelta) -> tuple[str, str]:
    """사령: 절입 후 지난 날수를 월률분야 표에 대어 월령을 맡은 천간."""
    days = since_jie.total_seconds() / 86400
    rows = T.HIDDEN_STEMS[month_branch]
    roles = T.HIDDEN_ROLE[len(rows)]
    acc = 0.0
    for (stem, n), role in zip(rows, roles, strict=True):
        acc += n
        if days < acc:
            return stem, role
    return rows[-1][0], roles[-1]


def _helps(dm: str, element: str) -> bool:
    me = T.STEM_ELEMENT[dm]
    return element == me or T.generates(element, me)


def branch_root(dm: str, branch: str) -> tuple[float, str]:
    """지지가 일간을 얼마나 받치는지 (0~1)와 설명. 본기가 도우면 1, 아니면 지장간 뿌리 자리만큼."""
    rows = T.HIDDEN_STEMS[branch]
    roles = T.HIDDEN_ROLE[len(rows)]
    best, note = 0.0, ""
    for (stem, _), role in zip(rows, roles, strict=True):
        w = ROOT_WEIGHT[role]
        if w > best and _helps(dm, T.STEM_ELEMENT[stem]):
            best = w
            note = (
                ""
                if w == 1.0
                else f"지장간 {stem}{T.ELEMENT_HANJA[T.STEM_ELEMENT[stem]]}({role}) 뿌리 ×{w:g}"
            )
    return best, note


def strength_level(total: float) -> str:
    """100점 기준 점수의 단계. 신약(45 이하)·중화·신강(55 이상) 경계는 판정과 같다."""
    for upper, name in STRENGTH_LEVELS:
        if total <= upper:
            return name
    return TOP_LEVEL


def strength(
    pillars: dict[str, Pillar | None], dm: str, since_jie: timedelta, method: str
) -> tuple[str, StrengthDetail]:
    y, m, d, h = (pillars[k] for k in POSITIONS)
    cmd, role = commander_stem(m.branch, since_jie)
    spots = [
        (
            "month_branch",
            "득령",
            m.branch,
            T.STEM_ELEMENT[cmd],
            f"{m.branch}월 · 사령 {cmd}{T.ELEMENT_HANJA[T.STEM_ELEMENT[cmd]]}({role})",
        ),
        ("day_branch", "득지", d.branch, T.BRANCH_ELEMENT[d.branch], ""),
        ("year_stem", "득세", y.stem, T.STEM_ELEMENT[y.stem], ""),
        ("month_stem", "득세", m.stem, T.STEM_ELEMENT[m.stem], ""),
        ("year_branch", "득세", y.branch, T.BRANCH_ELEMENT[y.branch], ""),
    ]
    if h is not None:
        spots += [
            ("hour_stem", "득세", h.stem, T.STEM_ELEMENT[h.stem], ""),
            ("hour_branch", "득세", h.branch, T.BRANCH_ELEMENT[h.branch], ""),
        ]
    items = []
    for key, label, char, element, note in spots:
        mx = STRENGTH_POINTS[key]
        if key.endswith("_stem"):
            share = 1.0 if _helps(dm, element) else 0.0
        elif key == "month_branch":
            # 득령 (1.2.0): 사령이 도우면 만점, 아니면 월지 자체의 뿌리(본기 1 · 중기 0.5 · 여기 0.3)만큼
            if _helps(dm, element):
                share = 1.0
            else:
                share, root_note = branch_root(dm, char)
                if share:
                    root_note = (
                        root_note or f"월지 본기 {T.main_stem(char)}{T.ELEMENT_HANJA[T.BRANCH_ELEMENT[char]]}"
                    )
                    note = f"{note} · {root_note}"
        else:
            share, note = branch_root(dm, char)
        items.append(StrengthItem(key, label, char, share > 0, round(mx * share, 1), mx, note))
    raw = sum(i.points for i in items)
    full = sum(i.max_points for i in items)
    total = round(raw * 100 / full, 1)
    se_items = [i for i in items if i.label == "득세"]
    deukse = sum(i.points for i in se_items) * 2 >= sum(i.max_points for i in se_items)
    deukryeong = items[0].points * 2 >= items[0].max_points  # 사령, 또는 월지 본기·중기 뿌리면 득령
    deukji = items[1].points * 2 >= items[1].max_points  # 본기나 중기 뿌리면 득지
    if method == "three_criteria":
        verdict = "신강" if sum([deukryeong, deukji, deukse]) >= 2 else "신약"
        level = verdict
    else:
        verdict = "신강" if total >= STRONG_AT else "신약" if total <= WEAK_AT else "중화"
        level = strength_level(total)
    detail = StrengthDetail(
        items=items,
        total=total,
        deukryeong=deukryeong,
        deukji=deukji,
        deukse=deukse,
        commander=cmd,
        commander_role=role,
        level=level,
    )
    return verdict, detail


# ── 4-1. 용신·희신 ───────────────────────────────────────────────────
GROUPS = ("비겁", "식상", "재성", "관성", "인성")
JOHU_NEED = {"여름": "수", "겨울": "화"}  # 더운 달엔 물, 추운 달엔 불


def group_elements(dm: str) -> dict[str, str]:
    """일간 기준 다섯 묶음의 오행."""
    me = T.STEM_ELEMENT[dm]
    i = T.ELEMENTS.index(me)
    return {g: T.ELEMENTS[(i + k) % 5] for g, k in zip(GROUPS, (0, 1, 2, 3, 4), strict=True)}


def yongsin(
    dm: str,
    elements: dict[str, float],
    verdict: str,
    month_branch: str,
    joseup_notes: list[str] | None = None,
) -> Yongsin:
    """억부: 신약이면 일간을 가장 세게 누르는 묶음을 상대할 오행, 신강이면 넘치는 힘을 덜 오행. 중화면 조후, 아니면 가장 적은 오행."""
    ge = group_elements(dm)
    share = {g: elements.get(e, 0.0) for g, e in ge.items()}
    season = SEASON_OF[month_branch]
    need = JOHU_NEED.get(season)
    if verdict == "신약":
        top = max(("재성", "관성", "식상"), key=lambda g: share[g])
        if top == "재성":
            yg, hg, why = "비겁", "인성", "재성이 많아 신약하니 비겁으로 재를 나누고 인성으로 받친다"
        elif top == "관성":
            yg, hg, why = "인성", "비겁", "관성이 많아 신약하니 인성으로 관을 받아 나를 생한다"
        else:
            yg, hg, why = "인성", "비겁", "식상이 많아 기운이 새니 인성으로 식상을 누르고 나를 생한다"
        method = "억부"
    elif verdict == "신강":
        if share["인성"] > share["비겁"]:
            yg, hg, why = "재성", "식상", "인성이 많아 신강하니 재성으로 인성을 덜어 낸다"
        elif share["관성"] > 0:
            yg, hg, why = "관성", "재성", "비겁이 많아 신강하니 관성으로 다스린다"
        else:
            yg, hg, why = "식상", "재성", "비겁이 많아 신강한데 관성이 없으니 식상으로 힘을 빼 쓴다"
        method = "억부"
    else:
        if need:
            el = need
            method, why = "조후", f"중화라 억부로 정하지 않고 {season} 출생의 조후({el})를 쓴다"
        else:
            el = min(T.ELEMENTS, key=lambda e: (elements.get(e, 0.0), T.ELEMENTS.index(e)))
            method, why = "억부", f"중화라 가장 적은 오행({el})을 보탠다"
        yg = next(g for g, e in ge.items() if e == el)
        hg = next(g for g, e in ge.items() if T.generates(e, el))
    agrees = None if need is None else need in (ge[yg], ge[hg])
    return Yongsin(ge[yg], ge[hg], yg, hg, method, why, need, agrees, list(joseup_notes or []))


# ── 5. 대운 ──────────────────────────────────────────────────────────
def _add_years(d: datetime, years: float) -> datetime:
    return d + timedelta(days=years * 365.2425)


def _age(birth: date, on: date) -> int:
    return on.year - birth.year - ((on.month, on.day) < (birth.month, birth.day))


def daeun(
    birth_utc: datetime, solar: date, year: Pillar, month: Pillar, dm: str, gender: str
) -> tuple[list[DaeunPeriod], bool | None]:
    """성별 × 연간 음양으로 순행·역행. 절입까지 걸린 시간 ÷ 3일 = 대운 시작 (3일 = 1년, 1시간 = 5일)."""
    if gender not in ("M", "F"):
        return [], None
    forward = T.STEM_YANG[year.stem] == (gender == "M")
    if forward:
        target, _, _ = next_jie(birth_utc)
        gap = target - birth_utc
    else:
        target, _, _ = previous_jie(birth_utc)
        gap = birth_utc - target
    offset_years = gap.total_seconds() / (3 * 86400)
    first_start = _add_years(birth_utc.astimezone(SEOUL), offset_years)
    periods = []
    step = 1 if forward else -1
    for n in range(DAEUN_COUNT):
        p = Pillar.from_index(month.index + step * (n + 1))
        start = _add_years(first_start, 10 * n).date()
        periods.append(
            DaeunPeriod(
                pillar=p,
                start=start,
                start_age=_age(solar, start),
                ten_god_stem=T.ten_god(dm, p.stem),
                ten_god_branch=T.ten_god(dm, T.main_stem(p.branch)),
            )
        )
    return periods, forward


# ── 6. 합·충 ─────────────────────────────────────────────────────────
def relations(pillars: dict[str, Pillar | None]) -> list[Relation]:
    out = []
    present = [(k, p) for k, p in pillars.items() if p is not None]
    for i, (ka, pa) in enumerate(present):
        for kb, pb in present[i + 1 :]:
            s = frozenset(pa.stem + pb.stem)
            if s in T.STEM_COMBOS:
                out.append(Relation("천간합", ka, kb, pa.stem + pb.stem, T.STEM_COMBOS[s]))
            if s in T.STEM_CLASHES:
                out.append(Relation("천간충", ka, kb, pa.stem + pb.stem))
            b = frozenset(pa.branch + pb.branch)
            if b in T.BRANCH_COMBOS:
                out.append(Relation("지지합", ka, kb, pa.branch + pb.branch, T.BRANCH_COMBOS[b]))
            if b in T.BRANCH_CLASHES:
                out.append(Relation("지지충", ka, kb, pa.branch + pb.branch))
    return out


# ── 진입점 ───────────────────────────────────────────────────────────
def compute(birth: BirthInput, config: SajuConfig | None = None, *, _with_alt: bool = True) -> SajuFacts:
    cfg = config or SajuConfig()
    solar = to_solar(birth)
    caveats: list[str] = []

    if birth.birth_time is not None:
        birth_utc = to_utc(solar, birth.birth_time)
        local = corrected_local(birth_utc, cfg)
        day, hour = day_hour_pillars(local, cfg)
        ym_moment = birth_utc
    else:
        # 시간을 모르면 정오로 연·월을 보고, 일주는 달력 날짜 그대로 둔다.
        birth_utc, local, hour = None, None, None
        day = Pillar.from_index(day_index(solar))
        ym_moment = to_utc(solar, time(12, 0))
        caveats.append("시주 미상")

    year, month, jie_at, _ = year_month_pillars(ym_moment)
    if birth.birth_time is None:
        day_start, day_end = to_utc(solar, time(0, 0)), to_utc(solar, time(23, 59))
        if year_month_pillars(day_start)[1] != year_month_pillars(day_end)[1]:
            caveats.append("절입일 출생 — 태어난 시간에 따라 월주가 달라질 수 있음")

    pillars = {"year": year, "month": month, "day": day, "hour": hour}
    elements, element_notes = element_ratio(pillars, cfg.element_count, cfg)
    dm = day.stem
    per_gods, god_ratio = ten_god_maps(pillars, dm)
    verdict, detail = strength(pillars, dm, ym_moment - jie_at, cfg.strength_method)
    periods, forward = daeun(birth_utc or ym_moment, solar, year, month, dm, birth.gender)
    if not birth.gender:
        caveats.append("성별 미입력 — 대운 방향을 정할 수 없음")

    facts = SajuFacts(
        year=year,
        month=month,
        day=day,
        hour=hour,
        day_master=dm,
        elements=elements,
        elements_plain=element_ratio(pillars, cfg.element_count)[0],
        element_notes=element_notes,
        ten_gods=god_ratio,
        hidden_stems={k: [s for s, _ in T.HIDDEN_STEMS[p.branch]] for k, p in pillars.items() if p},
        pillar_ten_gods=per_gods,
        strength=verdict,
        strength_detail=detail,
        twelve_stages={k: T.twelve_stage(dm, p.branch, cfg.twelve_stages) for k, p in pillars.items() if p},
        daeun=periods,
        daeun_forward=forward,
        relations=relations(pillars),
        solar_date=solar,
        corrected_time=local,
        birth_utc=birth_utc,
        config=cfg,
        caveats=caveats,
        yongsin=yongsin(dm, elements, verdict, month.branch, joseup(pillars)[1]),
    )

    # 자시 설정에 따라 일주가 달라지는 출생자: 다른 설정의 결과를 함께
    if _with_alt and local is not None and local.hour == 23 and cfg.day_boundary != "midnight":
        other = "yajasi_split" if cfg.day_boundary == "jasi_23" else "jasi_23"
        alt_cfg = SajuConfig(**{**asdict(cfg), "day_boundary": other})
        alt = compute(birth, alt_cfg, _with_alt=False)
        if alt.day != day:
            facts.jasi_alternative = alt
    return facts


def seun(year: int) -> Pillar:
    """세운 (그해 입춘 이후의 연주)."""
    return Pillar.from_index((year - 4) % 60)


def wolun(year: int, month: int) -> Pillar:
    """월운: 그 달 15일 정오(서울) 기준의 월주."""
    return year_month_pillars(to_utc(date(year, month, 15), time(12)))[1]

"""사주 엔진 (design.md 4장). DB를 쓰지 않는다."""

import json
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from saju_engine import BirthInput, SajuConfig, compute, seun, wolun
from saju_engine import tables as T
from saju_engine.engine import branch_root, commander_stem, day_index, joseup, strength_level, to_solar
from saju_engine.golden import case_input, pillars_of
from saju_engine.terms import TERM_NAMES, term_utc

DATA = Path(__file__).parent / "data"
GOLDEN = json.loads((Path(__file__).parent / "golden_saju.json").read_text(encoding="utf-8"))["cases"]
SEOUL = ZoneInfo("Asia/Seoul")


def birth(d, t=None, **kw):
    return BirthInput(date.fromisoformat(d), time.fromisoformat(t) if t else None, **kw)


# ── 골든셋 ───────────────────────────────────────────────────────────
@pytest.mark.parametrize("case", GOLDEN, ids=[c["id"] for c in GOLDEN])
def test_golden(case):
    i = case["input"]
    raw = (
        case["id"],
        case["tags"],
        i["date"],
        i["time"],
        i["calendar"],
        i["leap"],
        i["gender"],
        case["config"]["day_boundary"],
    )
    b, cfg = case_input(raw)
    assert pillars_of(compute(b, cfg)) == case["expected"]


def test_golden_size_and_coverage():
    assert len([c for c in GOLDEN if c["config"]["day_boundary"] == "jasi_23"]) >= 50
    tags = " ".join(c["tags"] for c in GOLDEN)
    for need in [
        "입춘",
        "절입",
        "자시",
        "윤달",
        "UTC+8:30",
        "서머타임",
        "시간 모름",
        "1900년대",
        "2050년",
        "야자시",
    ]:
        assert need in tags


# ── 한국천문연구원 자료 대조 ─────────────────────────────────────────
KASI = json.loads((DATA / "kasi_days.json").read_text(encoding="utf-8"))["rows"]


@pytest.mark.parametrize("row", KASI, ids=[f"{r[0]}-{r[1]:02d}-{r[2]:02d}" for r in KASI])
def test_day_pillar_and_lunar_match_kasi(row):
    sy, sm, sd, ly, lm, ld, leap, gz = row
    assert T.ganzhi(day_index(date(sy, sm, sd))) == gz
    assert to_solar(BirthInput(date(ly, lm, ld), None, "LUNAR", leap)) == date(sy, sm, sd)


@pytest.mark.parametrize(
    "year, name, kst",
    [  # 한국천문연구원 발표 (분 단위)
        (2024, "소한", "2024-01-06 05:49"),
        (2024, "입춘", "2024-02-04 17:27"),
        (2024, "춘분", "2024-03-20 12:06"),
        (2024, "하지", "2024-06-21 05:51"),
        (2024, "동지", "2024-12-21 18:21"),
        (2025, "입춘", "2025-02-03 23:10"),
        (2000, "춘분", "2000-03-20 16:35"),
    ],
)
def test_solar_terms_within_two_minutes(year, name, kst):
    got = term_utc(year, TERM_NAMES.index(name))
    want = datetime.fromisoformat(kst).replace(tzinfo=SEOUL).astimezone(UTC)
    assert abs(got - want) <= timedelta(minutes=2)


def test_term_table_covers_1900_to_2100_in_order():
    for y in (1900, 1950, 2000, 2100):
        times = [term_utc(y, i) for i in range(24)]
        assert times == sorted(times)
        assert times[0].year == y and times[-1].year == y


# ── 시각 처리 ────────────────────────────────────────────────────────
def test_ipchun_changes_year_and_month():
    before = compute(birth("2024-02-04", "17:00"))
    after = compute(birth("2024-02-04", "17:40"))
    assert (before.year.text, before.month.text) == ("癸卯", "乙丑")
    assert (after.year.text, after.month.text) == ("甲辰", "丙寅")


def test_summer_time_1987_is_removed():
    # 1987-07-01 10:00 (서머타임 UTC+10) → UTC 00:00 → 30분 보정 08:30 → 辰시
    f = compute(birth("1987-07-01", "10:00"))
    assert f.corrected_time == datetime(1987, 7, 1, 8, 30)
    assert f.hour.branch == "辰"


def test_kst_830_period_needs_no_correction():
    f = compute(birth("1958-01-10", "15:20"))
    assert f.corrected_time == datetime(1958, 1, 10, 15, 20)


@pytest.mark.parametrize(
    "correction, expected",
    [("kr_30min", time(11, 30)), ("none", time(12, 0)), ("longitude", time(11, 28))],
)
def test_time_correction_methods(correction, expected):
    cfg = SajuConfig(time_correction=correction, birth_longitude=127.0 if correction == "longitude" else None)
    f = compute(birth("2020-05-01", "12:00"), cfg)
    assert f.corrected_time.time().replace(second=0, microsecond=0) == expected


def test_true_solar_adds_equation_of_time():
    # 11월 초 균시차는 약 +16분
    lon = SajuConfig(time_correction="longitude", birth_longitude=127.0)
    true = SajuConfig(time_correction="true_solar", birth_longitude=127.0)
    a = compute(birth("2020-11-03", "12:00"), lon).corrected_time
    b = compute(birth("2020-11-03", "12:00"), true).corrected_time
    assert timedelta(minutes=15) < b - a < timedelta(minutes=17)


# ── 자시 ─────────────────────────────────────────────────────────────
def test_jasi_default_moves_day_and_keeps_alternative():
    f = compute(birth("1990-05-15", "23:40"))
    assert f.day.text == "辛巳"  # 다음 날 일주
    assert f.hour.branch == "子"
    assert f.jasi_alternative is not None and f.jasi_alternative.day.text == "庚辰"


def test_yajasi_split_keeps_day_and_uses_next_rat_hour():
    f = compute(birth("1990-05-15", "23:40"), SajuConfig(day_boundary="yajasi_split"))
    nxt = compute(birth("1990-05-16", "00:40"))  # 다음 날 子시(보정 00:10)
    assert f.day.text == "庚辰"
    assert f.hour == nxt.hour


def test_midnight_boundary_uses_same_day_stem():
    f = compute(birth("1990-05-15", "23:40"), SajuConfig(day_boundary="midnight"))
    assert f.day.text == "庚辰"
    assert f.hour.text == "丙子"  # 乙庚일 → 丙子시
    assert f.jasi_alternative is None


def test_no_alternative_outside_rat_hour():
    assert compute(birth("1990-05-15", "10:40")).jasi_alternative is None


# ── 시간 모름 ────────────────────────────────────────────────────────
def test_unknown_time():
    f = compute(birth("2000-07-15"))
    assert f.hour is None and "시주 미상" in f.caveats
    assert "hour" not in f.twelve_stages and "hour" not in f.hidden_stems
    assert sum(f.elements.values()) == pytest.approx(100, abs=0.5)


def test_unknown_time_on_jie_day_warns():
    f = compute(birth("1979-04-05"))  # 청명
    assert any("절입일" in c for c in f.caveats)


# ── 오행·십성·12운성 ─────────────────────────────────────────────────
def test_ten_god_table():
    assert [T.ten_god("甲", s) for s in T.STEMS] == [
        "비견", "겁재", "식신", "상관", "편재", "정재", "편관", "정관", "편인", "정인",
    ]  # fmt: skip
    assert T.ten_god("乙", "甲") == "겁재"
    assert T.ten_god("甲", T.main_stem("子")) == "정인"  # 子 = 癸


def test_twelve_stages():
    assert T.twelve_stage("甲", "亥") == "장생"
    assert T.twelve_stage("甲", "卯") == "제왕"
    assert T.twelve_stage("乙", "午") == "장생"  # 음간 역행
    assert T.twelve_stage("乙", "亥", "eum_yang_dong_saeng") == "장생"  # 음양동생


def test_element_and_ten_god_ratios():
    simple = SajuConfig(element_count="simple", johu_gungseong=False)
    f = compute(birth("2000-01-01", "12:00", gender="M"), simple)  # 己卯 丙子 戊午 戊午
    assert f.elements == {"목": 12.5, "화": 37.5, "토": 37.5, "금": 0.0, "수": 12.5}
    assert sum(f.ten_gods.values()) == pytest.approx(100, abs=0.5)
    assert f.pillar_ten_gods["day"]["stem"] == "일간"
    hidden = compute(
        birth("2000-01-01", "12:00"), SajuConfig(element_count="hidden_weighted", johu_gungseong=False)
    )
    assert hidden.elements != f.elements
    assert sum(hidden.elements.values()) == pytest.approx(100, abs=0.5)


def test_relations():
    f = compute(birth("2000-01-01", "12:00"))  # 子·午 충
    assert any(r.kind == "지지충" and set(r.chars) == {"子", "午"} for r in f.relations)


# ── 신강·신약 ────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "days, stem, role",
    [
        (0.5, "乙", "여기"),
        (8.9, "乙", "여기"),
        (9.5, "癸", "중기"),
        (11.9, "癸", "중기"),
        (12.1, "戊", "정기"),
    ],
)
def test_commander_stem_in_jin_month(days, stem, role):
    assert commander_stem("辰", timedelta(days=days)) == (stem, role)


def test_strength_points_and_verdict():
    f = compute(birth("2000-01-01", "12:00"))
    d = f.strength_detail
    assert sum(i.max_points for i in d.items) == 100
    assert d.total == sum(i.points for i in d.items)
    assert f.strength == ("신강" if d.total >= 55 else "신약" if d.total <= 45 else "중화")


def test_strength_without_hour_scales_to_75():
    d = compute(birth("2000-01-01")).strength_detail
    assert sum(i.max_points for i in d.items) == 75
    assert d.total == round(sum(i.points for i in d.items) * 100 / 75, 1)


def test_three_criteria_method():
    f = compute(birth("2000-01-01", "12:00"), SajuConfig(strength_method="three_criteria"))
    d = f.strength_detail
    assert f.strength == ("신강" if sum([d.deukryeong, d.deukji, d.deukse]) >= 2 else "신약")


@pytest.mark.parametrize(
    "dm, branch, share",
    [
        ("壬", "子", 1.0),  # 본기 癸水
        ("壬", "辰", 0.5),  # 지장간 癸水(중기) 뿌리
        ("壬", "戌", 0.3),  # 지장간 辛金(여기)이 壬水를 생한다
        ("壬", "午", 0.0),  # 丙·己·丁 모두 돕지 않는다
        ("甲", "亥", 1.0),  # 본기 壬水가 甲木을 생한다
        ("丙", "寅", 1.0),  # 본기 甲木이 丙火를 생한다 (여기 戊·중기 丙보다 큰 것 하나)
    ],
)
def test_branch_root(dm, branch, share):
    assert branch_root(dm, branch)[0] == share


def test_strength_counts_hidden_roots():
    # 丙戌 甲午 壬辰 丙午: 본기만 보면 0점이던 사주 (1.2.0 이전)
    f = compute(birth("2006-07-02", "13:14"))
    pts = {i.key: i.points for i in f.strength_detail.items}
    assert pts["day_branch"] == 7.5 and pts["year_branch"] == 3.0
    assert f.strength_detail.total == 10.5
    assert f.strength == "신약" and f.strength_detail.level == "극신약"
    assert f.strength_detail.deukji  # 중기 뿌리는 득지로 본다


@pytest.mark.parametrize(
    "total, level",
    [(0, "극신약"), (15, "극신약"), (15.1, "태약"), (30, "태약"), (45, "신약"), (45.1, "중화"),
     (54.9, "중화"), (55, "신강"), (69.9, "신강"), (70, "태강"), (84.9, "태강"), (85, "극신강"), (100, "극신강")],
)  # fmt: skip
def test_strength_level_boundaries(total, level):
    assert strength_level(total) == level


def test_level_matches_verdict_side():
    f = compute(birth("2000-01-01", "12:00"))
    lv = f.strength_detail.level
    side = {
        "극신약": "신약",
        "태약": "신약",
        "신약": "신약",
        "중화": "중화",
        "신강": "신강",
        "태강": "신강",
        "극신강": "신강",
    }
    assert side[lv] == f.strength


# ── 대운·세운·월운 ───────────────────────────────────────────────────
def test_daeun_direction():
    # 庚午년(양) 남자 → 순행, 여자 → 역행
    m = compute(birth("1990-06-01", "10:00", gender="M"))
    w = compute(birth("1990-06-01", "10:00", gender="F"))
    assert m.daeun_forward is True and w.daeun_forward is False
    assert m.daeun[0].pillar.index == (m.month.index + 1) % 60
    assert w.daeun[0].pillar.index == (w.month.index - 1) % 60


def test_daeun_periods_are_ten_years_apart():
    f = compute(birth("1990-06-01", "10:00", gender="M"))
    assert len(f.daeun) == 10
    for a, b in zip(f.daeun, f.daeun[1:], strict=False):
        assert (b.start - a.start).days in range(3650, 3655)
        assert b.start_age - a.start_age == 10


def test_daeun_start_from_days_to_jie():
    # 2024-02-04 17:00 (입춘 27분 전) 여자 癸년(음) → 순행, 대운 시작이 거의 0세
    f = compute(birth("2024-02-04", "17:00", gender="F"))
    assert f.daeun_forward is True
    assert f.daeun[0].start_age == 0


def test_daeun_needs_gender():
    f = compute(birth("1990-06-01", "10:00"))
    assert f.daeun == [] and any("성별" in c for c in f.caveats)


def test_seun_wolun():
    assert seun(2026).text == "丙午"
    assert wolun(2026, 12).text == "庚子"


# ── 저장 형식 ────────────────────────────────────────────────────────
def test_to_json_is_serializable():
    f = compute(birth("1990-05-15", "23:40", gender="M"))
    data = json.loads(json.dumps(f.to_json(), ensure_ascii=False))
    assert data["day"]["text"] == "辛巳"
    assert data["jasi_alternative"]["day"]["text"] == "庚辰"
    assert data["config_hash"] == SajuConfig().hash()


def test_config_hash():
    assert SajuConfig().hash() == SajuConfig().hash()
    assert SajuConfig().hash() != SajuConfig(day_boundary="yajasi_split").hash()
    assert SajuConfig().describe() == "30분 보정 · 자시부터 다음 날 · 조후·궁성"  # 1.2.0부터 조후·궁성 기본
    assert SajuConfig(johu_gungseong=False).describe() == "30분 보정 · 자시부터 다음 날"


def test_default_counts_hidden_stems_and_johu():
    f = compute(birth("2006-07-02", "13:14"))  # 丙戌 甲午 壬辰 丙午, 여름생
    assert f.config.element_count == "hidden_weighted" and f.config.johu_gungseong
    assert f.elements == {"목": 13.0, "화": 52.0, "토": 21.0, "금": 3.0, "수": 11.0}
    assert "조후: 여름 출생 → 화 +1 (戌 조토가 더위를 더함, 辰 습토가 더위를 식힘)" in f.element_notes


def test_invalid_lunar_date():
    with pytest.raises(ValueError):
        compute(birth("2021-02-30", calendar="LUNAR", is_leap_month=True))


# ── 오행 해석 보정 (design.md 4.3) ───────────────────────────────────
def test_hap_transform_needs_month_support_and_no_clash():
    from saju_engine.engine import Pillar, hap_transforms

    P = Pillar
    # 午未 합(화), 卯월(목 → 화를 생) → 성립
    assert hap_transforms(
        {"year": P("庚", "午"), "month": P("己", "卯"), "day": P("癸", "未"), "hour": P("戊", "午")}
    ) == [("day", "hour", "branch", "未午", "화")]
    # 같은 합이라도 酉월(금)이면 성립하지 않는다
    assert (
        hap_transforms(
            {"year": P("庚", "午"), "month": P("己", "酉"), "day": P("癸", "未"), "hour": P("戊", "午")}
        )
        == []
    )
    # 子가 있어 午가 충을 받으면 풀린다
    assert (
        hap_transforms(
            {"year": P("庚", "子"), "month": P("己", "卯"), "day": P("癸", "未"), "hour": P("戊", "午")}
        )
        == []
    )
    # 일간이 낀 천간합(戊癸)은 보지 않는다, 연·월 甲己는 午월(화 → 토를 생)에서 성립
    got = hap_transforms(
        {"year": P("甲", "辰"), "month": P("己", "午"), "day": P("戊", "申"), "hour": P("癸", "亥")}
    )
    assert ("year", "month", "stem", "甲己", "토") in got
    assert all(g[2] == "branch" or "day" not in g[:2] for g in got)


def test_element_options_change_ratio_not_pillars():
    b = birth("1990-06-11", "12:00", gender="M")  # 庚午 壬午 丁未 丙午, 여름생
    plain = compute(b, SajuConfig(johu_gungseong=False))
    adj = compute(b, SajuConfig(hap_transform=True, johu_gungseong=True))
    assert pillars_of(plain) == pillars_of(adj)
    assert adj.elements_plain == plain.elements
    assert adj.elements["화"] > plain.elements["화"]
    assert any("지지합" in n for n in adj.element_notes)
    assert "궁성: 월지 2배" in adj.element_notes and any("조후: 여름" in n for n in adj.element_notes)
    assert sum(adj.elements.values()) == pytest.approx(100, abs=0.5)
    assert plain.element_notes == []


def test_hap_note_when_nothing_combines():
    f = compute(birth("2000-01-01", "12:00"), SajuConfig(hap_transform=True, johu_gungseong=False))
    assert f.element_notes == ["합 오행 변화: 조건을 갖춘 합 없음"]
    assert f.elements == f.elements_plain


def test_johu_only_for_summer_and_winter():
    spring = compute(birth("1990-04-15", "12:00"), SajuConfig(johu_gungseong=True))
    assert not any(n.startswith("조후") for n in spring.element_notes)


def test_true_solar_describe_and_hash():
    cfg = SajuConfig(time_correction="true_solar", hap_transform=True, johu_gungseong=True)
    assert cfg.describe() == "진태양시 · 자시부터 다음 날 · 합 오행 변화 · 조후·궁성"
    assert cfg.hash() != SajuConfig().hash()


# ── 용신·희신 (1.2.0) ────────────────────────────────────────────────
def test_yongsin_weak_with_heavy_wealth():
    y = compute(birth("2006-07-02", "13:14")).yongsin  # 壬水 극신약, 재성 많음, 여름생
    assert (y.yongsin, y.yongsin_god, y.huisin, y.huisin_god) == ("수", "비겁", "금", "인성")
    assert y.method == "억부" and y.johu == "수" and y.johu_agrees


def test_yongsin_strong_with_heavy_companions():
    f = compute(birth("2000-01-01", "12:00"))  # 戊土 신강, 비겁 > 인성, 관성(목) 있음
    assert f.strength == "신강"
    y = f.yongsin
    assert (y.yongsin_god, y.huisin_god) == ("관성", "재성") and y.yongsin == "목"
    assert y.johu == "화" and not y.johu_agrees  # 겨울생: 억부와 조후가 갈리면 그대로 알린다


@pytest.mark.parametrize(
    "verdict, elements, expected",
    [
        (
            "신약",
            {"목": 10, "화": 10, "토": 10, "금": 50, "수": 20},
            ("인성", "비겁"),
        ),  # 甲 일간: 관성(금) 많음
        ("신약", {"목": 10, "화": 50, "토": 10, "금": 10, "수": 20}, ("인성", "비겁")),  # 식상(화) 많음
        ("신강", {"목": 20, "화": 10, "토": 10, "금": 10, "수": 50}, ("재성", "식상")),  # 인성(수) 많음
        ("신강", {"목": 60, "화": 10, "토": 30, "금": 0, "수": 0}, ("식상", "재성")),  # 관성 없음
    ],
)
def test_yongsin_rules(verdict, elements, expected):
    from saju_engine.engine import yongsin

    y = yongsin("甲", elements, verdict, "卯")  # 봄생이라 조후 없음
    assert (y.yongsin_god, y.huisin_god) == expected and y.johu is None


def test_yongsin_balanced_uses_johu_or_weakest():
    from saju_engine.engine import yongsin

    summer = yongsin("甲", {"목": 30, "화": 30, "토": 20, "금": 10, "수": 10}, "중화", "午")
    assert (summer.method, summer.yongsin) == ("조후", "수")
    spring = yongsin("甲", {"목": 30, "화": 30, "토": 20, "금": 5, "수": 15}, "중화", "卯")
    assert spring.yongsin == "금" and spring.huisin == "토"


def test_month_root_counts_when_commander_does_not_help():
    # 乙丑 丁亥 癸亥 乙卯: 亥월 초순이라 사령은 甲木(중기)이지만 월지 본기 壬水가 癸水를 돕는다
    f = compute(birth("1985-11-20", "06:30"))
    m = f.strength_detail.items[0]
    assert f.strength_detail.commander == "甲" and m.points == 30.0
    assert "월지 본기 壬水" in m.note and f.strength_detail.deukryeong
    assert f.strength == "중화" and f.strength_detail.total == 50.0


def test_month_partial_root():
    from saju_engine.engine import branch_root

    # 辰 = 乙(여기) · 癸(중기) · 戊(정기)
    assert branch_root("甲", "辰")[0] == 0.5  # 癸水가 甲木을 생한다 (중기)
    assert branch_root("丙", "辰")[0] == 0.3  # 乙木이 丙火를 생한다 (여기)


# ── 조습 (1.3.0): 토 지지의 조토·습토는 조후에만 반영 ─────────────────
@pytest.mark.parametrize(
    "date_, time_, delta, notes",
    [
        ("2006-07-02", "13:14", 0.0, ["戌 조토가 더위를 더함", "辰 습토가 더위를 식힘"]),  # 여름, 서로 상쇄
        ("1990-07-25", "12:00", 0.5, ["未 조토가 더위를 더함"]),  # 癸未 庚午 辛卯 甲午
        ("1985-11-20", "12:00", 0.5, ["丑 습토가 추위를 더함"]),  # 丁亥 乙丑 癸亥 戊午, 겨울
        ("2000-01-01", "12:00", 0.0, []),  # 겨울이지만 토 지지 없음
        ("1990-04-15", "12:00", 0.0, []),  # 봄은 보지 않음
    ],
)
def test_joseup(date_, time_, delta, notes):
    f = compute(birth(date_, time_))
    pillars = {"year": f.year, "month": f.month, "day": f.day, "hour": f.hour}
    assert joseup(pillars) == (delta, notes)
    assert f.yongsin.joseup == notes


def test_joseup_changes_only_johu_points():
    f = compute(birth("1990-07-25", "12:00"))  # 여름생 + 未 조토 → 화 +1.5
    assert "조후: 여름 출생 → 화 +1.5 (未 조토가 더위를 더함)" in f.element_notes
    off = compute(birth("1990-07-25", "12:00"), SajuConfig(johu_gungseong=False))
    assert not any(n.startswith("조후") for n in off.element_notes)
    assert off.yongsin.joseup == ["未 조토가 더위를 더함"]  # 상담 근거는 보정 설정과 상관없이 보여 준다
    assert f.strength_detail.total == off.strength_detail.total  # 신강·신약 점수는 그대로


def test_joseup_wet_earth_cools_summer():
    f = compute(birth("2006-07-02", "13:14"))
    # 戌(조토)과 辰(습토)이 상쇄돼 비율은 1.2.0과 같다
    assert f.elements == {"목": 13.0, "화": 52.0, "토": 21.0, "금": 3.0, "수": 11.0}
    assert f.strength_detail.total == 10.5 and f.yongsin.yongsin == "수"

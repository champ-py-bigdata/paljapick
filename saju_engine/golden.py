"""골든셋 (design.md 4장 "검증") — 만세력 사이트에서 손으로 확인하는 사례 목록.

- 입력 사례는 아래 CASES에 둔다. `python -m saju_engine.golden build`가 엔진 결과를 기대값으로 채워
  tests/golden_saju.json에 쓴다. 이미 확인한(verified) 항목의 기대값은 덮어쓰지 않는다.
- 사람이 포스텔러 만세력에서 확인한 뒤 `verified: true`, `checked_on`을 적는다. (자동 입력은 봇 확인에 막힌다)
  사이트 결과가 다르면 `expected`를 사이트 값으로 고치고 `note`에 적는다 → 테스트가 실패해 엔진을 고치게 된다.
- `python -m saju_engine.golden checklist`는 확인용 표를 docs/golden-checklist.md로 만든다.

포스텔러 확인 설정: 태어난 도시 서울, 조후·궁성/합 보정 끔, 시태양시 끔, 야자시/조자시는 `yajasi_split` 사례에서만 켬.
포스텔러는 서울 경도로 약 32분을 보정하고 팔자픽 기본은 30분이라, 두 방식의 결과가 갈리는 사례는 넣지 않는다.
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict
from datetime import date, time
from pathlib import Path

from saju_engine.engine import BirthInput, SajuConfig, compute

ROOT = Path(__file__).resolve().parent.parent
GOLDEN = ROOT / "tests" / "golden_saju.json"
CHECKLIST = ROOT / "docs" / "golden-checklist.md"
FORCETELLER_LONGITUDE = 126.9  # 포스텔러의 서울 경도

# (id, 태그, 날짜, 시각 "HH:MM" | None, 달력, 윤달, 성별, 자시 설정)
CASES = [
    ("ipchun-2024-before", "입춘 경계", "2024-02-04", "16:20", "SOLAR", False, "F", "jasi_23"),
    ("ipchun-2024-after", "입춘 경계", "2024-02-04", "18:20", "SOLAR", False, "M", "jasi_23"),
    ("ipchun-1990-before", "입춘 경계", "1990-02-04", "10:10", "SOLAR", False, "M", "jasi_23"),
    ("ipchun-1990-after", "입춘 경계", "1990-02-04", "12:15", "SOLAR", False, "F", "jasi_23"),
    ("ipchun-2025-before", "입춘 경계", "2025-02-03", "22:15", "SOLAR", False, "M", "jasi_23"),
    ("ipchun-2025-after-jasi", "입춘 경계·자시", "2025-02-04", "00:10", "SOLAR", False, "F", "jasi_23"),
    ("ipchun-1903-before", "입춘 경계·1900년대 초", "1903-02-05", "07:20", "SOLAR", False, "M", "jasi_23"),
    ("ipchun-1903-after", "입춘 경계·1900년대 초", "1903-02-05", "09:20", "SOLAR", False, "F", "jasi_23"),
    ("ipha-1988-before", "절입 경계", "1988-05-05", "15:10", "SOLAR", False, "M", "jasi_23"),
    ("ipha-1988-after", "절입 경계", "1988-05-05", "17:00", "SOLAR", False, "F", "jasi_23"),
    (
        "mangjong-1960-before",
        "절입 경계·서머타임·UTC+8:30",
        "1960-06-06",
        "01:10",
        "SOLAR",
        False,
        "M",
        "jasi_23",
    ),
    (
        "mangjong-1960-after",
        "절입 경계·서머타임·UTC+8:30",
        "1960-06-06",
        "03:20",
        "SOLAR",
        False,
        "F",
        "jasi_23",
    ),
    ("baengno-1956-before", "절입 경계·서머타임·자시", "1956-09-08", "00:50", "SOLAR", False, "M", "jasi_23"),
    ("baengno-1956-after", "절입 경계·서머타임", "1956-09-08", "02:50", "SOLAR", False, "F", "jasi_23"),
    ("daeseol-2001-before", "절입 경계", "2001-12-07", "09:20", "SOLAR", False, "M", "jasi_23"),
    ("daeseol-2001-after", "절입 경계", "2001-12-07", "11:40", "SOLAR", False, "F", "jasi_23"),
    ("sohan-2070-before", "절입 경계·2050년 이후", "2070-01-05", "08:50", "SOLAR", False, "M", "jasi_23"),
    ("sohan-2070-after", "절입 경계·2050년 이후", "2070-01-05", "10:50", "SOLAR", False, "F", "jasi_23"),
    ("soseo-1949-before", "절입 경계·서머타임", "1949-07-07", "20:40", "SOLAR", False, "M", "jasi_23"),
    ("soseo-1949-after", "절입 경계·서머타임", "1949-07-07", "22:40", "SOLAR", False, "F", "jasi_23"),
    ("jasi-1995-2340", "자시", "1995-03-15", "23:40", "SOLAR", False, "M", "jasi_23"),
    ("jasi-1995-0020", "자시", "1995-03-16", "00:20", "SOLAR", False, "F", "jasi_23"),
    ("jasi-2010-0110", "자시", "2010-10-10", "01:10", "SOLAR", False, "M", "jasi_23"),
    ("jasi-1972-2350", "자시", "1972-08-20", "23:50", "SOLAR", False, "F", "jasi_23"),
    ("jasi-1982-0045", "자시", "1982-01-01", "00:45", "SOLAR", False, "M", "jasi_23"),
    ("leap-1995-8", "윤달", "1995-08-15", "14:00", "LUNAR", True, "F", "jasi_23"),
    ("leap-2020-4", "윤달", "2020-04-10", "09:00", "LUNAR", True, "M", "jasi_23"),
    ("leap-2023-2", "윤달", "2023-02-20", "18:00", "LUNAR", True, "F", "jasi_23"),
    ("leap-1984-10", "윤달", "1984-10-05", "06:00", "LUNAR", True, "M", "jasi_23"),
    ("lunar-1990-3", "음력", "1990-03-03", "12:00", "LUNAR", False, "M", "jasi_23"),
    ("kst830-1910", "UTC+8:30·1900년대 초", "1910-03-06", "18:00", "SOLAR", False, "M", "jasi_23"),
    ("kst830-1955", "UTC+8:30", "1955-04-10", "08:00", "SOLAR", False, "F", "jasi_23"),
    ("kst830-1958", "UTC+8:30", "1958-01-10", "15:20", "SOLAR", False, "M", "jasi_23"),
    ("kst830-1961", "UTC+8:30", "1961-07-01", "12:00", "SOLAR", False, "F", "jasi_23"),
    ("dst-1948", "서머타임", "1948-07-01", "13:00", "SOLAR", False, "M", "jasi_23"),
    ("dst-1951", "서머타임", "1951-06-01", "07:00", "SOLAR", False, "F", "jasi_23"),
    ("dst-1957", "서머타임·UTC+8:30", "1957-08-15", "20:20", "SOLAR", False, "M", "jasi_23"),
    ("dst-1987", "서머타임", "1987-06-20", "14:00", "SOLAR", False, "F", "jasi_23"),
    ("dst-1988", "서머타임", "1988-09-01", "03:00", "SOLAR", False, "M", "jasi_23"),
    ("notime-1979", "시간 모름·절입일", "1979-04-05", None, "SOLAR", False, "M", "jasi_23"),
    ("notime-2000", "시간 모름", "2000-07-15", None, "SOLAR", False, "F", "jasi_23"),
    ("notime-1965", "시간 모름", "1965-11-30", None, "SOLAR", False, "M", "jasi_23"),
    ("early-1901", "1900년대 초", "1901-06-15", "10:20", "SOLAR", False, "M", "jasi_23"),
    ("early-1905-lmt", "1900년대 초·지방평균시", "1905-09-01", "16:20", "SOLAR", False, "F", "jasi_23"),
    ("late-2055", "2050년 이후", "2055-03-21", "11:00", "SOLAR", False, "F", "jasi_23"),
    ("late-2099", "2050년 이후", "2099-12-31", "20:00", "SOLAR", False, "M", "jasi_23"),
    ("late-2077", "2050년 이후", "2077-07-07", "07:00", "SOLAR", False, "F", "jasi_23"),
    ("plain-1970", "일반", "1970-01-01", "13:00", "SOLAR", False, "F", "jasi_23"),
    ("plain-1999", "일반", "1999-12-31", "22:00", "SOLAR", False, "M", "jasi_23"),
    ("plain-2012-0229", "일반·윤년", "2012-02-29", "05:00", "SOLAR", False, "F", "jasi_23"),
    # 야자시/조자시 스위치 (yajasi_split) 경계 사례
    ("yajasi-1995-2340", "야자시", "1995-03-15", "23:40", "SOLAR", False, "M", "yajasi_split"),
    ("yajasi-1995-0020", "야자시", "1995-03-16", "00:20", "SOLAR", False, "F", "yajasi_split"),
    ("yajasi-1972-2350", "야자시", "1972-08-20", "23:50", "SOLAR", False, "F", "yajasi_split"),
    ("yajasi-2003-0010", "야자시", "2003-05-05", "00:10", "SOLAR", False, "M", "yajasi_split"),
]


def case_input(case) -> tuple[BirthInput, SajuConfig]:
    _, _, d, t, cal, leap, gender, boundary = case
    birth = BirthInput(
        birth_date=date.fromisoformat(d),
        birth_time=time.fromisoformat(t) if t else None,
        calendar=cal,
        is_leap_month=leap,
        gender=gender,
    )
    return birth, SajuConfig(day_boundary=boundary)


def pillars_of(facts) -> dict[str, str | None]:
    return {k: (p.text if p else None) for k, p in facts.pillars.items()}


def differs_from_forceteller_correction(birth: BirthInput, cfg: SajuConfig) -> bool:
    """30분 보정과 포스텔러식 경도 보정(약 32분)의 결과가 다른 사례인지."""
    alt = SajuConfig(
        **{**asdict(cfg), "time_correction": "longitude", "birth_longitude": FORCETELLER_LONGITUDE}
    )
    return pillars_of(compute(birth, cfg)) != pillars_of(compute(birth, alt))


def build() -> list[dict]:
    old = {}
    if GOLDEN.exists():
        old = {c["id"]: c for c in json.loads(GOLDEN.read_text(encoding="utf-8"))["cases"]}
    cases = []
    for case in CASES:
        cid, tags, d, t, cal, leap, gender, boundary = case
        birth, cfg = case_input(case)
        if differs_from_forceteller_correction(birth, cfg):
            raise SystemExit(
                f"{cid}: 30분/32분 보정 결과가 달라 골든셋에 넣을 수 없어요. 시각을 바꿔 주세요."
            )
        prev = old.get(cid)
        if prev and prev["check"]["verified"]:
            cases.append(prev)
            continue
        cases.append(
            {
                "id": cid,
                "tags": tags,
                "input": {
                    "date": d,
                    "time": t,
                    "calendar": cal,
                    "leap": leap,
                    "gender": gender,
                },
                "config": {"day_boundary": boundary},
                "expected": pillars_of(compute(birth, cfg)),
                "check": {"site": "포스텔러 만세력", "verified": False, "checked_on": None, "note": ""},
            }
        )
    return cases


def write(cases: list[dict]) -> None:
    payload = {
        "about": "사주 엔진 골든셋. saju_engine/golden.py 설명 참고. verified=false는 엔진 결과를 적어 둔 회귀 기준이다.",
        "settings": "포스텔러: 서울, 조후·궁성/합 보정 끔, 시태양시 끔, 야자시/조자시는 yajasi_split 사례만 켬",
        "cases": cases,
    }
    GOLDEN.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )


def checklist(cases: list[dict]) -> str:
    cal_ko = {"SOLAR": "양력", "LUNAR": "음력"}
    lines = [
        "# 사주 엔진 골든셋 확인표",
        "",
        "포스텔러 만세력(pro.forceteller.com)에 아래 입력을 넣고, 결과 네 기둥이 엔진 값과 같은지 확인한다.",
        "",
        "- 설정: 태어난 도시 **서울**, 조후·궁성/합 보정 **끔**, 시태양시 **끔**, 야자시/조자시는 표에 **켬**이라고 적힌 사례만 켠다.",
        "- 이름은 아무거나(예: 테스트). 성별은 표대로.",
        '- 같으면 `tests/golden_saju.json`의 그 항목에 `"verified": true`, `"checked_on": "YYYY-MM-DD"`를 적는다.',
        "- 다르면 `expected`를 포스텔러 값으로 고치고 `note`에 무엇이 달랐는지 적는다. (테스트가 실패해 엔진을 고치게 된다)",
        "",
        "| # | id | 입력 (달력 · 날짜 · 시각 · 성별) | 야자시 | 연주 | 월주 | 일주 | 시주 | 확인 |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for n, c in enumerate(cases, 1):
        i, e = c["input"], c["expected"]
        cal = cal_ko[i["calendar"]] + (" 윤달" if i["leap"] else "")
        when = i["time"] or "시간 모름"
        gender = {"M": "남", "F": "여"}[i["gender"]]
        yaja = "켬" if c["config"]["day_boundary"] == "yajasi_split" else ""
        done = "✅" if c["check"]["verified"] else ""
        lines.append(
            f"| {n} | {c['id']} | {cal} · {i['date']} · {when} · {gender} | {yaja} | "
            f"{e['year']} | {e['month']} | {e['day']} | {e['hour'] or '-'} | {done} |"
        )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "build"
    if cmd == "build":
        built = build()
        write(built)
        CHECKLIST.write_text(checklist(built), encoding="utf-8", newline="\n")
        print(f"{len(built)} cases → {GOLDEN.relative_to(ROOT)}, {CHECKLIST.relative_to(ROOT)}")
    elif cmd == "checklist":
        data = json.loads(GOLDEN.read_text(encoding="utf-8"))["cases"]
        CHECKLIST.write_text(checklist(data), encoding="utf-8", newline="\n")
        print(CHECKLIST.relative_to(ROOT))

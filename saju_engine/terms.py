"""24절기 표. data/solar_terms.json(1900~2100년, UTC 유닉스 초)을 읽는다.

표 만들기: `python -m saju_engine.terms` (astro.py로 다시 계산해 저장)
"""

from __future__ import annotations

import json
from bisect import bisect_right
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).parent / "data" / "solar_terms.json"
FIRST_YEAR, LAST_YEAR = 1900, 2100

# 한 해의 순서 (1월 소한부터 12월 동지까지)와 태양 황경
TERM_NAMES = [
    "소한", "대한", "입춘", "우수", "경칩", "춘분", "청명", "곡우", "입하", "소만", "망종", "하지",
    "소서", "대서", "입추", "처서", "백로", "추분", "한로", "상강", "입동", "소설", "대설", "동지",
]  # fmt: skip
TERM_LONGITUDES = [(285 + 15 * i) % 360 for i in range(24)]
# 월주를 바꾸는 절(節): 짝수 번째. 소한 = 丑월 시작, 입춘 = 寅월 시작 …
JIE_INDEXES = list(range(0, 24, 2))


def build_table() -> dict[str, list[int]]:
    from saju_engine.astro import solar_term_utc

    return {
        str(y): [int(solar_term_utc(y, lon).timestamp()) for lon in TERM_LONGITUDES]
        for y in range(FIRST_YEAR, LAST_YEAR + 1)
    }


@lru_cache(maxsize=1)
def _table() -> dict[int, list[int]]:
    raw = json.loads(DATA.read_text(encoding="utf-8"))
    return {int(y): v for y, v in raw["terms"].items()}


EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def _from_ts(ts: int) -> datetime:
    # datetime.fromtimestamp는 Windows에서 1970년 이전(음수)을 다루지 못한다.
    return EPOCH + timedelta(seconds=ts)


def term_utc(year: int, index: int) -> datetime:
    """year년의 index번째 절기 (0 = 소한) 시각, UTC."""
    return _from_ts(_table()[year][index])


@lru_cache(maxsize=1)
def _jie_list() -> tuple[list[int], list[tuple[int, int]]]:
    """모든 절(節) 시각을 시간 순으로. (타임스탬프 목록, (연도, 절기 index) 목록)"""
    stamps, keys = [], []
    for y in range(FIRST_YEAR, LAST_YEAR + 1):
        for i in JIE_INDEXES:
            stamps.append(_table()[y][i])
            keys.append((y, i))
    return stamps, keys


def previous_jie(moment: datetime) -> tuple[datetime, int, int]:
    """moment 직전(같은 시각 포함)의 절. 반환: (시각, 연도, 절기 index)"""
    stamps, keys = _jie_list()
    pos = bisect_right(stamps, moment.timestamp()) - 1
    if pos < 0:
        raise ValueError("1900년 소한 이전은 계산할 수 없어요.")
    y, i = keys[pos]
    return _from_ts(stamps[pos]), y, i


def next_jie(moment: datetime) -> tuple[datetime, int, int]:
    """moment 다음의 절."""
    stamps, keys = _jie_list()
    pos = bisect_right(stamps, moment.timestamp())
    if pos >= len(stamps):
        raise ValueError("2100년 이후는 계산할 수 없어요.")
    y, i = keys[pos]
    return _from_ts(stamps[pos]), y, i


if __name__ == "__main__":
    DATA.parent.mkdir(exist_ok=True)
    payload = {
        "source": "Meeus VSOP87 축약표 + 장동·광행차, ΔT는 Espenak-Meeus 다항식 (saju_engine/astro.py)",
        "unit": "UTC 유닉스 초",
        "order": TERM_NAMES,
        "terms": build_table(),
    }
    DATA.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"saved {DATA} ({DATA.stat().st_size // 1024} KB)")

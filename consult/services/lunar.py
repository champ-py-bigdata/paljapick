# -*- coding: utf-8 -*-
from __future__ import annotations
from typing import Tuple
from korean_lunar_calendar import KoreanLunarCalendar
import re

_DATE10 = re.compile(r"^\s*(\d{4}-\d{2}-\d{2})")

def _d(s: str) -> str:
    s = (s or "").replace("/", "-")
    m = _DATE10.match(s)
    if not m:
        raise ValueError(f"YYYY-MM-DD 형식 필요, got {s!r}")
    return m.group(1)

def _is_leap(cal: KoreanLunarCalendar) -> bool:
    attr = getattr(cal, "isIntercalation", None)
    if attr is None: return False
    return attr() if callable(attr) else bool(attr)

def solar_to_lunar(date_str: str) -> Tuple[str, bool]:
    y, m, d = map(int, _d(date_str).split("-"))
    cal = KoreanLunarCalendar()
    cal.setSolarDate(y, m, d)
    return cal.LunarIsoFormat(), _is_leap(cal)

def lunar_to_solar(date_str: str, is_leap: bool = False) -> str:
    y, m, d = map(int, _d(date_str).split("-"))
    cal = KoreanLunarCalendar()
    cal.setLunarDate(y, m, d, is_leap)
    return cal.SolarIsoFormat()

def normalize_lunar(date_str: str) -> Tuple[str, bool]:
    """음력 입력 → 평달 시도 후 실패/불일치면 윤달로 시도."""
    y, m, d = map(int, _d(date_str).split("-"))
    cal = KoreanLunarCalendar()
    try:
        cal.setLunarDate(y, m, d, False)
        return cal.LunarIsoFormat(), False
    except Exception:
        pass
    cal2 = KoreanLunarCalendar()
    cal2.setLunarDate(y, m, d, True)
    return cal2.LunarIsoFormat(), True

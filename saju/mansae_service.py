from dataclasses import dataclass
from datetime import date, time

@dataclass
class MansaeResult:
    summary: str

def calculate_mansae(name: str, birth_date: date, birth_time: time, gender: str, calendar_type: str) -> MansaeResult:
    gen = "남성" if gender == "M" else "여성"
    cal = "양력" if calendar_type == "SOLAR" else "음력"
    text = f"{name}님의 {cal} 기준 출생({birth_date} {birth_time}, {gen})에 대한 예시 결과입니다."
    return MansaeResult(summary=text)

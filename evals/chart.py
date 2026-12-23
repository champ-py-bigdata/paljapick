"""비교 실험 1 그래프: 지표마다 기준선과 신규 파이프라인 막대 한 쌍 (`evals/results/.../chart.svg`).

지표마다 단위가 달라(%, 초, 회, 달러) 한 축에 올리지 않는다. 행마다 그 지표의 두 값 중 큰 값을 막대 끝으로 잡아,
**같은 행의 두 막대끼리만** 길이를 비교한다. 값과 차이(▲ 좋아짐 · ▼ 나빠짐)는 글자로 함께 적는다.
의존성 없이 SVG를 직접 쓴다. 브라우저 · GitHub에서 열면 막대에 마우스를 올려 값을 볼 수 있다.
"""

from __future__ import annotations

from html import escape

from evals.compare import METRICS, diff, fmt

# 색 (데이터 시각화 기본 팔레트의 1 · 2번, 색약 구분 검사를 통과한 짝). 글자는 막대 색이 아니라 글자색으로 쓴다
BASE_COLOR = "#f47230"  # 기준선 (v1 단일 호출)
NEW_COLOR = "#257de0"  # 신규 파이프라인
TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e5e5e5"
FONT = "Pretendard, 'Noto Sans KR', 'Apple SD Gothic Neo', 'Malgun Gothic', sans-serif"

WIDTH = 760
LABEL_W = 250
BAR_X = LABEL_W + 10
BAR_MAX = 300
BAR_H = 12
ROW_H = 46
TOP = 92


def rows(base: dict, new: dict) -> list[tuple[str, str, int, object, object]]:
    """(라벨, 형식, 좋은 방향, 기준선 값, 신규 값). 두 값이 모두 없는 지표는 뺀다."""
    out = []
    for label, key, kind, better in METRICS:
        a, b = base.get(key), new.get(key)
        if a is None and b is None:
            continue
        out.append((label, kind, better, a, b))
    return out


def _bar(y: float, value, top: float, color: str, name: str, label: str, kind: str) -> list[str]:
    text = fmt(value, kind)
    length = 0.0 if value is None or top <= 0 else max(0.0, float(value)) / top * BAR_MAX
    parts = []
    if length > 0:
        width = max(length, 3.0)
        parts.append(
            f'<rect x="{BAR_X}" y="{y:.1f}" width="{width:.1f}" height="{BAR_H}" rx="3" fill="{color}">'
            f"<title>{escape(name)} · {escape(label)}: {escape(text)}</title></rect>"
        )
    else:
        parts.append(
            f'<line x1="{BAR_X}" y1="{y:.1f}" x2="{BAR_X}" y2="{y + BAR_H:.1f}" stroke="{TEXT_2}" />'
        )
    parts.append(
        f'<text x="{BAR_X + length + 6:.1f}" y="{y + BAR_H - 2:.1f}" font-size="12" fill="{TEXT}">'
        f"{escape(text)}</text>"
    )
    return parts


def render(base: dict, new: dict, *, title: str, subtitle: str = "", note: str = "") -> str:
    """`summary` 두 개(기준선, 신규)로 SVG 문자열을 만든다."""
    data = rows(base, new)
    height = TOP + ROW_H * len(data) + (44 if note else 24)
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" '
        f'viewBox="0 0 {WIDTH} {height}" font-family="{FONT}" role="img" aria-label="{escape(title)}">',
        f'<rect width="{WIDTH}" height="{height}" fill="#ffffff" />',
        f'<text x="20" y="32" font-size="18" font-weight="700" fill="{TEXT}">{escape(title)}</text>',
    ]
    if subtitle:
        out.append(f'<text x="20" y="54" font-size="12" fill="{TEXT_2}">{escape(subtitle)}</text>')
    # 범례
    lx = WIDTH - 250
    out += [
        f'<rect x="{lx}" y="66" width="12" height="12" rx="3" fill="{BASE_COLOR}" />',
        f'<text x="{lx + 18}" y="76" font-size="12" fill="{TEXT}">기준선 (v1 단일 호출)</text>',
        f'<rect x="{lx + 150}" y="66" width="12" height="12" rx="3" fill="{NEW_COLOR}" />',
        f'<text x="{lx + 168}" y="76" font-size="12" fill="{TEXT}">신규</text>',
    ]
    for i, (label, kind, better, a, b) in enumerate(data):
        y0 = TOP + i * ROW_H
        top = max((abs(float(v)) for v in (a, b) if v is not None), default=0.0)
        good = "높을수록 좋음" if better > 0 else "낮을수록 좋음"
        out += [
            f'<line x1="20" y1="{y0 - 6:.1f}" x2="{WIDTH - 20}" y2="{y0 - 6:.1f}" stroke="{GRID}" />',
            f'<text x="20" y="{y0 + 12:.1f}" font-size="13" fill="{TEXT}">{escape(label)}</text>',
            f'<text x="20" y="{y0 + 29:.1f}" font-size="11" fill="{TEXT_2}">'
            f"차이 {escape(diff(a, b, kind, better))} · {good}</text>",
        ]
        out += _bar(y0 + 1, a, top, BASE_COLOR, "기준선", label, kind)
        out += _bar(y0 + 1 + BAR_H + 4, b, top, NEW_COLOR, "신규", label, kind)
    if note:
        out.append(f'<text x="20" y="{height - 16}" font-size="12" fill="{TEXT_2}">{escape(note)}</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"

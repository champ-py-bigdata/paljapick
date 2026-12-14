"""글자 색 토큰의 명도 대비 (WCAG 2.2 1.4.3, 작은 글자 4.5:1).

tokens.css 값을 그대로 읽어 계산하므로, 색을 바꾸다 대비가 무너지면 여기서 걸린다.
화면 전체를 브라우저로 잰 결과는 docs/platform.md "D 단계 3차"에 적었다.
"""

import re
from pathlib import Path

import pytest

TOKENS = Path(__file__).resolve().parents[1] / "web" / "static" / "css" / "tokens.css"
AA = 4.5


def _tokens() -> dict[str, str]:
    text = TOKENS.read_text(encoding="utf-8")
    return dict(re.findall(r"--([\w-]+):\s*(#[0-9a-fA-F]{6})\b", text))


def _luminance(hex_color: str) -> float:
    rgb = [int(hex_color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a: str, b: str) -> float:
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


T = _tokens()
PAGE_BACKGROUNDS = ["color-surface", "color-bg", "color-surface-muted"]
ELEMENTS = ["wood", "fire", "earth", "metal", "water"]

# (글자, 배경) — 화면에서 실제로 만나는 짝
PAIRS = [
    *[
        (fg, bg)
        for fg in ["color-text", "color-text-secondary", "color-text-muted"]
        for bg in PAGE_BACKGROUNDS
    ],
    *[("color-primary-text", bg) for bg in [*PAGE_BACKGROUNDS, "color-primary-soft"]],
    ("color-text-muted", "color-primary-soft"),
    ("color-success", "color-success-soft"),
    ("color-warning", "color-warning-soft"),
    ("color-danger", "color-danger-soft"),
    ("color-info", "color-info-soft"),
    ("color-text-inverse", "color-primary"),
    ("color-text-inverse", "color-primary-hover"),
    # 오행 한자: 흰·한지 배경, 제 오행의 연한 배경, 지금 대운 카드(인주 연한 배경)
    *[
        (f"element-{e}-text", bg)
        for e in ELEMENTS
        for bg in [*PAGE_BACKGROUNDS, f"element-{e}-soft", "color-primary-soft"]
    ],
    # 신강·신약 배지: 흰 글자
    ("color-text-inverse", "element-water"),
    ("color-text-inverse", "element-earth-text"),
]


@pytest.mark.parametrize(("fg", "bg"), PAIRS, ids=[f"{fg}-on-{bg}" for fg, bg in PAIRS])
def test_text_tokens_meet_aa(fg, bg):
    ratio = contrast(T[fg], T[bg])
    assert ratio >= AA, f"{fg} {T[fg]} / {bg} {T[bg]} = {ratio:.2f}:1"


def test_glyph_rules_use_text_shades():
    """한자·글자는 --pillar-text(진한 글자용 오행색)를 쓰고, 밝은 --pillar-color는 그림에만 쓴다."""
    css = (TOKENS.parent / "app.css").read_text(encoding="utf-8")
    for selector in [".pillar__char", ".meter__hanja", ".chart__char", ".luck__char", ".pentagon__node text"]:
        block = css[css.index(selector + " {") :]
        block = block[: block.index("}")]
        assert "--pillar-color" not in block, selector
        assert "--pillar-text" in block, selector


def test_dimmed_topics_are_not_faded_with_opacity():
    """골라진 주제 말고 나머지도 누를 수 있으니 opacity로 흐리지 않는다 (글자 대비가 무너진다)."""
    css = (TOKENS.parent / "app.css").read_text(encoding="utf-8")
    dimmed = [line for line in css.splitlines() if ".topic-option:not(:has(input:checked))" in line]
    assert dimmed and not any("opacity" in line for line in dimmed)

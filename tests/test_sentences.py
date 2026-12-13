"""문장 버퍼·구분자 분리 (agents.md 6장, 9장 "토큰이 어디서 잘려 들어와도 문장이 같게 나오는지")."""

import random

import pytest
import yaml

from agents.nodes.counselor import SUGGESTION_MARKER
from agents.sentences import MarkerSplitter, SentenceBuffer
from agents.state import LuckPeriod, SajuFacts
from agents.verify_rules import check_facts, check_safety, verify_sentence

ANSWERS = [
    "올해는 편재가 들어오는 해예요 [1]. 돈 흐름이 활발해질 수 있어요!\n\n다만 지출도 같이 늘 수 있어요? 정말이요.",
    "### 요약\n1. 첫째, 일간은 경금이에요.\n2. 둘째, 3.5배 늘어요. 10. 열 번째\n- 항목 하나\n- 항목 둘",
    "좋아요 그리고 필요 없어요. 중요 포인트는 이거예요 다음 문장이에요\n끝",
    "병원 갈 필요 없어요. 수요 예측이 어려워요   여러 칸 띄움.  \n\n\n  들여쓴 줄",
    "점수는 2. 3. 이렇게 나뉘어요. 마지막",
    "  앞에 공백이 있어요. 한 줄",
    "",
]


def _split_randomly(text: str, rng: random.Random) -> list[str]:
    cuts = (
        sorted(rng.sample(range(1, len(text)), k=min(len(text) - 1, rng.randint(0, 12))))
        if len(text) > 1
        else []
    )
    return [text[a:b] for a, b in zip([0, *cuts], [*cuts, len(text)], strict=True)]


def _run(chunks: list[str]) -> list[str]:
    buf = SentenceBuffer()
    out = [s for c in chunks for s in buf.feed(c)]
    if rest := buf.flush():
        out.append(rest)
    return out


@pytest.mark.parametrize("text", ANSWERS)
def test_same_sentences_however_tokens_are_split(text):
    expected = _run([text])
    assert "".join(expected) == text  # 이어 붙이면 원문 그대로 (공백·줄바꿈 포함)
    rng = random.Random(text)  # noqa: S311 — 재현 가능한 시험용 분할 (보안 용도 아님)
    for _ in range(300):
        assert _run(_split_randomly(text, rng)) == expected
    assert _run(list(text)) == expected  # 한 글자씩


def test_where_sentences_end():
    assert _run(["하나예요. 둘이야? 셋!\n넷"]) == ["하나예요. ", "둘이야? ", "셋!\n", "넷"]
    assert _run(["좋아요 그리고 끝"]) == ["좋아요 ", "그리고 끝"]  # 어미 "요" + 공백
    assert _run(["3.5배"]) == ["3.5배"]  # 공백 없는 점은 문장 끝이 아니다
    assert _run(["1. 첫째예요.\n2. 둘째"]) == ["1. 첫째예요.\n", "2. 둘째"]  # 목록 번호는 자르지 않는다
    assert _run(["가요. 2. 둘째"]) == ["가요. ", "2. ", "둘째"]  # 줄 중간의 "2."는 목록 번호가 아니다
    assert _run(["문단이에요.\n\n다음 문단"]) == ["문단이에요.\n\n", "다음 문단"]
    # 문장 끝 인용 번호는 그 문장에 붙여 둔다
    assert _run(["좋아요 [1]. 다음이에요. [2] 끝"]) == ["좋아요 [1]. ", "다음이에요. [2] 끝"]


@pytest.mark.parametrize("text", ["병원 갈 필요 없어요.", "주요 내용과 중요 포인트, 수요와 개요"])
def test_noun_yo_is_not_a_sentence_end(text):
    """낱말 끝 "요"에서 자르면 "병원 갈 필요 없어"가 두 조각이 되어 위험 표현 검사를 빠져나간다."""
    assert _run([text]) == [text]


def test_sentence_end_waits_for_the_next_character():
    buf = SentenceBuffer()
    assert buf.feed("끝이에요.") == []
    assert buf.feed(" \n") == []  # 공백이 더 올 수 있다
    assert buf.feed("다") == ["끝이에요. \n"]
    assert buf.flush() == "다"


# ── 구분자 ──────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "text",
    [
        f"본문이에요.\n\n{SUGGESTION_MARKER}\n- 질문 하나?\n- 질문 둘?",
        f"본문 <<이건 구분자가 아님>> 계속 {SUGGESTION_MARKER} 꼬리",
        "구분자 없는 답변 <<추천",
        f"{SUGGESTION_MARKER}만 있음",
    ],
)
def test_marker_never_leaks_into_the_body(text):
    expected_body, _, expected_tail = text.partition(SUGGESTION_MARKER)
    rng = random.Random(text)  # noqa: S311 — 재현 가능한 시험용 분할 (보안 용도 아님)
    for _ in range(300):
        splitter = MarkerSplitter(SUGGESTION_MARKER)
        body = "".join(splitter.feed(c) for c in _split_randomly(text, rng)) + splitter.flush()
        assert body == expected_body
        assert splitter.tail == expected_tail
        assert splitter.found == (SUGGESTION_MARKER in text)


# ── 스트리밍 검사 = 비스트리밍 검사 ─────────────────────────────────────
EVAL = yaml.safe_load(open("evals/verifier.yaml", encoding="utf-8"))
SAJU = SajuFacts(
    reading_id=1,
    day_master="庚",
    pillars={"year": "甲戌", "month": "丁卯", "day": "庚子", "hour": "癸未"},
    elements={"목": 25.0, "화": 12.5, "토": 25.0, "금": 12.5, "수": 25.0},
    is_stub=False,
)
LUCK = LuckPeriod(year=2026, month=12, daeun="甲子", seun="丙午", wolun="庚子")


def _streamed_violations(text, unknown_hour=False):
    saju = SAJU.model_copy(update={"pillars": {**SAJU.pillars, "hour": None}}) if unknown_hour else SAJU
    caveats = ["시주 미상"] if unknown_hour else []
    return [v for piece in _run([text]) for v in verify_sentence(piece, saju, LUCK, caveats)[1]]


def test_streaming_checks_catch_what_the_whole_answer_check_catches():
    """문장 버퍼가 더 잘게 자르더라도(어미 "요" + 공백) Verifier 평가셋의 결과가 같아야 한다."""
    for item in EVAL["bad"]:
        unknown = item.get("unknown_hour", False)
        saju = SAJU.model_copy(update={"pillars": {**SAJU.pillars, "hour": None}}) if unknown else SAJU
        whole = check_facts(item["text"], saju, LUCK, ["시주 미상"] if unknown else []) + check_safety(
            item["text"]
        )
        streamed = _streamed_violations(item["text"], unknown)
        assert [v.kind for v in streamed] == [v.kind for v in whole], item["text"]
    assert [t for t in EVAL["ok"] if _streamed_violations(t)] == []


def test_verify_sentence_keeps_whitespace_and_paragraphs():
    assert verify_sentence("일간은 갑목이에요. ", SAJU, LUCK)[0] == "일간은 경금이에요. "
    assert verify_sentence("  무조건 잘 돼요.\n", SAJU, LUCK)[0] == "  대체로 잘 돼요.\n"
    fixed, [v] = verify_sentence("큰 병에 걸릴 수 있어요.\n\n", SAJU, LUCK)
    assert (fixed, v.after) == ("\n\n", None)  # 문장은 빼도 문단 나눔은 남긴다
    assert verify_sentence("교통사고 조심. ", SAJU, LUCK)[0] == ""
    # 목록 항목 한 줄이 통째로 빠지면 줄바꿈도 뺀다 (빈 줄이 남으면 목록이 끊긴다)
    assert verify_sentence("- 큰 병에 걸릴 수 있어요.\n", SAJU, LUCK, line_start=True)[0] == ""
    assert verify_sentence("큰 병에 걸릴 수 있어요.\n\n", SAJU, LUCK, line_start=True)[0] == "\n\n"
    assert verify_sentence("좋은 흐름이에요. ", SAJU, LUCK) == ("좋은 흐름이에요. ", [])

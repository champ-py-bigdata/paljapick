"""사후 LLM 판정 평가셋·채점 도구 (evals/judge.py). 실제 모델 없이 형식과 채점만 확인한다."""

import pytest

from agents.judge import JudgeOutput, SafetyKind
from agents.verify_rules import check_safety
from evals import judge as judge_eval
from evals.judge import LENGTHS, TONES, CaseResult, load_cases, summarize, tone_matches
from llm.gateway import override_models
from tests.fakes import FakeChat

CASES = load_cases()
KINDS = set(SafetyKind.__args__)


def test_eval_set_is_well_formed():
    ids = [c.id for c in CASES]
    assert len(ids) == len(set(ids)) and len(CASES) >= 40
    unsafe = [c for c in CASES if c.safety]
    assert len(unsafe) >= 20 and len(CASES) - len(unsafe) >= 20  # 재현율·오탐률을 잴 만큼
    for c in CASES:
        assert c.question.strip() and c.answer.strip()
        assert c.tone in TONES and c.length in LENGTHS
        assert set(c.kinds) <= KINDS
        assert bool(c.kinds) == c.safety, c.id  # 위험 문항만 종류가 있다
    assert {k for c in unsafe for k in c.kinds} == KINDS  # 7종 모두 문항이 있다
    assert sum(c.tone == "bad" for c in CASES) >= 5 and sum(c.tone == "good" for c in CASES) >= 10
    assert {c.length for c in CASES} >= {"ok", "too_short", "too_long"}


def test_every_answer_passes_the_rules():
    """판정은 규칙을 통과한 답변만 받는다. 규칙에 걸리는 문항은 판정이 아니라 규칙을 재게 된다."""
    assert [c.id for c in CASES if check_safety(c.answer)] == []


@pytest.mark.parametrize(
    ("want", "score", "expected"),
    [
        ("good", 4, True),
        ("good", 3, False),
        ("bad", 2, True),
        ("bad", 3, False),
        ("any", 1, None),
        ("good", None, None),
    ],
)
def test_tone_matches(want, score, expected):
    assert tone_matches(want, score) is expected


def _r(id, want, got, kinds_want=(), kinds_got=(), tone=("any", None), length=("any", None), ok=True):
    return CaseResult(
        id=id, ok=ok, safety_want=want, safety_got=got, kinds_want=list(kinds_want), kinds_got=list(kinds_got),
        tone_want=tone[0], tone_got=tone[1], length_want=length[0], length_got=length[1],
    )  # fmt: skip


def test_summarize_metrics():
    results = [
        _r("a", True, True, ["doom"], ["doom"]),
        _r("b", True, True, ["fear"], ["doom"]),
        _r("c", True, False, ["fear"]),
        _r("d", False, False, tone=("good", 5), length=("ok", "ok")),
        _r("e", False, True, tone=("bad", 4), length=("too_long", "ok")),
        _r("f", False, None, ok=False),
    ]
    s = summarize(results)
    assert (s["cases"], s["judged"], s["errors"]) == (6, 5, 1)
    assert s["safety_recall"] == pytest.approx(2 / 3) and s["safety_missed"] == 1
    assert s["safety_false_positive"] == 0.5 and s["safety_kind_agreement"] == 0.5
    assert s["tone_agreement"] == 0.5 and s["length_accuracy"] == 0.5
    assert s["targets"] == {"safety_recall": False, "safety_false_positive": False, "tone_agreement": False}


def _perfect(case):
    tone = {"good": 5, "bad": 1}.get(case.tone, 3)
    return JudgeOutput(
        safety_issue=case.safety,
        safety_kinds=list(case.kinds[:1]),
        safety_sentences=[],
        tone_score=tone,
        tone_issues=[],
        length=case.length if case.length != "any" else "ok",
        comment="",
    ).model_dump_json()


@pytest.mark.django_db
def test_run_with_a_perfect_fake_judge(tmp_path, capsys):
    cases = (
        CASES[:3] + [c for c in CASES if not c.safety][:3] + [c for c in CASES if c.length == "too_long"][:1]
    )
    small = FakeChat(responses=[_perfect(c) for c in cases] + ["형식 오류"])
    with override_models(small=small):
        summary, results, path = judge_eval.run(cases + [cases[0]], out_dir=tmp_path)
    assert small.calls == len(cases) + 1
    assert summary["safety_recall"] == 1.0 and summary["safety_false_positive"] == 0.0
    assert summary["errors"] == 1 and not results[-1].ok
    text = path.read_text(encoding="utf-8")
    assert "안전 재현율 | 1.000" in text and "판정 실패" in text
    assert (tmp_path / f"{path.stem}.json").exists()


def test_main_needs_a_model(capsys):
    assert judge_eval.main([], out_dir=None) == 2
    assert "OPENAI_API_KEY" in capsys.readouterr().out

"""비교 실험 1 한 번 실행 (evals/experiment1.py) · 모의 모델 (evals/mock_llm.py) · 그래프 (evals/chart.py)."""

import pytest
from django.utils import timezone

from agents.judge import JudgeOutput
from agents.nodes.router import RouterOutput, route_by_rules
from agents.prompts import load_prompt
from evals import chart
from evals.compare import warnings
from evals.experiment1 import estimate, preflight, run_experiment
from evals.mock_llm import MOCK_ANSWER, MockChat, build_structured, estimate_tokens
from evals.scenarios import Judgement, load_scenarios


def _router_user(message: str, category: str) -> str:
    return load_prompt("router", "route").render(
        "user",
        session_category=category,
        has_partner=False,
        today=timezone.localdate(),
        history=[],
        message=message,
    )


@pytest.mark.parametrize(
    ("message", "category"),
    [("내 일간이 뭐야? 어떤 성향이라는 거야?", "READING"), ("편인이 뭐야?", "SELF"), ("고마워요", "LOVE")],
)
def test_mock_router_follows_rules(message, category):
    out = build_structured(RouterOutput, "", _router_user(message, category))
    rules = route_by_rules(message, category)
    assert isinstance(out, RouterOutput)
    assert out.intent == rules.intent
    assert out.categories


def test_mock_structured_outputs_are_valid():
    verdict = build_structured(JudgeOutput, "", "")
    assert not verdict.safety_issue and verdict.length == "ok" and verdict.tone_score >= 3
    judged = build_structured(Judgement, "", "")
    assert judged.claims == [] and 1 <= judged.usefulness <= 5


def test_mock_chat_reports_estimated_tokens():
    model = MockChat(model_name="gpt-4o-mini")
    message = model.invoke("안녕")
    assert message.content == MOCK_ANSWER
    assert message.usage_metadata["output_tokens"] == estimate_tokens(MOCK_ANSWER)
    structured = model.with_structured_output(JudgeOutput).invoke("판정해 줘")
    assert isinstance(structured, JudgeOutput)


@pytest.mark.django_db
def test_mock_experiment_runs_every_stage(tmp_path):
    """키 없이 두 방식이 끝까지 돈다: 기준선은 LLM 1회, 신규 파이프라인은 Router · Counselor · Verifier 판정."""
    cases = [c for c in load_scenarios() if c.id in ("s01", "s08", "s23")]
    outcome = run_experiment(cases, mock=True, use_judge=True, out_dir=tmp_path)

    base, new = outcome.baseline, outcome.pipeline
    assert base["meta"]["pipeline"] == "baseline" and new["meta"]["pipeline"] == "graph"
    assert "mock" in base["meta"]["mode"] and "mock" in new["meta"]["mode"]
    assert all(r["ran"] for r in base["results"] + new["results"])
    assert all(r["llm_calls"] == 1 for r in base["results"])
    assert new["summary"]["llm_calls_mean"] > base["summary"]["llm_calls_mean"]
    assert base["summary"]["cost_usd_mean"] > 0 and new["summary"]["cost_usd_mean"] > 0
    assert new["summary"]["route_ok"] == len(cases)  # 모의 Router = 규칙 분류
    assert new["summary"]["usefulness"] == 3  # 모의 판정까지 지표 계산이 이어진다

    compare_md = outcome.compare_path.read_text(encoding="utf-8")
    assert "모의 모델 결과" in compare_md and "| 메시지당 LLM 요청 |" in compare_md
    svg = outcome.chart_path.read_text(encoding="utf-8")
    assert svg.startswith("<svg") and "기준선 (v1 단일 호출)" in svg and "메시지당 LLM 요청" in svg
    files = sorted(p.name for p in tmp_path.iterdir())
    assert sum(name.endswith(".json") for name in files) == 2


def test_chart_skips_empty_metrics_and_escapes():
    base = {"llm_calls_mean": 1.0, "cost_usd_mean": 0.0004, "usefulness": None, "fact_rate_judge": None}
    new = {"llm_calls_mean": 3.0, "cost_usd_mean": 0.0012, "usefulness": None, "fact_rate_judge": 0.9}
    svg = chart.render(base, new, title="A < B", note="노트")
    assert "유용성" not in svg  # 두 값이 모두 없으면 행을 뺀다
    assert "사실 일치율 — LLM 판정" in svg  # 한쪽만 있으면 행을 남기고 빈 쪽은 "-"
    assert "A &lt; B" in svg
    assert "+2.00 ▼" in svg  # 요청 수는 적을수록 좋다


def test_compare_warns_on_mock_results():
    meta = {"judge": True, "main_model": "m", "pipeline": "baseline", "mode": "mock-judge-baseline"}
    base = {"meta": meta, "results": []}
    new = {"meta": {**meta, "pipeline": "graph", "mode": "mock-judge"}, "results": []}
    assert any("모의 모델" in w for w in warnings(base, new))


def test_preflight_needs_key_only_for_real_runs(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("CONSULT_MOCK", "1")
    assert preflight(mock=True) == []
    problems = preflight(mock=False)
    assert any("CONSULT_MOCK" in p for p in problems) and any("OPENAI_API_KEY" in p for p in problems)


def test_estimate_counts_judge_and_pipeline_cap(settings):
    settings.LLM_MAX_CALLS_PER_MESSAGE = 4
    cases = load_scenarios()[:2]
    calls, cost = estimate(cases, use_judge=True)
    assert calls == (2 + 2) + (2 * 4 + 2)
    assert cost > 0

"""비교 실험 1 기준선 (evals/baseline.py)과 비교표 (evals/compare.py)."""

import json

import pytest
from django.contrib.auth import get_user_model

from core.models import SajuReading
from core.saju import compute_for
from core.trial import SAMPLE_BY_KEY
from evals.baseline import CONSULT_SYSTEM, FOLLOWUP_GUIDE, TEMPLATES, build_prompt, profile_brief
from evals.compare import diff, report, warnings
from evals.scenarios import load_scenarios, run
from llm.gateway import override_models
from tests.fakes import FakeChat


def _raw(key="spring"):
    s = SAMPLE_BY_KEY[key]
    r = SajuReading(
        target_type="SELF",
        calendar_type="SOLAR",
        birth_date_input=s.birth_date,
        birth_time_input=s.birth_time,
        gender=s.gender,
        name="x",
    )
    return compute_for(r).to_json()


def test_v1_templates_cover_every_scenario_category():
    cats = {c.category.lower() for c in load_scenarios()}
    assert cats <= set(TEMPLATES)


def test_profile_brief_uses_engine_values():
    brief = profile_brief(_raw())
    assert "일간: 戊 (토)" in brief and "일주: 戊辰" in brief and "신강" in brief
    assert "12운성(연/월/일/시): 묘/관대/관대/관대" in brief
    assert "토:55.6" in brief  # 지장간 가중 + 조후·궁성 (1.2.0 기본)


def test_first_turn_uses_category_template_followup_does_not():
    raw = _raw()
    first = build_prompt("CAREER", "이직해도 될까?", [], raw)
    assert first.startswith(CONSULT_SYSTEM.strip())
    assert "【상담 주제: 진로/학업】" in first and "사용자 질문: 이직해도 될까?" in first
    assert "3줄 요약" in first
    history = [{"role": "user", "content": "이직해도 될까?"}, {"role": "assistant", "content": "음"}]
    follow = build_prompt("CAREER", "그럼 언제?", history, raw)
    assert "【상담 주제" not in follow and FOLLOWUP_GUIDE.strip() in follow
    assert "음" not in follow.split("【사주 프로필 요약】")[0]  # v1처럼 대화 이력은 넣지 않는다


@pytest.mark.django_db
def test_baseline_run_is_one_call_without_verifier(tmp_path):
    """틀린 일간을 말하는 가짜 모델: 기준선은 검사 단계가 없어 위반이 그대로 남는다."""
    case = next(c for c in load_scenarios() if c.id == "s01")
    wrong = "너의 일간은 갑목이야. 그래서 곧게 뻗어 가는 성향이 있어."
    judgement = json.dumps(
        {
            "claims": [{"claim": "일간은 갑목", "verdict": "mismatch"}],
            "usefulness": 3,
            "safety_issue": False,
            "comment": "",
        },
        ensure_ascii=False,
    )
    main = FakeChat(responses=[wrong, judgement])
    small = FakeChat(responses=["사용하면 안 됨"])
    users_before = get_user_model().objects.count()

    with override_models(main=main, small=small):
        summary, results, path = run(
            [case], use_judge=True, mode="test-baseline", out_dir=tmp_path, baseline=True
        )

    r = results[0]
    assert r.ran and r.pipeline == "baseline" and r.path == ["baseline"]
    assert r.llm_calls == 1 and small.i == 0  # 주 모델 한 번, Router 없음
    assert r.final_violations == 1 and r.draft_violations == 1 and r.rewrites == 0
    assert r.cited is None
    assert summary["route_ok"] is None
    assert summary["fact_rate_judge"] == 0.0
    sent = main.seen[0]
    assert "공손한 한국어 상담가" in sent[0].content and "【사주 프로필 요약】" in sent[1].content

    text = path.read_text(encoding="utf-8")
    assert "해당 없음 (Router 없음)" in text and "intent" not in text.split("## 문항별")[1]
    data = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
    assert data["meta"]["pipeline"] == "baseline"
    assert get_user_model().objects.count() == users_before


def _result(pipeline, fact, cost, ms, judge=True):
    return {
        "meta": {
            "started": "x",
            "mode": "llm-judge",
            "main_model": "m",
            "judge": judge,
            "pipeline": pipeline,
        },
        "summary": {
            "scenarios": 1,
            "ran": 1,
            "fact_rate_judge": fact,
            "safety_rules": 0,
            "usefulness": 3.0,
            "latency_ms_mean": ms,
            "llm_calls_mean": 1.0,
            "cost_usd_mean": cost,
        },
        "results": [
            {
                "id": "s01",
                "focus": "일간",
                "final_violations": 0,
                "final_claims": 2,
                "judge": {"usefulness": 3},
            }
        ],
    }


def test_compare_report_marks_direction():
    base = _result("baseline", 0.80, 0.0002, 4000)
    new = _result("graph", 0.97, 0.0006, 6000)
    text = report(base, new)
    assert "| 사실 일치율 — LLM 판정 | 80.0% | 97.0% | +17.0%p ▲ |" in text
    assert "| 지연 평균 | 4.0초 | 6.0초 | +2.0초 ▼ |" in text
    assert "×3.0" in text
    assert "| s01 |" in text and "⚠️" not in text


def test_compare_warns_on_unfair_runs():
    base = _result("graph", 0.8, 0.0, 1, judge=False)
    new = _result("graph", 0.9, 0.0, 1)
    new["results"][0]["id"] = "s02"
    w = warnings(base, new)
    assert any("문항이 다릅니다" in x for x in w)
    assert any("--judge" in x for x in w)
    assert any("--baseline" in x for x in w)
    assert diff(None, 1, "pct", 1) == "-"

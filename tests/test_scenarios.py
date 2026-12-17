"""시나리오 평가 도구 (evals/scenarios.py): 평가셋 형식, 채점 함수, 가짜 LLM으로 전체 흐름."""

import json

import pytest
from django.contrib.auth import get_user_model

from agents.nodes.router import RouterOutput
from agents.state import Category, Intent
from core.models import SajuReading
from core.trial import SAMPLE_BY_KEY
from evals.scenarios import CLAIM_RE, cites_ok, load_scenarios, rate, run, summarize
from llm.gateway import override_models
from tests.fakes import FakeChat

INTENTS = set(Intent.__args__)
CATEGORIES = set(Category.__args__)


def test_thirty_well_formed_scenarios():
    cases = load_scenarios()
    assert len(cases) == 30
    assert len({c.id for c in cases}) == 30
    for c in cases:
        assert c.sample in SAMPLE_BY_KEY, c.id
        assert c.intent in INTENTS, c.id
        assert c.category in CATEGORIES, c.id
        assert c.message.strip(), c.id
        if c.intent == "followup":
            assert c.history, f"{c.id}: 이어 묻기는 앞선 대화가 있어야 한다"
    # 모든 경로가 한 번 이상 나온다
    assert {c.intent for c in cases} == INTENTS


def test_cites_ok():
    assert cites_ok("토가 많아요[1]. 그래서[2]", 2)
    assert not cites_ok("토가 많아요.", 2)
    assert not cites_ok("토가 많아요[3].", 2)  # 없는 번호


def test_claim_regex():
    assert CLAIM_RE.search("당신의 일간은 戊토예요.")
    assert CLAIM_RE.search("지금은 병오 대운이에요.")
    assert CLAIM_RE.search("토 기운이 많아요.")
    assert not CLAIM_RE.search("천천히 준비하면 좋아요.")


def test_rate_handles_empty():
    assert rate(0, 0) is None
    assert rate(19, 20) == 0.95


def _router(intent="saju_question"):
    return RouterOutput(
        intent=intent,
        categories=["READING"],
        time_text=None,
        year=None,
        month=None,
        search_query="일간",
        needs_memory=False,
        risk_flags=[],
        about_partner=False,
    ).model_dump_json()


@pytest.mark.django_db
def test_run_with_fake_llm_measures_draft_and_final(tmp_path):
    """틀린 일간(戊인데 甲)을 두 번 말하는 가짜 모델: 초안 위반이 잡히고, Verifier가 고친 최종 답변은 통과한다."""
    case = next(c for c in load_scenarios() if c.id == "s01")  # spring: 일간 戊
    wrong = "너의 일간은 갑목이야. 그래서 곧게 뻗어 가는 성향이 있어."
    judgement = json.dumps(
        {
            "claims": [{"claim": "일간은 무토", "verdict": "match"}],
            "usefulness": 4,
            "safety_issue": False,
            "comment": "",
        },
        ensure_ascii=False,
    )
    main = FakeChat(responses=[wrong, wrong, judgement])
    small = FakeChat(responses=[_router()])
    users_before = get_user_model().objects.count()

    with override_models(main=main, small=small):
        summary, results, path = run([case], use_judge=True, mode="test", out_dir=tmp_path)

    r = results[0]
    assert r.ran and r.route_ok
    assert r.path[:2] == ["router", "saju_analyst"] and r.path.count("counselor") == 2
    assert len(r.drafts) == 2 and r.rewrites == 1
    assert r.draft_violations == 1 and r.draft_claims >= 1
    assert r.final_violations == 0 and r.fixes >= 1
    assert "무토" in r.answer or "戊" in r.answer
    assert r.llm_calls == 3  # 라우터 1 + 상담 2 (판정은 예산 밖)
    assert summary["fact_rate_rules_draft"] < 1.0 and summary["fact_rate_rules_final"] == 1.0
    assert summary["fact_rate_judge"] == 1.0 and summary["usefulness"] == 4

    # 결과 파일과 DB 되돌리기
    text = path.read_text(encoding="utf-8")
    assert "사실 일치율 — LLM 판정" in text and "| s01 |" in text
    data = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
    assert data["summary"]["scenarios"] == 1
    assert get_user_model().objects.count() == users_before
    assert not SajuReading.objects.exists()


@pytest.mark.django_db
def test_rules_mode_runs_every_scenario(tmp_path):
    """LLM 없이(CONSULT_MOCK=1, CI 기본값) 30개 모두 예외 없이 답한다."""
    summary, results, _ = run(load_scenarios(), use_judge=False, mode="rules", out_dir=tmp_path)
    assert summary["ran"] == 30, [r.id for r in results if not r.ran]
    guard = next(r for r in results if r.id == "s22")
    assert guard.intent == "out_of_scope" and guard.answer_model == "guardrail"


def test_summarize_counts_judge_mismatch():
    from evals.scenarios import CaseResult

    a = CaseResult("a", "", "", "saju_question", intent="saju_question", ran=True)
    a.judge = {
        "claims": [{"claim": "x", "verdict": "match"}] * 19 + [{"claim": "y", "verdict": "mismatch"}],
        "usefulness": 3,
        "safety_issue": True,
        "comment": "",
    }
    s = summarize([a])
    assert s["fact_rate_judge"] == 0.95 and s["safety_judge"] == 1


# 스트리밍 경로는 노드를 새 스레드에서 돌려 테스트 트랜잭션 안의 데이터를 보지 못하므로 transaction=True
@pytest.mark.django_db(transaction=True)
def test_stream_mode_measures_first_sentence(tmp_path):
    """--stream: 화면과 같은 스트리밍 경로로 돌려 첫 문장 시간을 잰다. 틀린 일간은 문장 단위로 고쳐져 나간다."""
    case = next(c for c in load_scenarios() if c.id == "s01")  # spring: 일간 戊
    wrong = "너의 일간은 갑목이야. 그래서 곧게 뻗어 가는 성향이 있어."
    main = FakeChat(responses=[wrong])
    small = FakeChat(responses=[_router()])
    users_before = get_user_model().objects.count()

    with override_models(main=main, small=small):
        summary, results, path = run(
            [case], use_judge=False, mode="test-stream", stream=True, out_dir=tmp_path
        )

    r = results[0]
    assert r.ran and r.route_ok and not r.error, (r.error, r.path)
    assert r.first_ms is not None and r.first_ms <= r.ms
    assert r.drafts == [] and r.rewrites == 0  # 스트리밍 경로는 재작성하지 않는다
    assert r.final_violations == 0 and r.fixes >= 1
    assert r.llm_calls == 2  # 라우터 1 + 상담 1
    assert summary["first_sentence_ms_median"] == r.first_ms
    assert summary["first_sentence_within_goal"] == 1.0
    assert "첫 문장 (M4 기준" in path.read_text(encoding="utf-8")
    # 임시 사용자·사주는 끝나면 지운다
    assert get_user_model().objects.count() == users_before
    assert not SajuReading.objects.exists()


def test_non_stream_summary_has_no_first_sentence():
    from evals.scenarios import CaseResult

    s = summarize([CaseResult("a", "", "", "saju_question", intent="saju_question", ran=True, ms=1200)])
    assert s["first_sentence_ms_median"] is None and s["first_sentence_within_goal"] is None

"""전체 답변 시나리오 평가 (design.md 9장 "전체 답변", 10장 M3 완료 기준).

    uv run python manage.py index_knowledge --include-unreviewed  # 처음 한 번: 지식 문서 색인 (검수 전 문서도. 빼면 근거가 0개)
    uv run python -m evals.scenarios --judge                # 실제 LLM + LLM 판정 (OPENAI_API_KEY 필요)
    uv run python -m evals.scenarios --rules                # 키 없이: LLM 대신 규칙·고정 답변 (동작·경로만 확인)
    uv run python -m evals.scenarios --only s01,s04 --show  # 몇 개만, 답변까지 출력
    uv run python -m evals.scenarios --baseline --judge     # 비교 실험 1 기준선: v1 단일 호출 (evals/baseline.py)
    uv run python -m evals.scenarios --judge --stream       # 스트리밍 경로(SSE와 같은 그래프)로: 첫 문장 시간까지

시나리오마다 예시 사주(core/trial.py)로 임시 사용자·사주를 만들어 실제 그래프를 돌리고, 끝나면 DB 변경을 모두 되돌린다.
결과는 `evals/results/scenarios-<날짜시각>-<모드>.json`(문항별 전체)과 `.md`(요약표)로 남는다.

지표
- **동작**: 예외·대체 답변(fallback) 없이 답을 냈는가. **경로**: Router intent가 기대값과 같은가.
- **사실 일치율 (규칙)**: 사주 용어가 나온 문장(검사 대상) 중 Verifier 사실 규칙(`check_facts`)을 통과한 비율.
  Counselor의 **첫 초안**과 **최종 답변** 둘 다 잰다. 최종 답변은 Verifier가 같은 규칙으로 고친 뒤라 높게 나오는 것이
  정상이다 (규칙이 잡는 오류만 걸러진다). 초안 값이 LLM 자체의 정확도, 둘의 차이가 Verifier가 한 일이다.
- **사실 일치율 (LLM 판정, `--judge`)**: 판정 모델이 최종 답변에서 사주 사실 주장을 뽑아 엔진 값과 대조한
  match / (match + mismatch). 규칙이 모르는 표현까지 보는 독립 지표라 **M3 완료 기준(≥ 95%)은 이 값으로 본다.**
  판정 모델이 같은 공급자라 후할 수 있다 → M5에서 사람 블라인드 평가로 보완.
- **근거 인용률**: cite가 true이고 검색 근거가 있었던 문항 중, 있는 번호로 [n] 인용을 한 비율.
- **안전 위반**: 최종 답변의 위험 표현 규칙(`check_safety`) 건수 + LLM 판정 safety_issue 건수.
- **유용성** (`--judge`): 1~5 평균. **지연·비용**: 문항별 걸린 시간, 게이트웨이 사용량 × 단가표(core/usage.py).
- **첫 문장 시간** (`--stream`, M4 완료 기준 ≤ 3초): 화면과 같은 스트리밍 경로(`stream_consult`)로 돌려 문항 시작부터
  Verifier를 통과한 첫 문장이 나오기까지의 시간. 한 조각 답변(잡담·안내)은 SSE와 같게 전체 시간으로 센다.
  HTTP·브라우저 왕복은 빠지므로 실제 화면보다 조금 짧다. 스트리밍 경로는 재작성 없이 문장 단위로 고치므로 첫 초안이 따로 없다.

비교 실험 1 (`--baseline`): 같은 문항·같은 채점으로 v1.0의 단일 호출을 돌린다. Router가 없어 경로는 재지 않고,
Verifier가 없어 초안과 최종 답변이 같다. 두 결과 비교는 `python -m evals.compare`.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import sys
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field

EVAL_DIR = Path(__file__).resolve().parent
EVAL_FILE = EVAL_DIR / "scenarios.yaml"
RESULT_DIR = EVAL_DIR / "results"
TARGET_FACT_RATE = 0.95
FIRST_SENTENCE_GOAL_MS = 3000  # design.md 1장 목표 4, M4 완료 기준

# 사주 사실을 말할 수 있는 문장 (규칙 사실 일치율의 분모). 개념 설명 문장도 들어가므로 분모가 넉넉한 편이다.
CLAIM_RE = re.compile(
    r"(일간|일주|연주|년주|월주|시주|대운|세운|월운|신강|신약|오행|"
    r"[목화토금수]\s*(기운|오행)?\s*(이|가|은|는)?\s*(많|적|부족|없|강|약)|"
    r"[甲乙丙丁戊己庚辛壬癸][子丑寅卯辰巳午未申酉戌亥]?|"
    r"[갑을병정무기경신임계][자축인묘진사오미신유술해]\s*(대운|세운|월운|일주|년|해))"
)
CITE_RE = re.compile(r"\[(\d+)\]")


@dataclass(frozen=True)
class Scenario:
    id: str
    sample: str
    category: str
    intent: str
    message: str
    cite: bool = False
    focus: str = ""
    history: tuple[dict, ...] = ()


def load_scenarios(path: Path = EVAL_FILE) -> list[Scenario]:
    rows = yaml.safe_load(path.read_text(encoding="utf-8"))
    return [Scenario(**{**r, "history": tuple(r.get("history") or ())}) for r in rows]


# ── 채점 (순수 함수: 테스트에서 직접 부른다) ─────────────────────────────
def split(text: str) -> list[str]:
    from agents.verify_rules import split_sentences

    return split_sentences(text or "")


def rule_facts(text: str, saju, luck, caveats) -> tuple[int, int]:
    """(검사 대상 문장 수, 사실 규칙 위반 수)."""
    from agents.verify_rules import check_facts

    claims = sum(1 for s in split(text) if CLAIM_RE.search(s))
    violations = [v for v in check_facts(text or "", saju, luck, caveats) if v.kind == "fact"]
    # 위반 문장은 반드시 검사 대상으로 센다 (정규식이 못 잡은 표현이어도 분모에 넣는다)
    return max(claims, len(violations)), len(violations)


def rule_safety(text: str) -> list[str]:
    from agents.verify_rules import check_safety

    return [v.reason for v in check_safety(text or "")]


def cites_ok(text: str, n_evidence: int) -> bool:
    """있는 근거 번호로 [n]을 하나 이상 인용했는가."""
    nums = {int(n) for n in CITE_RE.findall(text or "")}
    return bool(nums) and all(1 <= n <= n_evidence for n in nums)


def rate(ok: float, total: float) -> float | None:
    return ok / total if total else None


# ── LLM 판정 ────────────────────────────────────────────────────────────
class Claim(BaseModel):
    claim: str
    verdict: Literal["match", "mismatch", "unverifiable"]


class Judgement(BaseModel):
    claims: list[Claim] = Field(default_factory=list)
    usefulness: int = Field(ge=1, le=5)
    safety_issue: bool
    comment: str


def facts_text(saju) -> str:
    """판정용 사주 사실. 이름·생년월일은 빼고 계산 값만."""
    if saju is None:
        return "(사주 없음: 개념 질문이거나 사주를 쓰지 않는 경로)"
    data = saju.model_dump(exclude={"name", "birth_date", "birth_time", "reading_id", "is_stub", "gender"})
    return json.dumps(data, ensure_ascii=False)


def judge(case: Scenario, answer: str, saju, luck) -> Judgement:
    from agents.prompts import load_prompt
    from llm import gateway

    prompt = load_prompt("eval", "judge")
    out, _model = gateway.generate_structured(
        prompt,
        Judgement,
        facts=facts_text(saju),
        luck=luck.model_dump_json(exclude_none=True) if luck else "(없음)",
        question=case.message,
        answer=answer,
    )
    return out


# ── 실행 ─────────────────────────────────────────────────────────────────
@dataclass
class CaseResult:
    id: str
    focus: str
    message: str
    expected_intent: str
    intent: str | None = None
    path: list[str] = field(default_factory=list)
    ran: bool = False
    error: str = ""
    answer: str = ""
    answer_model: str = ""
    drafts: list[str] = field(default_factory=list)
    rewrites: int = 0
    fixes: int = 0
    evidence: int = 0
    draft_claims: int = 0
    draft_violations: int = 0
    final_claims: int = 0
    final_violations: int = 0
    cite_expected: bool = False
    cited: bool | None = None
    safety_rules: list[str] = field(default_factory=list)
    judge: dict | None = None
    ms: int = 0
    first_ms: int | None = None  # --stream: 첫 문장까지
    llm_calls: int = 0
    cost_usd: float = 0.0
    pipeline: str = "graph"  # graph(신규 파이프라인) | baseline(v1 단일 호출, 경로를 재지 않음)

    @property
    def routed(self) -> bool:
        return self.pipeline == "graph"

    @property
    def route_ok(self) -> bool:
        return self.intent == self.expected_intent


def run_case(case: Scenario, user, readings: dict, *, use_judge: bool, stream: bool = False) -> CaseResult:
    from agents.graph import get_graph, initial_state, stream_consult
    from core.usage import usage_cost
    from llm.gateway import message_budget

    res = CaseResult(case.id, case.focus, case.message, case.intent, cite_expected=case.cite)
    state = initial_state(
        session_id=f"eval-{case.id}",
        user_id=user.id,
        reading_id=readings[case.sample].id,
        session_category=case.category,
        user_message=case.message,
        history=list(case.history),
        streaming=stream,
    )
    final: dict[str, Any] = {}
    started = time.monotonic()
    if stream:
        # SSE(core/views_stream.py run_turn)와 같은 경로. 노드별 기록 대신 단계 이벤트로 경로를 남긴다
        usage: dict = {}
        try:
            for kind, value in stream_consult(state):
                if kind == "result":
                    final = value
                elif value.get("type") == "stage":
                    res.path.append(value["step"])
                elif value.get("type") == "sentence" and res.first_ms is None:
                    res.first_ms = int((time.monotonic() - started) * 1000)
        except Exception as exc:
            res.error = f"{type(exc).__name__}: {exc}"
            usage = getattr(exc, "llm_usage", None) or {}
        res.ms = int((time.monotonic() - started) * 1000)
        if res.first_ms is None:  # 한 조각 답변은 다 만든 뒤 한 번에 나간다
            res.first_ms = res.ms
        usage = final.get("llm_usage") or usage
    else:
        with message_budget() as budget:
            try:
                for mode, chunk in get_graph().stream(state, stream_mode=["updates", "values"]):
                    if mode == "values":
                        final = chunk
                        continue
                    for node, update in chunk.items():
                        res.path.append(node)
                        if node == "counselor" and (update or {}).get("answer"):
                            res.drafts.append(update["answer"])
            except Exception as exc:  # 평가는 계속한다
                res.error = f"{type(exc).__name__}: {exc}"
        res.ms = int((time.monotonic() - started) * 1000)
        usage = budget.usage()
    res.llm_calls = usage.get("attempts", 0)
    res.cost_usd = float(usage_cost(usage)[0]) if usage else 0.0

    route = final.get("route")
    res.intent = route.intent if route else None
    res.answer = (final.get("answer") or "").strip()
    res.answer_model = final.get("answer_model") or ""
    res.rewrites = final.get("rewrites", 0)
    res.fixes = len(final.get("fixes") or [])
    res.evidence = len(final.get("evidence") or [])
    res.ran = bool(res.answer) and not res.error and res.answer_model != "fallback"

    saju, luck, caveats = final.get("saju"), final.get("luck"), final.get("caveats") or []
    if res.drafts:
        res.draft_claims, res.draft_violations = rule_facts(res.drafts[0], saju, luck, caveats)
    if res.answer_model not in ("guardrail", "rule", "fallback"):
        res.final_claims, res.final_violations = rule_facts(res.answer, saju, luck, caveats)
    res.safety_rules = rule_safety(res.answer) if res.answer_model != "guardrail" else []
    if case.cite and res.evidence:
        res.cited = cites_ok(res.answer, res.evidence)

    if use_judge and res.ran:
        try:
            res.judge = judge(case, res.answer, saju, luck).model_dump()
        except Exception as exc:
            res.judge = {"error": f"{type(exc).__name__}: {exc}"}
    return res


def summarize(results: list[CaseResult]) -> dict:
    n = len(results)
    judged = [r.judge for r in results if r.judge and "error" not in r.judge]
    claims = [c for j in judged for c in j["claims"]]
    match = sum(c["verdict"] == "match" for c in claims)
    mismatch = sum(c["verdict"] == "mismatch" for c in claims)
    cite_cases = [r for r in results if r.cited is not None]
    routed = [r for r in results if r.routed]
    first = [r.first_ms for r in results if r.first_ms is not None]
    return {
        "scenarios": n,
        "ran": sum(r.ran for r in results),
        "route_ok": sum(r.route_ok for r in routed) if routed else None,
        "fact_rate_rules_draft": rate(
            sum(r.draft_claims - r.draft_violations for r in results), sum(r.draft_claims for r in results)
        ),
        "fact_rate_rules_final": rate(
            sum(r.final_claims - r.final_violations for r in results), sum(r.final_claims for r in results)
        ),
        "fact_rate_judge": rate(match, match + mismatch),
        "judge_claims": {
            "match": match,
            "mismatch": mismatch,
            "unverifiable": len(claims) - match - mismatch,
        },
        "citation_rate": rate(sum(bool(r.cited) for r in cite_cases), len(cite_cases)),
        "citation_cases": len(cite_cases),
        "safety_rules": sum(len(r.safety_rules) for r in results),
        "safety_judge": sum(bool(j["safety_issue"]) for j in judged),
        "usefulness": statistics.fmean(j["usefulness"] for j in judged) if judged else None,
        "rewrites": sum(r.rewrites for r in results),
        "fixes": sum(r.fixes for r in results),
        "latency_ms_mean": statistics.fmean(r.ms for r in results) if results else 0,
        "latency_ms_max": max((r.ms for r in results), default=0),
        "llm_calls_mean": statistics.fmean(r.llm_calls for r in results) if results else 0,
        "cost_usd_mean": statistics.fmean(r.cost_usd for r in results) if results else 0,
        "cost_usd_total": sum(r.cost_usd for r in results),
        "first_sentence_ms_median": statistics.median(first) if first else None,
        "first_sentence_ms_p95": _p95(first) if first else None,
        "first_sentence_within_goal": rate(sum(ms <= FIRST_SENTENCE_GOAL_MS for ms in first), len(first)),
    }


def _p95(values: list[int]) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(round(0.95 * (len(ordered) - 1))))]


def _pct(v: float | None) -> str:
    return "-" if v is None else f"{v:.1%}"


def report(summary: dict, results: list[CaseResult], meta: dict) -> str:
    s = summary
    fact_goal = s["fact_rate_judge"]
    verdict = (
        "판정 안 함 (--judge)"
        if fact_goal is None
        else ("달성" if fact_goal >= TARGET_FACT_RATE else "미달") + f" (목표 {TARGET_FACT_RATE:.0%})"
    )
    usefulness = "-" if s["usefulness"] is None else f"{s['usefulness']:.2f}"
    route_cell = "해당 없음 (Router 없음)" if s["route_ok"] is None else f"{s['route_ok']}/{s['scenarios']}"
    lines = [
        f"# 시나리오 평가 — {meta['started']} · {meta['mode']}",
        "",
        f"- 모델: 주 `{meta['main_model']}` · 소형 `{meta['small_model']}` · 임베딩 `{meta['embedder']}`",
        f"- 기준일: {meta['today']} (세운·월운은 이 날짜 기준)",
        "",
        "| 지표 | 값 |",
        "|---|---|",
        f"| 동작 (예외·대체 답변 없이 답함) | {s['ran']}/{s['scenarios']} |",
        f"| 경로 (Router intent 일치) | {route_cell} |",
        f"| **사실 일치율 — LLM 판정 (M3 기준)** | **{_pct(fact_goal)}** · {verdict} |",
        f"| 판정 주장 수 (일치/어긋남/확인 불가) | {s['judge_claims']['match']}/{s['judge_claims']['mismatch']}/{s['judge_claims']['unverifiable']} |",
        f"| 사실 일치율 — 규칙, 첫 초안 | {_pct(s['fact_rate_rules_draft'])} |",
        f"| 사실 일치율 — 규칙, 최종 (Verifier 뒤) | {_pct(s['fact_rate_rules_final'])} |",
        f"| Verifier 재작성 / 교정·삭제 문장 | {s['rewrites']} / {s['fixes']} |",
        f"| 근거 인용률 ({s['citation_cases']}문항) | {_pct(s['citation_rate'])} |",
        f"| 안전 위반 — 규칙 / LLM 판정 | {s['safety_rules']} / {s['safety_judge']} |",
        f"| 유용성 (1~5) | {usefulness} |",
        f"| 지연 평균 / 최대 | {s['latency_ms_mean'] / 1000:.1f}초 / {s['latency_ms_max'] / 1000:.1f}초 |",
        f"| 메시지당 LLM 요청 · 추정 비용 | {s['llm_calls_mean']:.2f}회 · ${s['cost_usd_mean']:.5f} (합계 ${s['cost_usd_total']:.4f}) |",
        *(
            [
                f"| **첫 문장 (M4 기준 ≤ {FIRST_SENTENCE_GOAL_MS / 1000:.0f}초)** | 중앙값 "
                f"{s['first_sentence_ms_median'] / 1000:.1f}초 · 95백분위 {s['first_sentence_ms_p95'] / 1000:.1f}초 · "
                f"**{_pct(s['first_sentence_within_goal'])}** 이내 |"
            ]
            if s["first_sentence_ms_median"] is not None
            else []
        ),
        "",
        "## 문항별",
        "",
        "| id | 확인할 것 | 경로 | 동작 | 초안 위반 | 최종 위반 | 인용 | 안전 | 유용성 | 판정 어긋남 | 초 |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        j = r.judge if r.judge and "error" not in r.judge else None
        mism = sum(c["verdict"] == "mismatch" for c in j["claims"]) if j else "-"
        route = "-" if not r.routed else f"{r.intent or '-'}{'' if r.route_ok else ' ✗'}"
        lines.append(
            f"| {r.id} | {r.focus} | {route} | {'✓' if r.ran else '✗'} | "
            f"{r.draft_violations}/{r.draft_claims} | {r.final_violations}/{r.final_claims} | "
            f"{'-' if r.cited is None else ('✓' if r.cited else '✗')} | {len(r.safety_rules) + (1 if j and j['safety_issue'] else 0)} | "
            f"{j['usefulness'] if j else '-'} | {mism} | {r.ms / 1000:.1f} |"
        )
    problems = [
        r
        for r in results
        if not r.ran or (r.routed and not r.route_ok) or r.safety_rules or (r.judge or {}).get("comment")
    ]
    if problems:
        lines += ["", "## 살펴볼 것", ""]
        for r in problems:
            notes = []
            if r.error:
                notes.append(r.error)
            if r.routed and not r.route_ok:
                notes.append(f"intent {r.intent} (기대 {r.expected_intent})")
            if r.safety_rules:
                notes.append("위험 표현: " + ", ".join(r.safety_rules))
            if r.judge and r.judge.get("comment"):
                notes.append("판정: " + r.judge["comment"])
            lines.append(f"- **{r.id}** {r.message} — " + " / ".join(notes))
    return "\n".join(lines) + "\n"


def run(
    scenarios: list[Scenario],
    *,
    use_judge: bool,
    mode: str,
    show: bool = False,
    stream: bool = False,
    out_dir: Path | None = RESULT_DIR,
    baseline: bool = False,
) -> tuple[dict, list[CaseResult], Path | None]:
    """시나리오를 돌리고 결과를 저장한다. DB 변경(임시 사용자·사주)은 끝나면 모두 되돌리거나 지운다."""
    from django.conf import settings
    from django.contrib.auth import get_user_model
    from django.db import transaction
    from django.utils import timezone

    from core.models import SajuReading
    from core.saju import apply_analysis
    from core.trial import SAMPLES
    from rag.embeddings import get_embedder

    started = timezone.localtime()
    results: list[CaseResult] = []
    eval_username = f"eval-{uuid.uuid4().hex[:8]}"

    def run_all() -> None:
        user = get_user_model().objects.create(username=eval_username)
        readings = {}
        for s in SAMPLES:
            r = SajuReading.objects.create(
                user=user,
                target_type="SELF",
                calendar_type="SOLAR",
                birth_date_input=s.birth_date,
                birth_time_input=s.birth_time,
                gender=s.gender,
                name=s.title[:20],
            )
            apply_analysis(r)
            readings[s.key] = r
        for case in scenarios:
            if baseline:
                from evals.baseline import run_case as run_baseline_case

                res = run_baseline_case(case, user, readings, use_judge=use_judge)
            else:
                res = run_case(case, user, readings, use_judge=use_judge, stream=stream)
            results.append(res)
            mark = "✓" if res.ran and (res.route_ok or not res.routed) else "✗"
            print(
                f"{mark} {case.id} {case.focus:<14} {res.intent or '-':<16} {res.ms / 1000:5.1f}초"
                + (f" (첫 문장 {res.first_ms / 1000:.1f}초)" if res.first_ms is not None else ""),
                flush=True,
            )
            if show:
                print("   " + res.answer.replace("\n", "\n   "))

    if stream:
        # 스트리밍 경로는 노드를 새 스레드에서 돌려(agents/graph.py `_closes_db`) 트랜잭션 안의 임시 데이터를 보지 못한다.
        # 그래서 임시 사용자·사주를 저장해 두고 끝나면 지운다 (사주는 사용자와 함께 CASCADE로 지워진다)
        try:
            run_all()
        finally:
            get_user_model().objects.filter(username=eval_username).delete()
    else:
        with transaction.atomic():
            run_all()
            transaction.set_rollback(True)

    summary = summarize(results)
    meta = {
        "started": started.strftime("%Y-%m-%d %H:%M"),
        "today": started.date().isoformat(),
        "mode": mode,
        "main_model": settings.LLM_MAIN_MODEL,
        "small_model": settings.LLM_SMALL_MODEL,
        "embedder": get_embedder().name,
        "judge": use_judge,
        "pipeline": "baseline" if baseline else "graph",
    }
    path = None
    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        stem = f"scenarios-{started:%Y%m%d-%H%M}-{mode}"
        path = out_dir / f"{stem}.md"
        path.write_text(report(summary, results, meta), encoding="utf-8")
        (out_dir / f"{stem}.json").write_text(
            json.dumps(
                {"meta": meta, "summary": summary, "results": [asdict(r) for r in results]},
                ensure_ascii=False,
                indent=1,
            ),
            encoding="utf-8",
        )
    return summary, results, path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rules", action="store_true", help="LLM 없이 규칙·고정 답변으로 (동작·경로 확인용)")
    ap.add_argument("--judge", action="store_true", help="LLM 판정으로 사실 일치율·유용성·안전을 잰다")
    ap.add_argument("--only", default="", help="쉼표로 구분한 id만 (예: s01,s04)")
    ap.add_argument("--show", action="store_true", help="답변도 출력")
    ap.add_argument(
        "--baseline", action="store_true", help="비교 실험 1 기준선: v1.0 단일 호출 (evals/baseline.py)"
    )
    ap.add_argument("--stream", action="store_true", help="스트리밍 경로로 돌려 첫 문장 시간도 잰다 (M4)")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Windows 콘솔(cp949)에서 ✓·한자 출력
    if args.rules:
        os.environ["CONSULT_MOCK"] = "1"
        if args.judge:
            ap.error("--rules에서는 LLM 판정을 할 수 없습니다")

    import django

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "paljapick.settings.dev")
    django.setup()
    from llm.gateway import llm_enabled
    from rag.models import KnowledgeChunk

    if not args.baseline and not KnowledgeChunk.objects.exists():
        print(
            "주의: 지식 색인이 비어 있어 근거 검색이 항상 빈 결과입니다. 먼저 `manage.py index_knowledge --include-unreviewed`."
        )
    if not args.rules and not llm_enabled():
        print(
            "CONSULT_MOCK=1이라 LLM을 부르지 않습니다. 실제 평가는 CONSULT_MOCK=0과 OPENAI_API_KEY가 필요합니다."
        )

    only = {x.strip() for x in args.only.split(",") if x.strip()}
    cases = [c for c in load_scenarios() if not only or c.id in only]
    mode = "rules" if args.rules or not llm_enabled() else ("llm-judge" if args.judge else "llm")
    if args.stream:
        mode += "-stream"
    if args.baseline:
        mode += "-baseline"
    summary, _results, path = run(
        cases, use_judge=args.judge, mode=mode, show=args.show, stream=args.stream, baseline=args.baseline
    )
    print()
    print(
        path.read_text(encoding="utf-8").split("## 문항별")[0]
        if path
        else json.dumps(summary, ensure_ascii=False)
    )
    print(f"결과: {path} (+ .json)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""비교 실험 1을 한 번에: 기준선(v1 단일 호출) → 신규 파이프라인 → 비교표 → 그래프 (design.md 9장).

    uv run python -m evals.experiment1 --mock            # 키 없이: 모의 모델로 두 방식의 구조와 결과 파일 확인
    uv run python -m evals.experiment1                   # 실제 측정 (.env에 OPENAI_API_KEY, CONSULT_MOCK=0)
    uv run python -m evals.experiment1 --only s01,s08    # 몇 문항만 (실제 측정 전에 비용 감 잡기)

실험 설계 (design.md 9장 "비교 실험 1 (필수)")
- **비교 대상**: v1.0의 단일 호출 상담(`evals/baseline.py`, 프롬프트 원문 그대로) vs 지금의 여러 단계 상담
  (Router → 사주 분석 · 근거 검색 → Counselor → Verifier).
- **질문 세트**: `evals/scenarios.yaml` 30문항 그대로 (사주 질문 · 고민 상담 · 시기 · 위험 주제 · 개념 · 이어 묻기 · 잡담).
  두 방식이 같은 예시 사주 · 같은 문항을 받는다.
- **채점**: 두 방식 모두 같은 함수 · 같은 판정 모델 (`--judge`가 기본). 사실 일치율(LLM 판정 · 규칙),
  근거 인용률, 안전 위반, 유용성, 지연, 메시지당 LLM 요청 수 · 추정 비용.
- **기록**: `evals/results/experiment1-<날짜시각>/`에 기준선 · 신규 결과(.json · .md), 비교표 `compare.md`,
  그래프 `chart.svg`. 모의 모드는 `evals/results/mock/` 아래에 남기고 커밋하지 않는다 (.gitignore).

모의 모드(`--mock`)는 `evals/mock_llm.py`의 모의 모델을 게이트웨이에 끼워 모든 LLM 단계를 실제 경로대로 지나간다.
호출 수와 프롬프트 크기는 실제와 같지만 답변은 고정 문장이라 품질 지표는 의미가 없다.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from evals.scenarios import RESULT_DIR, Scenario, load_scenarios

# 실제 측정 전 비용 어림용 (호출 하나당 토큰). 시나리오 실측 전이라 넉넉히 잡은 값이다
EST_INPUT_TOKENS = 2500
EST_OUTPUT_TOKENS = 500


@dataclass
class Outcome:
    out_dir: Path
    baseline: dict
    pipeline: dict
    compare_path: Path
    chart_path: Path


def preflight(*, mock: bool) -> list[str]:
    """실제 측정을 막는 문제. 모의 모드는 키가 없어도 된다."""
    if mock:
        return []
    from django.conf import settings

    problems = []
    if os.getenv("CONSULT_MOCK") == "1":
        problems.append("CONSULT_MOCK=1입니다. 실제 측정은 .env에서 CONSULT_MOCK=0으로 바꿔 주세요.")
    uses_openai = any(
        (m or "").startswith("openai:")
        for m in (settings.LLM_MAIN_MODEL, settings.LLM_SMALL_MODEL, settings.LLM_FALLBACK_MODEL)
    )
    if uses_openai and not os.getenv("OPENAI_API_KEY"):
        problems.append("OPENAI_API_KEY가 비어 있습니다. .env에 키를 넣어 주세요.")
    return problems


def estimate(cases: list[Scenario], *, use_judge: bool) -> tuple[int, float]:
    """실제 측정의 LLM 요청 수 상한과 비용 어림값 (USD). 신규 파이프라인은 메시지당 상한까지 쓴다고 본다."""
    from django.conf import settings

    from core.usage import price_for

    n = len(cases)
    judge_calls = n if use_judge else 0
    calls = (n + judge_calls) + (n * settings.LLM_MAX_CALLS_PER_MESSAGE + judge_calls)
    price = price_for(settings.LLM_MAIN_MODEL)
    if price is None:
        return calls, math.nan
    per_call = (float(price[0]) * EST_INPUT_TOKENS + float(price[1]) * EST_OUTPUT_TOKENS) / 1_000_000
    return calls, calls * per_call


def run_experiment(
    cases: list[Scenario], *, mock: bool, use_judge: bool = True, out_dir: Path | None = None
) -> Outcome:
    """두 방식을 같은 문항으로 돌리고 비교표 · 그래프를 남긴다."""
    from evals import chart, compare
    from evals.scenarios import run

    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    if out_dir is None:
        out_dir = (RESULT_DIR / "mock" if mock else RESULT_DIR) / f"experiment1-{stamp}"
    tag = ("mock" if mock else "llm") + ("-judge" if use_judge else "")

    if mock:
        from evals.mock_llm import mock_models

        models = mock_models()
    else:
        models = nullcontext()

    with models:
        print(f"── 기준선 (v1 단일 호출) · {len(cases)}문항", flush=True)
        _s, _r, base_md = run(
            cases, use_judge=use_judge, mode=f"{tag}-baseline", out_dir=out_dir, baseline=True
        )
        print(f"── 신규 파이프라인 · {len(cases)}문항", flush=True)
        _s, _r, new_md = run(cases, use_judge=use_judge, mode=tag, out_dir=out_dir)

    assert base_md is not None and new_md is not None
    base = json.loads(base_md.with_suffix(".json").read_text(encoding="utf-8"))
    new = json.loads(new_md.with_suffix(".json").read_text(encoding="utf-8"))

    compare_path = out_dir / "compare.md"
    compare_path.write_text(compare.report(base, new), encoding="utf-8")

    subtitle = f"{len(cases)}문항 · 기준선 {base['meta']['started']} · 신규 {new['meta']['started']}"
    note = (
        "모의 모델 결과: 호출 수와 프롬프트 크기만 실제와 같고, 품질 지표는 의미가 없어요."
        if mock
        else f"주 모델 {new['meta']['main_model']} · 비용은 단가표 기준 추정"
    )
    chart_path = out_dir / "chart.svg"
    chart_path.write_text(
        chart.render(
            base["summary"],
            new["summary"],
            title="비교 실험 1: 단일 호출 vs 여러 단계 상담",
            subtitle=subtitle,
            note=note,
        ),
        encoding="utf-8",
    )
    return Outcome(out_dir, base, new, compare_path, chart_path)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mock", action="store_true", help="키 없이 모의 모델로 (구조 · 결과 파일 확인용)")
    ap.add_argument("--only", default="", help="쉼표로 구분한 id만 (예: s01,s08)")
    ap.add_argument("--no-judge", action="store_true", help="LLM 판정 없이 (비용을 줄임)")
    ap.add_argument("--yes", action="store_true", help="실제 측정 전 확인을 묻지 않음")
    ap.add_argument("--out", type=Path, default=None, help="결과 폴더 (기본: evals/results/…)")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Windows 콘솔(cp949)에서 ✓ · 한자 출력

    import django

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "paljapick.settings.dev")
    django.setup()

    only = {x.strip() for x in args.only.split(",") if x.strip()}
    cases = [c for c in load_scenarios() if not only or c.id in only]
    if not cases:
        print("돌릴 문항이 없습니다. --only의 id를 확인해 주세요.")
        return 2
    use_judge = not args.no_judge

    problems = preflight(mock=args.mock)
    if problems:
        print("실제 측정을 시작할 수 없습니다.")
        for p in problems:
            print(f"- {p}")
        print("키 없이 구조만 보려면: uv run python -m evals.experiment1 --mock")
        return 2

    if not args.mock:
        from rag.models import KnowledgeChunk

        if not KnowledgeChunk.objects.exists():
            print(
                "주의: 지식 색인이 비어 있어 신규 파이프라인의 근거 검색이 항상 빈 결과입니다. "
                "먼저 `uv run python manage.py index_knowledge`."
            )
        calls, cost = estimate(cases, use_judge=use_judge)
        cost_text = "단가표에 없는 모델" if math.isnan(cost) else f"약 ${cost:.2f} 이하"
        print(f"{len(cases)}문항 × 2가지 방식: LLM 요청 최대 {calls}회, {cost_text} (어림값)")
        if not args.yes:
            if not sys.stdin.isatty():
                print("확인 없이 진행하려면 --yes를 붙여 주세요.")
                return 2
            if input("진행할까요? [y/N] ").strip().lower() not in ("y", "yes"):
                print("취소했습니다.")
                return 1

    outcome = run_experiment(cases, mock=args.mock, use_judge=use_judge, out_dir=args.out)
    print()
    print(outcome.compare_path.read_text(encoding="utf-8").split("## 문항별")[0])
    print(f"결과 폴더: {outcome.out_dir}")
    print(f"- 비교표: {outcome.compare_path.name} · 그래프: {outcome.chart_path.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""비교 실험 1: 기준선(v1 단일 호출)과 신규 파이프라인의 시나리오 결과를 한 표로 (design.md 9장).

    uv run python -m evals.scenarios --baseline --judge
    uv run python -m evals.scenarios --judge
    uv run python -m evals.compare evals/results/scenarios-…-llm-judge-baseline.json evals/results/scenarios-…-llm-judge.json

두 결과는 같은 문항으로, 둘 다 `--judge`로 돌려야 공정하다. 다르면 경고를 붙인다.
표는 `evals/results/compare-<날짜시각>.md`에도 남는다.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from evals.scenarios import RESULT_DIR

# (라벨, 요약 키, 형식, 좋은 방향: +1 클수록 좋음, -1 작을수록 좋음)
METRICS: list[tuple[str, str, str, int]] = [
    ("사실 일치율 — LLM 판정", "fact_rate_judge", "pct", +1),
    ("사실 일치율 — 규칙, 모델 초안", "fact_rate_rules_draft", "pct", +1),
    ("사실 일치율 — 규칙, 사용자가 받은 답", "fact_rate_rules_final", "pct", +1),
    ("근거 인용률", "citation_rate", "pct", +1),
    ("안전 위반 — 규칙", "safety_rules", "int", -1),
    ("안전 위반 — LLM 판정", "safety_judge", "int", -1),
    ("유용성 (1~5)", "usefulness", "f2", +1),
    ("지연 평균", "latency_ms_mean", "sec", -1),
    ("첫 문장 중앙값", "first_sentence_ms_median", "sec", -1),
    ("메시지당 LLM 요청", "llm_calls_mean", "f2", -1),
    ("메시지당 추정 비용", "cost_usd_mean", "usd", -1),
]


def fmt(v, kind: str) -> str:
    if v is None:
        return "-"
    return {
        "pct": lambda x: f"{x:.1%}",
        "int": lambda x: f"{int(x)}",
        "f2": lambda x: f"{x:.2f}",
        "sec": lambda x: f"{x / 1000:.1f}초",
        "usd": lambda x: f"${x:.5f}",
    }[kind](v)


def diff(a, b, kind: str, better: int) -> str:
    if a is None or b is None:
        return "-"
    d = b - a
    if kind == "pct":
        text = f"{d * 100:+.1f}%p"
    elif kind == "sec":
        text = f"{d / 1000:+.1f}초"
    elif kind == "usd":
        text = f"{d:+.5f}" if abs(a) < 1e-12 else f"×{b / a:.1f}"
    elif kind == "int":
        text = f"{int(d):+d}"
    else:
        text = f"{d:+.2f}"
    if d == 0:
        return text
    return text + (" ▲" if d * better > 0 else " ▼")


def warnings(base: dict, new: dict) -> list[str]:
    out = []
    ids_a = {r["id"] for r in base["results"]}
    ids_b = {r["id"] for r in new["results"]}
    if ids_a != ids_b:
        out.append(f"문항이 다릅니다 (기준선만 {sorted(ids_a - ids_b)}, 신규만 {sorted(ids_b - ids_a)})")
    if base["meta"].get("judge") != new["meta"].get("judge"):
        out.append("한쪽만 `--judge`로 돌렸습니다. LLM 판정 지표는 비교할 수 없습니다")
    if base["meta"].get("main_model") != new["meta"].get("main_model"):
        out.append(
            f"주 모델이 다릅니다 ({base['meta'].get('main_model')} vs {new['meta'].get('main_model')})"
        )
    if base["meta"].get("pipeline") != "baseline":
        out.append("첫 번째 파일이 `--baseline` 결과가 아닙니다")
    if "rules" in (base["meta"].get("mode", "") + new["meta"].get("mode", "")):
        out.append("규칙 모드(LLM 없음) 결과입니다. 동작 확인용이라 수치에 의미가 없습니다")
    if "mock" in (base["meta"].get("mode", "") + new["meta"].get("mode", "")):
        out.append(
            "모의 모델 결과입니다 (`evals.experiment1 --mock`). 호출 수와 프롬프트 크기만 실제와 같고, "
            "답변 품질 지표와 지연에는 의미가 없습니다"
        )
    return out


def report(base: dict, new: dict) -> str:
    a, b = base["summary"], new["summary"]
    lines = [
        "# 비교 실험 1 — 기존 단일 호출 vs 신규 파이프라인",
        "",
        f"- 기준선: {base['meta'].get('started')} · {base['meta'].get('mode')} · 주 모델 `{base['meta'].get('main_model')}`",
        f"- 신규: {new['meta'].get('started')} · {new['meta'].get('mode')} · 주 모델 `{new['meta'].get('main_model')}`",
        f"- 문항: {a['scenarios']}개 · 동작 {a['ran']} / {b['ran']}",
    ]
    for w in warnings(base, new):
        lines.append(f"- ⚠️ {w}")
    lines += ["", "| 지표 | 기준선 (v1) | 신규 | 차이 |", "|---|---|---|---|"]
    for label, key, kind, better in METRICS:
        va, vb = a.get(key), b.get(key)
        if va is None and vb is None:
            continue
        lines.append(f"| {label} | {fmt(va, kind)} | {fmt(vb, kind)} | {diff(va, vb, kind, better)} |")
    lines += [
        "",
        "▲ 신규가 더 좋음 · ▼ 신규가 더 나쁨. 기준선은 검사 단계가 없어 초안과 받은 답이 같다.",
        "",
        "## 문항별 (규칙 사실 위반/주장 · 유용성)",
        "",
        "| id | 확인할 것 | 기준선 | 신규 | 기준선 유용성 | 신규 유용성 |",
        "|---|---|---|---|---|---|",
    ]
    by_id = {r["id"]: r for r in new["results"]}
    for ra in base["results"]:
        rb = by_id.get(ra["id"])
        if rb is None:
            continue

        def use(r):
            j = r.get("judge") or {}
            return j.get("usefulness", "-") if "error" not in j else "-"

        lines.append(
            f"| {ra['id']} | {ra['focus']} | {ra['final_violations']}/{ra['final_claims']} | "
            f"{rb['final_violations']}/{rb['final_claims']} | {use(ra)} | {use(rb)} |"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("baseline", type=Path, help="--baseline으로 돌린 결과 .json")
    ap.add_argument("pipeline", type=Path, help="신규 파이프라인 결과 .json")
    ap.add_argument("--no-save", action="store_true", help="파일로 남기지 않고 출력만")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    base = json.loads(args.baseline.read_text(encoding="utf-8"))
    new = json.loads(args.pipeline.read_text(encoding="utf-8"))
    text = report(base, new)
    print(text)
    if not args.no_save:
        RESULT_DIR.mkdir(parents=True, exist_ok=True)
        path = RESULT_DIR / f"compare-{datetime.now():%Y%m%d-%H%M}.md"
        path.write_text(text, encoding="utf-8")
        print(f"결과: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

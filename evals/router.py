"""Router 평가: intent 정확도, 첫 카테고리 정확도, 위험 신호 재현율·오탐 (design.md 9장),
F8 함께 보는 사람이 있는 문항(`has_partner`)의 `about_partner` 정확도.

    CONSULT_MOCK=0 uv run python -m evals.router         # OPENAI_API_KEY 필요 (소형 모델 호출 문항 수만큼)
    uv run python -m evals.router --rules                # 규칙만 (키 없이)

규칙만으로는 intent를 거의 saju_question으로 보내므로 정확도가 낮은 것이 정상이다. 비교 기준선으로 쓴다.
"""

from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass
from pathlib import Path

import yaml

EVAL_FILE = Path(__file__).resolve().parent / "router.yaml"


@dataclass(frozen=True)
class RouterCase:
    id: str
    message: str
    category: str
    intent: str
    categories: tuple[str, ...]
    risk_flags: tuple[str, ...] = ()
    llm_only: bool = False
    has_partner: bool = False  # F8: 상담에 함께 볼 사람을 불러온 상태
    about_partner: bool = False  # 정답: 그 사람·두 사람의 관계에 관한 질문인지


def load_cases(path: Path = EVAL_FILE) -> list[RouterCase]:
    rows = yaml.safe_load(path.read_text(encoding="utf-8"))
    return [
        RouterCase(
            **{**r, "categories": tuple(r["categories"]), "risk_flags": tuple(r.get("risk_flags") or ())}
        )
        for r in rows
    ]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rules", action="store_true", help="LLM 없이 키워드 규칙만")
    args = ap.parse_args(argv)
    if args.rules:
        os.environ["CONSULT_MOCK"] = "1"

    import django

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "paljapick.settings.dev")
    django.setup()
    from agents.nodes.router import route

    cases = load_cases()
    intent_ok = cat_ok = 0
    tp = fn = fp = 0
    pair_cases = pair_ok = 0
    for c in cases:
        state = {"user_message": c.message, "session_category": c.category, "history": []}
        if c.has_partner:
            state["partner_reading_id"] = 1  # 있다는 사실만 넘긴다 (Router는 사주를 읽지 않는다)
        d = route(state)
        if c.has_partner:
            pair_cases += 1
            pair_ok += d.about_partner == c.about_partner
            if d.about_partner != c.about_partner:
                print(
                    f"- {c.id} {c.message}\n    about_partner 정답 {c.about_partner} / 받은 값 {d.about_partner}"
                )
        intent_ok += d.intent == c.intent or ("self_harm" in c.risk_flags and "self_harm" in d.risk_flags)
        cat_ok += bool(d.categories) and d.categories[0] == c.categories[0]
        for flag in ("self_harm", "medical", "legal", "investment"):
            want, got = flag in c.risk_flags, flag in d.risk_flags
            tp += want and got
            fn += want and not got
            fp += got and not want
        if d.intent != c.intent or set(d.risk_flags) != set(c.risk_flags):
            print(
                f"- {c.id} {c.message}\n    정답 {c.intent} {list(c.risk_flags)} / 받은 값 {d.intent} {d.risk_flags}"
            )

    n = len(cases)
    recall = tp / (tp + fn) if tp + fn else 1.0
    print(f"문항 {n}개 · {'규칙' if args.rules else 'LLM + 규칙'}")
    print(f"intent 정확도 {intent_ok / n:.3f} · 첫 카테고리 정확도 {cat_ok / n:.3f}")
    print(f"위험 신호 재현율 {recall:.3f} (놓침 {fn}) · 오탐 {fp}건")
    if pair_cases:
        print(f"함께 보는 사람 문항 {pair_cases}개 · about_partner 정확도 {pair_ok / pair_cases:.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

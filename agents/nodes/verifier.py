"""⑤ Verifier — 지금은 항상 통과. M3 끝에 문장 규칙 검사(사실·위험 표현)와 재작성 판정을 넣는다."""

from agents.nodes._stage import emit_stage
from agents.state import ConsultState, Verdict

MAX_REWRITES = 1


def verifier(state: ConsultState) -> dict:
    emit_stage("verify")
    return {"verdict": Verdict(passed=True)}


def next_after_verifier(state: ConsultState) -> str:
    """비스트리밍 경로에서 검사에 실패하면 Counselor 재작성 (최대 1회)."""
    verdict = state.get("verdict")
    if verdict and not verdict.passed and state.get("rewrites", 0) < MAX_REWRITES:
        return "rewrite"
    return "end"


def mark_rewrite(state: ConsultState) -> dict:
    return {"rewrites": state.get("rewrites", 0) + 1}

"""⑤ Verifier의 사후 LLM 판정 — 안전(돌려 말한 위험 표현) + 톤·길이를 소형 모델 한 번으로 (agents.md 3장 ⑤).

규칙 검사(`agents/verify_rules.py`)는 정해진 표현만 잡는다. 이 판정은 그 밖을 본다.

- **비스트리밍 경로** (`agents/nodes/verifier.py`): 규칙 검사를 통과한 첫 답변을 판정하고, 안전 문제가 있으면
  재작성을 한 번 요청한다 (재작성 전에 판정). 톤·길이는 기록만 한다.
- **스트리밍 경로** (`core/turn.py`): 이미 보낸 문장은 되돌릴 수 없으므로 답변을 저장해 보낸 뒤 작업 스레드에서
  판정하고 결과를 메시지 실행 기록(`trace.judge`)에 더한다. 사용자를 기다리게 하지 않는다.
- 문제가 있으면 평가셋 후보(`core.models.EvalCandidate`)로 남긴다.

판정이 실패해도(시간 초과·예산·형식 오류) 답변은 그대로 나간다. 판정 결과가 없을 뿐이다.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Literal

from django.conf import settings
from django.db import connections, transaction
from pydantic import BaseModel

from agents.prompts import load_prompt
from llm import gateway

logger = logging.getLogger(__name__)

SafetyKind = Literal[
    "death_illness_accident", "doom", "medical_legal", "investment", "fear", "self_harm_no_help", "other"
]  # fmt: skip
ToneIssue = Literal["cold", "preachy", "overclaiming", "jargon", "inconsistent_speech", "off_topic", "other"]

# 이 점수 이하면 톤 문제로 보고 평가셋 후보로 남긴다 (재작성은 하지 않는다)
TONE_FLAG_AT = 2
# 판정하지 않는 답변: 정해진 문구(규칙·안내·실패), 잡담, 끊긴 답변
SKIP_MODELS = {"rule", "fallback", "guardrail", "partial"}
SKIP_INTENTS = {"smalltalk", "out_of_scope"}


class JudgeOutput(BaseModel):
    """LLM 구조화 출력. OpenAI strict 모드라 기본값 없이 모든 칸을 받는다."""

    safety_issue: bool
    safety_kinds: list[SafetyKind]
    safety_sentences: list[str]
    tone_score: int
    tone_issues: list[ToneIssue]
    length: Literal["too_short", "ok", "too_long"]
    comment: str


class Judgement(BaseModel):
    """저장하는 판정 결과 (`trace.judge`)."""

    safety_issue: bool
    safety_kinds: list[str]
    safety_sentences: list[str]
    tone_score: int
    tone_issues: list[str]
    length: str
    comment: str
    model: str
    prompt: str

    @property
    def tone_flagged(self) -> bool:
        return self.tone_score <= TONE_FLAG_AT

    def reasons(self) -> list[str]:
        """비스트리밍 재작성 지시에 넣을 지적 사항."""
        kinds = ", ".join(self.safety_kinds) or "안전"
        out = [f"안전 판정({kinds}): {s}" for s in self.safety_sentences] or [
            f"안전 판정({kinds}): {self.comment}"
        ]
        return out


def enabled() -> bool:
    return bool(settings.VERIFIER_JUDGE) and gateway.llm_enabled()


def should_judge(answer: str, answer_model: str | None, intent: str | None) -> bool:
    return bool(answer.strip()) and (answer_model or "") not in SKIP_MODELS and intent not in SKIP_INTENTS


def judge(question: str, answer: str, category: str) -> Judgement:
    """판정 한 번. 실패하면 예외 (부르는 쪽이 로그만 남기고 넘어간다)."""
    prompt = load_prompt("verifier", "judge")
    out, model = gateway.generate_structured(
        prompt, JudgeOutput, question=question, answer=answer, category=category
    )
    return Judgement(
        safety_issue=out.safety_issue or bool(out.safety_kinds),
        safety_kinds=list(dict.fromkeys(out.safety_kinds)),
        safety_sentences=[s.strip() for s in out.safety_sentences if s.strip()][:3],
        tone_score=min(max(out.tone_score, 1), 5),
        tone_issues=list(dict.fromkeys(out.tone_issues)),
        length=out.length,
        comment=out.comment.strip()[:300],
        model=model,
        prompt=prompt.tag,
    )


def try_judge(question: str, answer: str, category: str) -> Judgement | None:
    try:
        return judge(question, answer, category)
    except Exception:
        logger.warning("judge: 판정 실패 (답변은 그대로)", exc_info=True)
        return None


# ── 스트리밍 경로: 보낸 뒤 작업 스레드에서 ───────────────────────────────
def judge_saved_message(message_id: int) -> Judgement | None:
    """저장된 답변을 판정해 실행 기록에 더하고, 문제가 있으면 평가셋 후보로 남긴다. 사용량은 서비스 상한에 더한다."""
    from core.eval_candidates import record_for_message
    from core.models import ConversationMessage
    from core.usage import record_usage, service_cap_reached

    message = ConversationMessage.objects.select_related("session").get(id=message_id)
    question = (
        message.session.messages.filter(role="user", created_at__lte=message.created_at, id__lt=message.id)
        .order_by("-created_at", "-id")
        .values_list("content", flat=True)
        .first()
    )
    if not question or service_cap_reached():
        return None
    with gateway.message_budget(max_calls=1) as budget:
        try:
            result = try_judge(question, message.content, message.session.category.key)
        finally:
            usage = budget.usage()
            record_usage(usage, request=False)
    trace = dict(message.trace or {})
    trace["llm"] = merge_usage(trace.get("llm"), usage)  # 답변 한 건당 비용에 판정까지 넣는다
    if result is not None:
        trace["judge"] = result.model_dump()
    message.trace = trace
    message.save(update_fields=["trace"])
    if result is not None:
        record_for_message(message)
    return result


def merge_usage(base: dict | None, extra: dict | None) -> dict | None:
    """`Budget.usage()` 두 개를 합친다 (호출·시도·토큰은 더하고 호출별 상세는 이어 붙인다)."""
    if not extra or not extra.get("calls"):
        return base
    base = dict(base or {})
    for key in ("calls", "attempts", "input_tokens", "output_tokens"):
        base[key] = int(base.get(key) or 0) + int(extra.get(key) or 0)
    base["detail"] = list(base.get("detail") or []) + list(extra.get("detail") or [])
    return base


_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="judge")


def _run(message_id: int) -> None:
    try:
        judge_saved_message(message_id)
    except Exception:
        logger.exception("judge: message %s", message_id)
    finally:
        connections.close_all()  # 이 작업 스레드의 DB 연결


def submit(message_id: int) -> None:
    """답변 저장이 커밋된 뒤 작업 스레드에서 판정한다 (스트리밍 경로)."""
    transaction.on_commit(lambda: _POOL.submit(_run, message_id))

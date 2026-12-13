"""평가셋 후보 자동 저장 (agents.md 3장 ⑤, `core.models.EvalCandidate`).

답변의 실행 기록(`trace`)과 피드백을 보고 이유를 정한다.
- `fix`: 규칙 검사가 문장을 고치거나 뺐다 (스트리밍 문장 단위 교정 포함)
- `rewrite`: 비스트리밍 경로에서 다시 썼다
- `judge_safety` / `judge_tone`: 사후 LLM 판정이 안전 문제 / 톤 점수 2 이하를 냈다
- `feedback`: 사용자가 👎를 눌렀다
"""

from __future__ import annotations

import logging

from django.db import IntegrityError, transaction

from agents.judge import TONE_FLAG_AT

from .models import ConversationMessage, EvalCandidate

logger = logging.getLogger(__name__)


def sources_from_trace(trace: dict | None) -> list[str]:
    trace = trace or {}
    out = []
    if trace.get("fixes"):  # 스트리밍 문장 단위 교정도 상태의 fixes로 들어온다
        out.append("fix")
    if trace.get("rewrites"):
        out.append("rewrite")
    judge = trace.get("judge") or {}
    if judge.get("safety_issue"):
        out.append("judge_safety")
    if judge and int(judge.get("tone_score") or 5) <= TONE_FLAG_AT:
        out.append("judge_tone")
    return out


def add(message: ConversationMessage, sources: list[str]) -> EvalCandidate | None:
    """이유를 더한다. 이미 있으면 합친다. 기록 실패가 답변 저장을 막지 않도록 예외는 로그만."""
    if not sources:
        return None
    try:
        with transaction.atomic():
            candidate, created = EvalCandidate.objects.select_for_update().get_or_create(
                message=message, defaults={"sources": list(dict.fromkeys(sources))}
            )
            if not created:
                merged = list(dict.fromkeys([*candidate.sources, *sources]))
                if merged != candidate.sources:
                    candidate.sources = merged
                    candidate.save(update_fields=["sources", "updated_at"])
        return candidate
    except IntegrityError:  # 같은 답변을 두 곳에서 동시에 만들었다 → 다시 합친다
        return add(message, sources)
    except Exception:
        logger.exception("eval candidate: 저장 실패 (message=%s)", message.id)
        return None


def record_for_message(message: ConversationMessage) -> EvalCandidate | None:
    return add(message, sources_from_trace(message.trace))

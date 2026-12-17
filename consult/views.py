"""상담 요약·단발 상담 API. (요약 화면은 web/views.py의 상담 기록)"""

import json
import logging

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import redirect
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from agents import report
from consult.services.prompts_consult import build_prompt
from core.limits import daily_limit_reached
from core.models import ConversationMessage, ConversationSession
from core.partner import dialog
from core.usage import SERVICE_LIMIT_REPLY, record_usage, service_cap_reached
from llm import gateway

logger = logging.getLogger(__name__)

DEFAULT_SYSTEM = "너는 공손한 한국어 상담가다. 모르면 모른다고 말하고, 과장/단정은 피하라."
LLM_DOWN = {
    "error": "llm_unavailable",
    "message": "지금은 답변을 만들 수 없어요. 잠시 후 다시 시도해 주세요.",
}


def j(data, status=200):
    return JsonResponse(data, status=status, json_dumps_params={"ensure_ascii": False})


def _complete_recorded(system: str, user: str, *, label: str) -> gateway.Reply:
    """LLM 호출 하나를 메시지 예산 안에서 하고, 성공·실패와 상관없이 사용량을 하루 기록에 더한다."""
    with gateway.message_budget() as budget:
        try:
            return gateway.complete(system, user, label=label)
        finally:
            record_usage(budget.usage())


def category(request):
    """옛 카테고리 주소. 주제는 홈에서 고른다 (design v6)."""
    return redirect("web:home")


@require_GET
def ping(request):
    return j({"ok": True})


@login_required
@require_POST
def api_consult(request):
    """POST /api/consult

    - summarize=true: 본인 세션(session_id)의 대화를 DB에서 읽어 요약한다.
      (원본은 프런트가 history를 보내지 않아 빈 대화를 요약했다)
    - 그 외: 질문 하나에 답한다. session_id를 주면 본인 세션일 때만 이력을 쓰고 저장한다.
    """
    try:
        data = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return j({"error": "invalid_json"}, status=400)

    sid = data.get("session_id")
    session = (
        ConversationSession.objects.filter(id=sid, user=request.user)
        .select_related("category", "reading")
        .first()
        if sid
        else None
    )
    if sid and not session:
        return j({"error": "not_found", "message": "상담 세션을 찾을 수 없습니다."}, status=404)
    if daily_limit_reached(request.user):
        return j({"error": "daily_limit", "message": "오늘 사용량을 모두 사용했어요."}, status=429)
    if service_cap_reached():
        return j({"error": "service_limit", "message": SERVICE_LIMIT_REPLY}, status=429)

    if data.get("summarize"):
        if not session:
            return j({"error": "session_required"}, status=400)
        rows = list(
            dialog(session.messages.filter(is_deleted=False))
            .order_by("created_at")
            .values("role", "content", "cards")
        )
        if not rows:
            return j({"summary": ""})
        try:
            with gateway.message_budget() as budget:
                try:
                    out = report.build(session.category.label, rows, [r["cards"] for r in rows])
                finally:
                    record_usage(budget.usage())
        except Exception:
            logger.exception("summary: LLM failed")
            return j(LLM_DOWN, status=503)
        # 상담 기록 화면에서 다시 볼 수 있게 저장한다 (F6). 글은 복사·텍스트 저장·메일에 쓴다
        session.report = out.data
        session.summary = out.text
        session.summary_updated_at = timezone.now()
        session.save(update_fields=["report", "summary", "summary_updated_at"])
        return j({"summary": session.summary, "report": session.report, "model": out.model})

    question = (data.get("question") or data.get("message") or "").strip()
    if not question:
        return j({"error": "question_required"}, status=400)
    if len(question) > 2000:
        return j({"error": "too_long"}, status=400)

    history, saju_summary = [], None
    category_key = (data.get("category") or "").upper()
    if session:
        history = list(
            dialog(session.messages.filter(is_deleted=False))
            .order_by("created_at")
            .values("role", "content")[:50]
        )
        saju_summary = session.reading.summary_text
        category_key = session.category.key
        ConversationMessage.objects.create(session=session, role="user", content=question)

    try:
        out = _complete_recorded(
            DEFAULT_SYSTEM,
            build_prompt(hist=history, category=category_key, user_msg=question, saju_summary=saju_summary),
            label="consult/single",
        )
    except Exception:
        logger.exception("api_consult: LLM failed")
        return j(LLM_DOWN, status=503)
    if session:
        ConversationMessage.objects.create(
            session=session, role="assistant", content=out.text, model=out.model[:50]
        )
    return j({"assistant": out.text, "model": out.model})


def consult_result(request):
    """옛 상담 요약 주소. 요약은 상담 기록에서 상담마다 본다 (features.md F3)."""
    return redirect("web:my_sessions")

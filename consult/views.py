"""상담 요약·단발 상담 API와 결과 화면."""

import json
import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.mail import EmailMessage
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_POST

from consult.services.prompts_consult import build_prompt
from core.limits import daily_limit_reached
from core.models import ConversationMessage, ConversationSession
from core.partner import dialog
from core.usage import SERVICE_LIMIT_REPLY, record_usage, service_cap_reached
from llm import gateway

logger = logging.getLogger(__name__)

SUMMARY_PROMPT = "다음 대화 내용을 3~6개의 불릿으로 요약하고, 마지막에 '한 줄 정리:'를 붙여줘.\n\n"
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


@login_required
def category(request):
    return redirect("web:categories")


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
        history = (
            dialog(session.messages.filter(is_deleted=False)).order_by("created_at").values("role", "content")
        )
        convo = "\n".join(f"{m['role']}: {m['content']}" for m in history)
        if not convo:
            return j({"summary": ""})
        try:
            out = _complete_recorded(DEFAULT_SYSTEM, SUMMARY_PROMPT + convo[-12000:], label="consult/summary")
        except Exception:
            logger.exception("summary: LLM failed")
            return j(LLM_DOWN, status=503)
        return j({"summary": out.text, "model": out.model})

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


@login_required
def consult_result(request):
    return render(request, "core/consult_result.html")


@login_required
@require_POST
def send_summary_email(request):
    summary = (request.POST.get("summary") or "").strip()[:5000]
    if not summary:
        messages.error(request, "보낼 요약이 없습니다.")
        return redirect("consult:consult_result")

    user_email = (request.user.email or "").strip()
    if not user_email:
        messages.error(request, "계정에 이메일이 등록되어 있지 않습니다.")
        return redirect("consult:consult_result")

    try:
        EmailMessage("[팔자픽] 상담 요약", summary, to=[user_email]).send()
    except Exception:
        logger.exception("summary email failed")
        messages.error(request, "이메일 전송에 실패했습니다. 잠시 후 다시 시도해 주세요.")
    else:
        messages.success(request, "상담 요약을 이메일로 보냈습니다.")
    return redirect("consult:consult_result")

# consult/views.py — FINAL MERGED
from __future__ import annotations
import json
from typing import List, Dict

from django.http import JsonResponse, HttpResponseBadRequest
from django.views.decorators.http import require_POST, require_GET
from django.contrib.auth.decorators import login_required
from django.utils import timezone
from django.shortcuts import render, redirect
from django.contrib import messages
from django.core.mail import EmailMessage

from core.models import ConversationMessage, ConversationSession, SajuReading
from consult.services.llm_openai import chat_complete
from consult.services.prompts_consult import build_prompt


def j(data, status=200):
    """JSON response (UTF-8, ensure_ascii=False)."""
    return JsonResponse(data, status=status, json_dumps_params={"ensure_ascii": False})


# ── 카테고리 선택 화면(로그인 필요) ──────────────────
@login_required(login_url="/login")
def category(request):
    # 템플릿: consult/templates/consult/category.html
    return render(request, "consult/category.html")


# ── 헬스체크(로그인 불필요) ─────────────────────────
@require_GET
def ping(request):
    return j({"ok": True})


# ── 상담/요약(로그인 필요) ──────────────────────────
@login_required(login_url="/login")
@require_POST
def api_consult(request):
    """
    /consult/api/ (POST)
      - summarize=True  → history 요약을 반환
      - summarize=False → LLM 상담 답변 생성(+세션 연동 시 히스토리/저장)
    Body:
      { "category": "LOVE", "question": "...", "session_id": "uuid",
        "history": [...], "summarize": false }
    """
    try:
        data = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return HttpResponseBadRequest("invalid json")

    # 요약 모드
    if data.get("summarize"):
        history: List[Dict[str, str]] = data.get("history") or []
        convo = "\n".join(f"{m.get('role','user')}: {m.get('content','')}" for m in history)
        prompt_text = (
            "다음 대화 내용을 3~6개의 불릿으로 요약하고, 마지막에 '한 줄 정리:'를 붙여줘.\n\n" + convo
        )
        out = chat_complete(prompt_text)
        if isinstance(out, dict):
            return j({"summary": out.get("content"), "model": out.get("model")})
        return j({"summary": str(out)})

    # 일반 상담 모드
    category = (data.get("category") or "GENERAL").upper()
    question = (data.get("question") or data.get("message") or "").strip()
    sid = data.get("session_id")
    if not question:
        return HttpResponseBadRequest("question required")

    # 세션(Optional): 있으면 히스토리/사주요약 사용 + 메시지 저장
    history: List[Dict[str, str]] = []
    saju_summary = None
    if sid:
        # 히스토리(최대 50개, 오래된 순)
        qs = (
            ConversationMessage.objects
            .filter(session_id=sid, is_deleted=0)
            .order_by("created_at")
            .values("role", "content")[:50]
        )
        history = list(qs)

        # 사주 요약
        sess = ConversationSession.objects.filter(id=sid).only("reading_id").first()
        if sess and sess.reading_id:
            r = SajuReading.objects.filter(id=sess.reading_id).only("summary_text").first()
            saju_summary = getattr(r, "summary_text", None)

        # 유저 메시지 저장
        ConversationMessage.objects.create(
            session_id=sid,
            role="user",
            content=question,
            created_at=timezone.now(),
            is_deleted=False,
        )

    # 프롬프트 구성 & LLM 호출
    prompt_text = build_prompt(
        hist=history, category=category, user_msg=question, saju_summary=saju_summary
    )
    out = chat_complete(prompt_text)
    answer = out["content"] if isinstance(out, dict) else str(out)

    # 세션 있으면 어시스턴트 메시지도 저장
    if sid:
        ConversationMessage.objects.create(
            session_id=sid,
            role="assistant",
            content=answer,
            model=(out.get("model") if isinstance(out, dict) else None),
            created_at=timezone.now(),
            is_deleted=False,
        )

    return j({"assistant": answer, "model": (out.get("model") if isinstance(out, dict) else None)})


# ── 결과 화면(로그인 필요) ──────────────────────────
@login_required(login_url="/login")
def consult_result(request):
    # 템플릿: web/templates/core/consult_result.html
    return render(request, "core/consult_result.html")


# ── 상담 요약 이메일 보내기(로그인 필요) ─────────────
@login_required(login_url="/login")
def send_summary_email(request):
    if request.method != "POST":
        return redirect("consult:consult_result")

    summary = (request.POST.get("summary") or "").strip()
    if not summary:
        messages.error(request, "보낼 요약이 없습니다.")
        return redirect("consult:consult_result")

    user_email = (request.user.email or "").strip()
    if not user_email:
        messages.error(request, "계정에 이메일이 등록되어 있지 않습니다. 프로필에서 이메일을 추가해 주세요.")
        return redirect("consult:consult_result")

    try:
        EmailMessage("[팔자픽] 상담 요약", summary, to=[user_email]).send()
    except Exception as e:
        messages.error(request, f"이메일 전송 실패: {e}")
    else:
        messages.success(request, "상담 요약을 이메일로 보냈습니다.")
    return redirect("consult:consult_result")
"""상담 세션·메시지 JSON API.

보안 정리 (platform.md 2장):
- S1: `@csrf_exempt` 제거. 프런트는 `X-CSRFToken` 헤더를 보낸다.
- 모든 세션 접근에서 현재 사용자가 세션 주인인지 확인한다.
- S7: 디버그 API는 DEBUG일 때만 URL에 등록한다 (paljapick/urls.py).
- S8: 사주가 없을 때 오늘 날짜로 가짜 사주를 만들던 코드를 제거하고 등록 화면으로 안내한다.
"""

import csv
import io
import json
import logging
import uuid

from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.db import connection, transaction
from django.db.models import Q
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from agents.cards import knowledge_cards, saju_basis
from agents.graph import initial_state, run_consult, trace_of

from .categories import normalize_category_key
from .limits import daily_limit_reached, remaining_today
from .markdown import render as render_markdown
from .models import (
    Category,
    ConversationMessage,
    ConversationSession,
    EmailQueue,
    MessageFeedback,
    SajuReading,
)
from .saju import self_reading
from .usage import SERVICE_LIMIT_REPLY, record_usage, service_cap_reached

logger = logging.getLogger(__name__)

FALLBACK_REPLY = "지금은 답변을 생성할 수 없어요. 잠시 후 다시 시도해 주세요."
LIMIT_REPLY = "오늘 보낼 수 있는 메시지를 모두 사용했어요. 내일 다시 이야기해요."


def j(data, status=200):
    return JsonResponse(data, status=status, json_dumps_params={"ensure_ascii": False})


def err(code, message, status=400, **extra):
    return j({"error": code, "message": message, **extra}, status=status)


def _parse_json(request):
    try:
        return json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return None


def _own_session(request, sid, *, open_only=False):
    qs = ConversationSession.objects.filter(id=sid, user=request.user)
    if open_only:
        qs = qs.filter(status="OPEN")
    return qs.select_related("category", "reading").first()


def healthz(request):
    """Railway 헬스체크용. DB 연결까지 확인한다."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return j({"ok": True})


# ── 카테고리 ─────────────────────────────────────────────────────────
@require_GET
def api_categories(request):
    items = list(Category.objects.active().values("id", "key", "label", "ui_meta"))
    return j({"items": items})


# ── 세션 생성 ────────────────────────────────────────────────────────
@login_required
@require_POST
def create_session(request):
    body = _parse_json(request)
    if body is None:
        return err("invalid_json", "요청 형식이 올바르지 않습니다.")

    key = normalize_category_key(body.get("category_key"))
    cat = Category.objects.filter(key=key, is_active=True).first() if key else None
    if not cat:
        return err("invalid_category", "알 수 없는 카테고리입니다.")

    reading = self_reading(request.user)  # 다른 사람 사주로 상담이 열리지 않게 본인 사주만
    if not reading:
        return err("no_reading", "먼저 사주 정보를 등록해 주세요.", status=409, redirect="/reading/new")

    sess = ConversationSession.objects.create(
        id=str(uuid.uuid4()), user=request.user, category=cat, reading=reading
    )
    return j({"session_id": sess.id})


# ── 메시지 조회·전송 ─────────────────────────────────────────────────
@login_required
@require_http_methods(["GET", "POST"])
def messages(request, sid):
    if request.method == "GET":
        session = _own_session(request, sid)
        if not session:
            return err("not_found", "상담 세션을 찾을 수 없습니다.", status=404)
        try:
            limit = min(max(int(request.GET.get("limit", 50)), 1), 200)
        except ValueError:
            limit = 50
        qs = session.messages.filter(is_deleted=False).order_by("created_at")
        since = parse_datetime(request.GET.get("since") or "")
        if since:
            qs = qs.filter(created_at__gt=since)
        rows = qs.values(
            "id", "role", "content", "created_at", "cards", "feedback__rating", "feedback__reason"
        )
        return j({"messages": [_message_json(m) for m in rows[:limit]]})

    body = _parse_json(request)
    if body is None:
        return err("invalid_json", "요청 형식이 올바르지 않습니다.")
    user_text = (body.get("message") or body.get("content") or "").strip()
    if not user_text:
        return err("empty_message", "메시지를 입력해 주세요.")
    if len(user_text) > 2000:
        return err("too_long", "메시지는 2000자 이하로 보내 주세요.")

    session = _own_session(request, sid, open_only=True)
    if not session:
        return err("invalid_session", "종료되었거나 없는 상담 세션입니다.")
    if daily_limit_reached(request.user):
        return err("daily_limit", LIMIT_REPLY, status=429)
    if service_cap_reached():
        return err("service_limit", SERVICE_LIMIT_REPLY, status=429)

    ConversationMessage.objects.create(session=session, role="user", content=user_text)

    history = list(
        session.messages.filter(is_deleted=False)
        .order_by("-created_at")
        .values("role", "content")[: settings.CHAT_HISTORY_LIMIT]
    )[::-1]

    # 멀티 에이전트 그래프 (docs/agents.md). M1 골격 단계라 노드 대부분은 가짜 구현이다.
    state = initial_state(
        session_id=session.id,
        user_id=request.user.id,
        reading_id=session.reading_id,
        session_category=session.category.key,
        user_message=user_text,
        history=history[:-1],  # 방금 저장한 질문은 user_message로 따로 넘긴다
    )
    cards, trace = {}, {}
    try:
        result = run_consult(state)
        ai_text = (result.get("answer") or "").strip() or FALLBACK_REPLY
        model = (result.get("answer_model") or "")[:50]
        route = result.get("route")
        # F4 근거 카드: 사주 근거는 엔진 값, 지식 근거는 답변이 [n]으로 인용한 조각 (번호 그대로)
        cards = {
            "saju": saju_basis(
                result.get("saju"), result.get("luck"), ai_text, route.intent if route else None
            ),
            "knowledge": knowledge_cards(result.get("evidence") or [], ai_text),
            "suggestions": list(result.get("suggestions") or []),
        }
        trace = trace_of(result)
        record_usage(result.get("llm_usage"))
    except Exception as exc:
        logger.exception("consult graph failed")
        ai_text, model = FALLBACK_REPLY, "fallback"
        record_usage(getattr(exc, "llm_usage", None))

    reply = ConversationMessage.objects.create(
        session=session, role="assistant", content=ai_text, model=model, trace=trace, cards=cards
    )
    return j(
        {
            "message_id": reply.id,
            "reply": ai_text,
            "html": render_markdown(ai_text),
            "model": model,
            "saju_basis": cards.get("saju", []),
            "evidence": cards.get("knowledge", []),
            "suggestions": cards.get("suggestions", []),
            "remaining_today": remaining_today(request.user),
        }
    )


def _message_json(m: dict) -> dict:
    """대화 조회 한 줄. 답변에는 렌더링한 HTML·근거 카드·추천 질문·내 피드백을 붙인다."""
    out = {"id": m["id"], "role": m["role"], "content": m["content"], "ts": m["created_at"].isoformat()}
    if m["role"] == "assistant":
        cards = m.get("cards") or {}
        out.update(
            html=render_markdown(m["content"]),
            saju_basis=cards.get("saju", []),
            evidence=cards.get("knowledge", []),
            suggestions=cards.get("suggestions", []),
            feedback=m.get("feedback__rating"),
            feedback_reason=m.get("feedback__reason") or "",
        )
    return out


# ── F9 답변 피드백 ───────────────────────────────────────────────────
@login_required
@require_POST
def message_feedback(request, mid):
    """{"rating": "up" | "down", "reason": "wrong" | "generic" | "uncomfortable" | "other", "comment": "…"}"""
    body = _parse_json(request)
    if body is None:
        return err("invalid_json", "요청 형식이 올바르지 않습니다.")
    rating = {"up": 1, "down": -1}.get(body.get("rating"))
    if rating is None:
        return err("invalid_rating", "rating은 up 또는 down입니다.")
    reason = body.get("reason") or ""
    if reason not in {key for key, _ in MessageFeedback.REASON_CHOICES} | {""}:
        return err("invalid_reason", "알 수 없는 이유입니다.")
    if rating == 1:
        reason = ""
    comment = str(body.get("comment") or "").strip()[:500]

    msg = ConversationMessage.objects.filter(
        id=mid, role="assistant", is_deleted=False, session__user=request.user
    ).first()
    if not msg:
        return err("not_found", "답변을 찾을 수 없습니다.", status=404)
    MessageFeedback.objects.update_or_create(
        message=msg, defaults={"rating": rating, "reason": reason, "comment": comment}
    )
    return j({"ok": True, "rating": body.get("rating")})


# ── 세션 종료 ────────────────────────────────────────────────────────
@login_required
@require_POST
def end_session(request, sid):
    body = _parse_json(request)
    if body is None:
        return err("invalid_json", "요청 형식이 올바르지 않습니다.")

    session = _own_session(request, sid, open_only=True)
    if not session:
        return err("invalid_session", "종료되었거나 없는 상담 세션입니다.")

    opt_in = bool(body.get("email_opt_in")) and bool(request.user.email)
    with transaction.atomic():
        session.status = "ENDED"
        session.ended_at = timezone.now()
        session.email_opt_in = opt_in
        session.save(update_fields=["status", "ended_at", "email_opt_in"])
        if opt_in:
            EmailQueue.objects.create(
                session=session,
                to_email=request.user.email,
                subject="[팔자픽] 상담 요약",
                body="(상담 요약은 M3 이후 생성됩니다)",
            )
    return j({"status": "ENDED", "email_queued": opt_in})


# ── 세션 목록 ────────────────────────────────────────────────────────
@login_required
@require_GET
def list_sessions(request):
    try:
        limit = min(max(int(request.GET.get("limit", 20)), 1), 200)
    except ValueError:
        limit = 20
    status = (request.GET.get("status") or "").upper()
    category = (request.GET.get("category") or "").strip()
    order = "started_at" if (request.GET.get("order") or "").lower() == "asc" else "-started_at"

    qs = ConversationSession.objects.filter(user=request.user).select_related("category")
    if status in ("OPEN", "ENDED"):
        qs = qs.filter(status=status)
    if category:
        qs = qs.filter(Q(category__key__iexact=category) | Q(category__label__icontains=category))
    rows = list(qs.order_by(order)[:limit])

    last_map = {}
    for m in (
        ConversationMessage.objects.filter(session__in=rows, is_deleted=False)
        .order_by("session_id", "-created_at")
        .values("session_id", "role", "content", "created_at")
    ):
        if m["session_id"] in last_map:
            continue
        content = (m["content"] or "").strip()
        last_map[m["session_id"]] = {
            "role": m["role"],
            "content": (content[:60] + "...") if len(content) > 60 else content,
            "created_at": _fmt(m["created_at"]),
        }

    return j(
        {
            "sessions": [
                {
                    "id": r.id,
                    "category_label": r.category.label,
                    "status": r.status,
                    "started_at": _fmt(r.started_at),
                    "ended_at": _fmt(r.ended_at),
                    "last_msg": last_map.get(r.id),
                }
                for r in rows
            ]
        }
    )


def _fmt(dt):
    return timezone.localtime(dt).strftime("%Y-%m-%d %H:%M:%S") if dt else None


# ── 홈 화면 상태 ─────────────────────────────────────────────────────
@login_required
@require_GET
def guard_status(request):
    last_sess = (
        ConversationSession.objects.filter(user=request.user)
        .order_by("-started_at")
        .values_list("id", flat=True)
        .first()
    )
    return j(
        {
            "logged_in": True,
            "has_reading": SajuReading.objects.filter(user=request.user, target_type="SELF").exists(),
            "last_session_id": last_sess,
        }
    )


# ── 상담 기록 내보내기 (본인 세션만) ─────────────────────────────────
@login_required
@require_GET
def session_export(request, sid, fmt):
    if fmt not in ("txt", "csv"):
        return err("invalid_format", "txt 또는 csv만 지원합니다.", status=404)
    session = _own_session(request, sid)
    if not session:
        return err("not_found", "상담 세션을 찾을 수 없습니다.", status=404)
    msgs = list(session.messages.filter(is_deleted=False).order_by("created_at"))

    if fmt == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["created_at", "role", "content"])
        for m in msgs:
            w.writerow([m.created_at.isoformat(), m.role, m.content])
        resp = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
    else:
        lines = [
            f"[상담] {session.category.label}",
            f"시작: {_fmt(session.started_at)}",
            f"종료: {_fmt(session.ended_at) or '-'}",
            "",
        ] + [f"{_fmt(m.created_at)} [{m.role}] {m.content}" for m in msgs]
        resp = HttpResponse("\n".join(lines), content_type="text/plain; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="paljapick_{session.id}.{fmt}"'
    return resp


# ── 디버그 (DEBUG일 때만 URL 등록, 스태프 전용) ──────────────────────
@staff_member_required
def debug_overview(request):
    db = connection.settings_dict
    return j(
        {
            "now": timezone.now().isoformat(),
            "db": {"ENGINE": db.get("ENGINE"), "NAME": str(db.get("NAME"))},
            "counts": {
                "categories": Category.objects.count(),
                "sessions": ConversationSession.objects.count(),
                "messages": ConversationMessage.objects.count(),
            },
        }
    )

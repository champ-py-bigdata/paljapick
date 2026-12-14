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

from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.db import connection, transaction
from django.db.models import Q
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from agents import memory_writer
from agents.graph import run_consult

from . import eval_candidates
from .accounts import verified_email
from .categories import normalize_category_key
from .markdown import render as render_markdown
from .models import (
    Category,
    ConversationMessage,
    ConversationSession,
    EmailQueue,
    MessageFeedback,
    SajuReading,
)
from .partner import DIALOG_ROLES, PartnerError, display_name, set_partner
from .saju import self_reading
from .turn import TurnError, finish_turn, read_message, start_turn

logger = logging.getLogger(__name__)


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
    memory_writer.on_new_session(request.user.id, sess.id)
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

    try:
        text = read_message(_parse_json(request))
        session, state = start_turn(request.user, sid, text, streaming=False)
    except TurnError as e:
        return err(e.code, e.message, status=e.status, **e.extra)
    try:
        result, error = run_consult(state), None
    except Exception as exc:
        logger.exception("consult graph failed")
        result, error = None, exc
    _, payload = finish_turn(session, request.user, result, error)
    return j(payload)


def _message_json(m: dict) -> dict:
    """대화 조회 한 줄. 답변에는 렌더링한 HTML·근거 카드·추천 질문·내 피드백을 붙인다.
    안내 메시지(F8 함께 볼 사람 불러오기·빼기)에는 두 명식 카드(`pair`)를 붙인다."""
    out = {"id": m["id"], "role": m["role"], "content": m["content"], "ts": m["created_at"].isoformat()}
    if m["role"] == "system":
        cards = m.get("cards") or {}
        out.update(partner=cards.get("partner"), pair=cards.get("pair"))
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


# ── F8 함께 볼 사람 ──────────────────────────────────────────────────
@login_required
@require_POST
def session_partner(request, sid):
    """상담에 함께 볼 사람을 불러오거나(`{"reading_id": n}`) 뺀다(`{"reading_id": null}`).

    응답: 지금 함께 보는 사람(`partner`, 없으면 null)과 대화에 남긴 안내 메시지(`message`, 바뀐 게 없으면 null).
    """
    body = _parse_json(request)
    if body is None or "reading_id" not in body:
        return err("invalid_json", "요청 형식이 올바르지 않습니다.")
    raw = body.get("reading_id")
    if raw is not None and (isinstance(raw, bool) or not isinstance(raw, int)):
        return err("invalid_partner", "불러올 수 없는 사람이에요.", status=404)
    session = _own_session(request, sid)
    if not session:
        return err("not_found", "상담 세션을 찾을 수 없습니다.", status=404)
    try:
        note = set_partner(session, raw)
    except PartnerError as e:
        return err(e.code, e.message, status=e.status)
    partner = session.partner_reading
    message = None
    if note is not None:
        message = _message_json(
            {
                "id": note.id,
                "role": note.role,
                "content": note.content,
                "created_at": note.created_at,
                "cards": note.cards,
            }
        )
    return j(
        {
            "partner": {"id": partner.id, "name": display_name(partner)} if partner else None,
            "message": message,
        }
    )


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
    if rating == -1:  # 👎 답변은 평가셋 후보로 (나중에 👍로 바꿔도 후보는 남긴다: 운영자가 검토해 정리)
        eval_candidates.add(msg, ["feedback"])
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

    # 상담 요약 메일은 인증한 이메일로만 보낸다 (platform.md 3장 "이메일 인증")
    wants_email = bool(body.get("email_opt_in"))
    to_email = verified_email(request.user) if wants_email else None
    opt_in = bool(to_email)
    with transaction.atomic():
        session.status = "ENDED"
        session.ended_at = timezone.now()
        session.email_opt_in = opt_in
        session.save(update_fields=["status", "ended_at", "email_opt_in"])
        if opt_in:
            EmailQueue.objects.create(
                session=session,
                to_email=to_email,
                subject="[팔자픽] 상담 요약",
                body="(상담 요약은 M3 이후 생성됩니다)",
            )
        memory_writer.on_session_end(session)  # 응답 뒤(커밋 뒤) 작업 스레드에서 기억을 만든다 (F5)
    data = {"status": "ENDED", "email_queued": opt_in}
    if wants_email and not opt_in:
        data["email_unverified"] = True  # 내 정보에서 이메일을 확인하면 받을 수 있다
    return j(data)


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
        ConversationMessage.objects.filter(session__in=rows, is_deleted=False, role__in=DIALOG_ROLES)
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

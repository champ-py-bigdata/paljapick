# core/views.py
import json
import uuid
import csv
import io

from django.http import JsonResponse, HttpResponseBadRequest, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django.contrib.admin.views.decorators import staff_member_required
from django.utils import timezone
from django.db import transaction, connection
from django.contrib.auth.decorators import login_required
from django.conf import settings
from django.db.models import Q

from .models import (
    Category, SajuReading, ConversationSession,
    ConversationMessage, EmailQueue
)
from .llm import chat  # LLM call wrapper (replace with your own implementation if needed)

# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------

# Category alias map (incoming keys -> canonical keys)
KEY_MAP = {
    "CAREER": "STUDY",
    "SELF": "PERSONALITY",
    "MIND": "EMOTION",
    "DECIDE": "DECISION",
}

def j(data, status=200):
    """JSON response with ensure_ascii=False."""
    return JsonResponse(data, status=status, json_dumps_params={"ensure_ascii": False})

def _now():
    return timezone.now()

# ----------------------------------------------------------------------
# 1) Categories
# ----------------------------------------------------------------------

@login_required(login_url="/login")
def list_categories(request):
    rows = Category.objects.filter(is_active=True).order_by("sort_order")
    data = []
    for c in rows:
        meta = c.ui_meta or {}
        data.append({
            "key": c.key,
            "label": c.label,
            "color": meta.get("color"),
            "icon": meta.get("icon"),
            "tags": meta.get("tags", []),
        })
    return j({"categories": data})

# ----------------------------------------------------------------------
# 2) Create session
# ----------------------------------------------------------------------

@csrf_exempt  # If you call this from static HTML, keep exempt; otherwise use CSRF token.
@login_required(login_url="/login")
def create_session(request):
    if request.method != "POST":
        return HttpResponseBadRequest("POST only")

    try:
        body = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return HttpResponseBadRequest("invalid json")

    key = (body.get("category_key") or "").upper().strip()
    if not key:
        return HttpResponseBadRequest("category_key required")
    key = KEY_MAP.get(key, key)  # alias -> canonical

    cat = Category.objects.filter(key=key, is_active=True).first()
    if not cat:
        return HttpResponseBadRequest("invalid category_key")

    # Find latest SELF reading; if none, create a demo reading (for demo only)
    reading = (SajuReading.objects
               .filter(user_id=request.user.id)
               .order_by("-created_at")
               .first())
    if not reading:
        reading = SajuReading.objects.create(
            user_id=request.user.id,
            target_type="SELF",
            calendar_type="SOLAR",
            birth_date_input=_now().date(),
            summary_text="(demo) default saju result",
            created_at=_now(),
        )

    sid = str(uuid.uuid4())
    with transaction.atomic():
        ConversationSession.objects.create(
            id=sid,
            user_id=request.user.id,
            category_id=cat.id,
            reading_id=reading.id,
            status="OPEN",
            started_at=_now(),
            created_at=_now(),
        )
    return j({"session_id": sid})

# ----------------------------------------------------------------------
# 3) Messages: GET (history) / POST (send)
# ----------------------------------------------------------------------

@csrf_exempt
@login_required(login_url="/login")
def messages(request, sid):
    if request.method == "GET":
        qs = (ConversationMessage.objects
              .filter(session_id=sid, is_deleted=0)
              .order_by("created_at")
              .values("role", "content", "created_at"))
        return j({"messages": [
            {"role": m["role"], "content": m["content"], "ts": m["created_at"].isoformat()}
            for m in qs
        ]})

    if request.method == "POST":
        try:
            body = json.loads(request.body or "{}")
        except json.JSONDecodeError:
            return HttpResponseBadRequest("invalid json")

        user_text = (body.get("message") or body.get("content") or "").strip()
        if not user_text:
            return HttpResponseBadRequest("empty message")

        session = (ConversationSession.objects
                   .filter(id=sid, user_id=request.user.id, status="OPEN")
                   .first())
        if not session:
            return HttpResponseBadRequest("invalid or closed session")

        # Resolve category label/key (ForeignKey not used)
        cat_label = "General"
        cat_key = None
        if session.category_id:
            cat = Category.objects.filter(id=session.category_id).only("label", "key").first()
            if cat:
                cat_label = cat.label or "General"
                cat_key = cat.key

        # Save user message
        ConversationMessage.objects.create(
            session_id=sid, role="user", content=user_text, created_at=_now()
        )

        # Recent history (limit)
        HIST_LIMIT = int(getattr(settings, "CHAT_HISTORY_LIMIT", 20))
        history_qs = (
            ConversationMessage.objects
            .filter(session_id=sid, is_deleted=0)
            .order_by("-created_at")
            .values("role", "content")[:HIST_LIMIT]
        )
        history = list(history_qs)[::-1]  # oldest -> newest

        # Load DB template + model hint (if exists)
        from .services.prompts import get_system_and_model
        system_msgs, model_hint, has_tpl = get_system_and_model(
            category_key=cat_key,
            fallback_label=cat_label
        )

        # Final prompt = system + history
        prompt = system_msgs + history

        # Key rule:
        # - If a DB template exists, use ONLY the template tone (category_key=None).
        # - If not, use the default category tone (category_key=cat_key).
        ai_text = chat(
            prompt,
            category_key=(None if has_tpl else cat_key),
            model=model_hint
        )

        # Save assistant message
        ConversationMessage.objects.create(
            session_id=sid, role="assistant", content=ai_text, created_at=_now()
        )
        return j({"reply": ai_text})

    return HttpResponseBadRequest("GET/POST only")

# ----------------------------------------------------------------------
# 4) End session (and optional email queue)
# ----------------------------------------------------------------------

@csrf_exempt
@login_required(login_url="/login")
def end_session(request, sid):
    if request.method != "POST":
        return HttpResponseBadRequest("POST only")

    try:
        body = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return HttpResponseBadRequest("invalid json")

    opt_in = bool(body.get("email_opt_in"))
    session = (ConversationSession.objects
               .filter(id=sid, user_id=request.user.id, status="OPEN")
               .first())
    if not session:
        return HttpResponseBadRequest("invalid or closed session")

    with transaction.atomic():
        session.status = "ENDED"
        session.ended_at = _now()
        session.email_opt_in = opt_in
        session.save(update_fields=["status", "ended_at", "email_opt_in"])

        if opt_in:
            to_addr = request.user.email or "demo@example.com"
            EmailQueue.objects.create(
                session_id=sid,
                to_email=to_addr,
                subject="Paljapick counseling summary",
                body="(demo) counseling summary body",
                status="QUEUED",
                created_at=_now(),
                updated_at=_now(),
            )

    return j({"status": "ENDED", "email_queued": opt_in})

# ----------------------------------------------------------------------
# 5) List sessions (for current user)
#    Example: /api/sessions?status=OPEN&order=asc&limit=50&pretty=1
# ----------------------------------------------------------------------

@login_required(login_url="/login")
def list_sessions(request):
    # query params
    limit = min(max(int(request.GET.get("limit", 20)), 1), 200)
    status = (request.GET.get("status") or "").upper()      # "OPEN" | "ENDED"
    category = (request.GET.get("category") or "").strip()  # key or label (partial)
    order = (request.GET.get("order") or "desc").lower()    # "asc" | "desc"
    pretty = request.GET.get("pretty") == "1"
    tz = timezone.get_current_timezone()

    # base queryset
    qs = ConversationSession.objects.filter(user_id=request.user.id)
    if status in ("OPEN", "ENDED"):
        qs = qs.filter(status=status)
    if category:
        cat = (Category.objects
               .filter(Q(key__iexact=category) | Q(label__icontains=category))
               .only("id").first())
        qs = qs.filter(category_id=cat.id) if cat else qs.none()

    qs = qs.order_by("started_at" if order == "asc" else "-started_at")[:limit]
    rows = list(qs)

    # category label map
    cat_ids = [r.category_id for r in rows if r.category_id]
    cat_map = {c.id: c.label for c in Category.objects.filter(id__in=cat_ids)}

    # last message snippet per session
    sid_list = [r.id for r in rows]
    last_map = {}
    if sid_list:
        msgs = (ConversationMessage.objects
                .filter(session_id__in=sid_list, is_deleted=0)
                .order_by("session_id", "-created_at")
                .values("session_id", "role", "content", "created_at"))
        seen = set()
        for m in msgs:
            sid0 = m["session_id"]
            if sid0 in seen:
                continue
            seen.add(sid0)
            content = (m["content"] or "").strip()
            snippet = (content[:60] + "...") if len(content) > 60 else content
            last_map[sid0] = {
                "role": m["role"],
                "content": snippet,
                "created_at": timezone.localtime(m["created_at"], tz).strftime("%Y-%m-%d %H:%M:%S"),
            }

    def fmt(dt):
        return timezone.localtime(dt, tz).strftime("%Y-%m-%d %H:%M:%S") if dt else None

    data = [{
        "id": r.id,
        "category_label": cat_map.get(r.category_id, "General"),
        "status": r.status,
        "started_at": fmt(r.started_at),
        "ended_at": fmt(r.ended_at),
        "last_msg": last_map.get(r.id),   # {'role','content','created_at'}
    } for r in rows]

    if pretty:
        return JsonResponse({"sessions": data},
                            json_dumps_params={"ensure_ascii": False, "indent": 2})
    return j({"sessions": data})

# ----------------------------------------------------------------------
# 6) Guard (home center button) & demo reading creator
# ----------------------------------------------------------------------

@login_required(login_url="/login")
def guard_status(request):
    """
    Return:
      - logged_in: True
      - has_reading: whether user has at least 1 SajuReading
      - last_session_id: most recent session id if any
    """
    has_reading = SajuReading.objects.filter(user_id=request.user.id).exists()
    last_sess = (ConversationSession.objects
                 .filter(user_id=request.user.id)
                 .order_by("-started_at")
                 .values_list("id", flat=True)
                 .first())
    return j({
        "logged_in": True,
        "has_reading": bool(has_reading),
        "last_session_id": last_sess
    })

@csrf_exempt
@require_POST
@login_required(login_url="/login")
def reading_create_demo(request):
    """
    Create a demo reading (for quick trial).
    Replace with real input/calculation later.
    """
    SajuReading.objects.create(
        user_id=request.user.id,
        target_type="SELF",
        calendar_type="SOLAR",
        birth_date_input=_now().date(),
        summary_text="(demo) default saju result",
        created_at=_now(),
    )
    return j({"ok": True})

# ----------------------------------------------------------------------
# 7) Debug & dumps (staff only)
# ----------------------------------------------------------------------

@staff_member_required(login_url="/login")
def debug_db(request):
    info = connection.settings_dict
    return JsonResponse({
        "ENGINE": info.get("ENGINE"),
        "NAME": info.get("NAME"),
        "USER": info.get("USER"),
        "HOST": info.get("HOST"),
        "PORT": info.get("PORT"),
        "CHAT_HISTORY_LIMIT": getattr(settings, "CHAT_HISTORY_LIMIT", None),
    })

def _load_session_bundle(sid: str):
    sess = ConversationSession.objects.filter(id=sid).first()
    if not sess:
        return None, None, []
    cat = Category.objects.filter(id=sess.category_id).only("key", "label").first() if sess.category_id else None
    msgs = list(
        ConversationMessage.objects
        .filter(session_id=sid, is_deleted=0)
        .order_by("created_at")
        .values("role", "content", "created_at")
    )
    return sess, cat, msgs

@staff_member_required(login_url="/login")
def session_dump_json(request, sid: str):
    sess, cat, msgs = _load_session_bundle(sid)
    if not sess:
        return HttpResponseBadRequest("invalid session id")

    def iso(dt): return dt.isoformat() if dt else None
    payload = {
        "session": {
            "id": sess.id,
            "user_id": sess.user_id,
            "status": sess.status,
            "category": {
                "id": sess.category_id,
                "key": getattr(cat, "key", None),
                "label": getattr(cat, "label", None),
            },
            "started_at": iso(sess.started_at),
            "ended_at": iso(sess.ended_at),
            "created_at": iso(sess.created_at),
        },
        "messages": [
            {"role": m["role"], "content": m["content"], "created_at": m["created_at"].isoformat()}
            for m in msgs
        ],
    }
    return JsonResponse(payload, json_dumps_params={"ensure_ascii": False})

@staff_member_required(login_url="/login")
def session_dump_txt(request, sid: str):
    sess, cat, msgs = _load_session_bundle(sid)
    if not sess:
        return HttpResponseBadRequest("invalid session id")

    tz = timezone.get_current_timezone()
    def fmt(dt): return timezone.localtime(dt, tz).strftime("%Y-%m-%d %H:%M:%S") if dt else "-"

    lines = [
        f"[Session] {sess.id}",
        f"User: {sess.user_id}",
        f"Category: {getattr(cat, 'label', 'General')} ({getattr(cat, 'key', '-')})",
        f"Status: {sess.status}",
        f"Started: {fmt(sess.started_at)}",
        f"Ended:   {fmt(sess.ended_at)}",
        "",
    ]
    for m in msgs:
        lines.append(f"{fmt(m['created_at'])} [{m['role']}] {m['content']}")

    resp = HttpResponse("\n".join(lines), content_type="text/plain; charset=utf-8")
    if request.GET.get("download") == "1":
        resp["Content-Disposition"] = f'attachment; filename=\"transcript_{sess.id}.txt\"'
    return resp

@staff_member_required(login_url="/login")
def session_dump_csv(request, sid: str):
    sess, cat, msgs = _load_session_bundle(sid)
    if not sess:
        return HttpResponseBadRequest("invalid session id")

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["created_at", "role", "content"])
    for m in msgs:
        w.writerow([m["created_at"].isoformat(), m["role"], m["content"]])

    resp = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename=\"transcript_{sess.id}.csv\"'
    return resp

@staff_member_required(login_url="/login")
def debug_overview(request):
    now = timezone.now().isoformat()
    return JsonResponse({
        "now": now,
        "db": {
            "ENGINE": connection.settings_dict.get("ENGINE"),
            "NAME": connection.settings_dict.get("NAME"),
            "HOST": connection.settings_dict.get("HOST"),
            "PORT": connection.settings_dict.get("PORT"),
        },
        "app": {
            "CHAT_HISTORY_LIMIT": getattr(settings, "CHAT_HISTORY_LIMIT", None),
        },
        "counts": {
            "categories": Category.objects.count(),
            "sessions": ConversationSession.objects.count(),
            "messages": ConversationMessage.objects.count(),
        }
    }, json_dumps_params={"ensure_ascii": False, "indent": 2})
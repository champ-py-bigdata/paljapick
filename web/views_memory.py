"""F5 "AI가 기억하는 내용" 화면 (features.md F5).

- 메모리 켜기·끄기 (기본 꺼짐. 켤 때 무엇을 기억하는지 한 줄로 안내)
- 항목별 삭제, 전체 삭제: 행을 바로 지운다 → 다음 상담 검색에서 즉시 빠진다
- 사주에 기댄 기억 중 지금 일간과 다른 일간 때 만든 것은 "이전 기준" 표시 (상담에는 쓰지 않는다)
"""

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_POST

from agents.cards import stem_label
from core import memory
from core.models import ConversationSession, UserMemory
from core.saju import self_reading


def current_day_master(user) -> str | None:
    reading = self_reading(user)
    return (reading.raw_result or {}).get("day_master") if reading else None


@login_required
@require_GET
def memory_page(request):
    day_master = current_day_master(request.user)
    items = []
    for m in UserMemory.objects.filter(user=request.user).select_related("session__category"):
        stale = m.saju_dependent and m.day_master != day_master
        items.append(
            {
                "id": m.id,
                "text": m.text,
                "kind": m.get_kind_display(),
                "created_at": m.created_at,
                "category": m.session.category.label if m.session_id and m.session else "",
                "stale": stale,
                "stale_from": stem_label(m.day_master) if stale and m.day_master else "",
            }
        )
    pending = ConversationSession.objects.filter(
        user=request.user, memory_status__in=("pending", "running")
    ).exists()
    return render(
        request,
        "core/memory.html",
        {
            "enabled": memory.is_enabled(request.user.id),
            "items": items,
            "stale_count": sum(1 for i in items if i["stale"]),
            "pending": pending,
            "retention_days": settings.MEMORY_RETENTION_DAYS,
            "day_master": stem_label(day_master) if day_master else "",
        },
    )


@login_required
@require_POST
def memory_toggle(request):
    enabled = request.POST.get("enabled") == "1"
    memory.set_enabled(request.user, enabled)
    if enabled:
        messages.success(request, "메모리를 켰어요. 지금부터 나누는 상담을 기억해요.")
    else:
        messages.success(request, "메모리를 껐어요. 새로 기억하지 않고, 남은 기억도 상담에 쓰지 않아요.")
    return redirect("web:memory")


@login_required
@require_POST
def memory_delete(request, mid: int):
    deleted, _ = UserMemory.objects.filter(id=mid, user=request.user).delete()
    if not deleted:
        raise Http404
    messages.success(request, "기억 하나를 지웠어요.")
    return redirect("web:memory")


@login_required
@require_POST
def memory_clear(request):
    deleted, _ = UserMemory.objects.filter(user=request.user).delete()
    messages.success(request, f"기억 {deleted}개를 모두 지웠어요." if deleted else "지울 기억이 없어요.")
    return redirect("web:memory")

from django.contrib import admin
from django.utils import timezone

from .models import (
    Category,
    ConversationMessage,
    ConversationSession,
    DailyLlmUsage,
    EmailQueue,
    EvalCandidate,
    MessageFeedback,
    SajuReading,
)


class ConversationMessageInline(admin.TabularInline):
    """세션 상세에서 메시지를 읽기 전용으로 함께 본다."""

    model = ConversationMessage
    fields = ("role", "content", "created_at", "is_deleted")
    readonly_fields = fields
    extra = 0
    can_delete = False
    ordering = ("created_at",)

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("id", "key", "label", "is_active", "sort_order")
    list_filter = ("is_active",)
    search_fields = ("key", "label")
    ordering = ("sort_order",)


@admin.register(SajuReading)
class SajuReadingAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "target_type", "calendar_type", "created_at", "model_version")
    list_filter = ("calendar_type", "target_type")
    search_fields = ("user__username",)
    ordering = ("-created_at",)
    raw_id_fields = ("user",)


@admin.register(ConversationSession)
class ConversationSessionAdmin(admin.ModelAdmin):
    list_display = ("id", "category", "status", "started_local", "ended_local", "last_msg_short")
    list_filter = ("status", "category")
    search_fields = ("id", "user__username")
    ordering = ("-started_at",)
    date_hierarchy = "started_at"
    list_per_page = 50
    list_select_related = ("category",)
    raw_id_fields = ("user", "reading")
    inlines = [ConversationMessageInline]

    @admin.display(description="Started")
    def started_local(self, obj):
        return timezone.localtime(obj.started_at).strftime("%Y-%m-%d %H:%M") if obj.started_at else "-"

    @admin.display(description="Ended")
    def ended_local(self, obj):
        return timezone.localtime(obj.ended_at).strftime("%Y-%m-%d %H:%M") if obj.ended_at else "-"

    @admin.display(description="Last message")
    def last_msg_short(self, obj):
        m = (
            obj.messages.filter(is_deleted=False, role__in=("user", "assistant"))
            .order_by("-created_at")
            .values("content")
            .first()
        )
        if not m:
            return ""
        text = m["content"] or ""
        return (text[:30] + "…") if len(text) > 30 else text


@admin.register(ConversationMessage)
class ConversationMessageAdmin(admin.ModelAdmin):
    list_display = ("id", "session_id", "role", "created_at", "is_deleted")
    list_filter = ("role", "is_deleted")
    search_fields = ("session__id", "content")
    readonly_fields = ("created_at", "trace")
    ordering = ("-created_at",)
    raw_id_fields = ("session",)


@admin.register(MessageFeedback)
class MessageFeedbackAdmin(admin.ModelAdmin):
    """F9: 👎 사례를 보고 평가셋 후보로 옮긴다. 답변의 실행 기록(trace)은 메시지 화면에서 본다."""

    list_display = ("id", "message_id", "rating", "reason", "comment", "created_at")
    list_filter = ("rating", "reason")
    search_fields = ("comment", "message__content")
    ordering = ("-created_at",)
    raw_id_fields = ("message",)


@admin.register(EmailQueue)
class EmailQueueAdmin(admin.ModelAdmin):
    list_display = ("id", "session_id", "to_email", "status", "send_at", "attempt_count", "updated_at")
    list_filter = ("status",)
    search_fields = ("to_email", "session__id")
    ordering = ("-updated_at",)
    raw_id_fields = ("session",)


@admin.register(DailyLlmUsage)
class DailyLlmUsageAdmin(admin.ModelAdmin):
    """서비스 하루 LLM 사용량 (읽기 전용). 자세한 메시지당 비용은 `manage.py llm_usage`."""

    list_display = ("day", "requests", "calls", "input_tokens", "output_tokens", "cost_usd")
    ordering = ("-day",)
    readonly_fields = list_display + ("updated_at",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(EvalCandidate)
class EvalCandidateAdmin(admin.ModelAdmin):
    """평가셋 후보 (agents.md 3장 ⑤). 질문·답변·판정을 보고 `evals/` 시나리오로 옮길지 정한다.

    사용자 사주를 그대로 옮기지 않는다: 같은 유형의 질문을 예시 사주(evals/scenarios.yaml)로 다시 쓴다.
    """

    list_display = ("id", "message_id", "source_labels", "status", "tone", "created_at")
    list_filter = ("status",)
    search_fields = ("message__content", "note")
    ordering = ("-created_at",)
    raw_id_fields = ("message",)
    readonly_fields = (
        "message",
        "sources",
        "question",
        "answer",
        "judge",
        "fixes",
        "created_at",
        "updated_at",
    )
    fields = (
        "status",
        "note",
        "sources",
        "question",
        "answer",
        "judge",
        "fixes",
        "message",
        "created_at",
        "updated_at",
    )

    @admin.display(description="이유")
    def source_labels(self, obj):
        return ", ".join(EvalCandidate.SOURCE_LABELS.get(s, s) for s in obj.sources)

    @admin.display(description="톤")
    def tone(self, obj):
        return ((obj.message.trace or {}).get("judge") or {}).get("tone_score", "")

    @admin.display(description="질문")
    def question(self, obj):
        m = obj.message
        return (
            m.session.messages.filter(role="user", id__lt=m.id)
            .order_by("-id")
            .values_list("content", flat=True)
            .first()
            or ""
        )

    @admin.display(description="답변")
    def answer(self, obj):
        return obj.message.content

    @admin.display(description="LLM 판정")
    def judge(self, obj):
        return (obj.message.trace or {}).get("judge") or "-"

    @admin.display(description="규칙 교정·재작성")
    def fixes(self, obj):
        trace = obj.message.trace or {}
        return {
            "rewrites": trace.get("rewrites", 0),
            "verdict": trace.get("verdict_reasons"),
            "fixes": trace.get("fixes"),
        }

    def has_add_permission(self, request):
        return False

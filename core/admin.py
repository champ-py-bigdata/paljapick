from django.contrib import admin
from django.utils import timezone

from .models import (
    Category,
    ConversationMessage,
    ConversationSession,
    DailyLlmUsage,
    EmailQueue,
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
        m = obj.messages.filter(is_deleted=False).order_by("-created_at").values("content").first()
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

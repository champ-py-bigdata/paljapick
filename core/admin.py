# core/admin.py
from django.contrib import admin
from django.utils import timezone

from .models import (
    Category, SajuReading, ConversationSession, ConversationMessage, EmailQueue
)
from .models_extra import (
    UserProfile, PromptTemplate, ConversationMessageInlineModel  # managed=False + 인라인용 프록시
)

# ─────────────────────────────────────────────────────────────
# 인라인: 세션 상세에서 메시지 같이 보기(가짜 FK 모델 사용)
# ─────────────────────────────────────────────────────────────
class ConversationMessageInline(admin.TabularInline):
    model = ConversationMessageInlineModel   # FK 없는 테이블용 프록시 모델
    fk_name = "session"                      # models_extra.ConversationMessageInlineModel 의 필드명
    fields = ("role", "content", "created_at", "is_deleted")
    readonly_fields = ("role", "content", "created_at", "is_deleted")
    extra = 0
    can_delete = False
    ordering = ("created_at",)

    # 읽기 전용 인라인
    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

# ─────────────────────────────────────────────────────────────
# Category
# ─────────────────────────────────────────────────────────────
@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("id", "key", "label", "is_active", "sort_order")
    list_filter = ("is_active",)
    search_fields = ("key", "label")
    ordering = ("sort_order",)

# ─────────────────────────────────────────────────────────────
# SajuReading
# ─────────────────────────────────────────────────────────────
@admin.register(SajuReading)
class SajuReadingAdmin(admin.ModelAdmin):
    list_display = ("id", "user_id", "calendar_type", "created_at", "model_version")
    list_filter = ("calendar_type",)
    search_fields = ("user_id",)
    ordering = ("-created_at",)

# ─────────────────────────────────────────────────────────────
# ConversationSession (리스트 화면 업그레이드 + 메시지 인라인)
# ─────────────────────────────────────────────────────────────
@admin.register(ConversationSession)
class ConversationSessionAdmin(admin.ModelAdmin):
    list_display = (
        "id", "category_label", "status",
        "started_local", "ended_local", "last_msg_short",
    )
    list_filter = ("status",)                    # 필요시 "category_id"도 추가 가능
    search_fields = ("id", "user_id")
    ordering = ("-started_at",)                  # 최신순
    date_hierarchy = "started_at"                # 상단 날짜 네비게이션
    list_per_page = 50
    inlines = [ConversationMessageInline]        # 상세에서 메시지 인라인 표시

    def category_label(self, obj):
        cat = Category.objects.filter(id=obj.category_id).only("label").first()
        return cat.label if cat else "일반"
    category_label.short_description = "Category"

    def started_local(self, obj):
        return timezone.localtime(obj.started_at).strftime("%Y-%m-%d %H:%M") if obj.started_at else "-"
    started_local.short_description = "Started"

    def ended_local(self, obj):
        return timezone.localtime(obj.ended_at).strftime("%Y-%m-%d %H:%M") if obj.ended_at else "-"
    ended_local.short_description = "Ended"

    def last_msg_short(self, obj):
        m = (ConversationMessage.objects
             .filter(session_id=obj.id, is_deleted=0)
             .order_by("-created_at")
             .values("content").first())
        if not m:
            return ""
        text = m["content"] or ""
        return (text[:30] + "…") if len(text) > 30 else text
    last_msg_short.short_description = "Last message"

# ─────────────────────────────────────────────────────────────
# ConversationMessage
# ─────────────────────────────────────────────────────────────
@admin.register(ConversationMessage)
class ConversationMessageAdmin(admin.ModelAdmin):
    list_display = ("id", "session_id", "role", "created_at", "is_deleted")
    list_filter = ("role", "is_deleted")
    search_fields = ("session_id", "content")
    readonly_fields = ("created_at",)
    ordering = ("-created_at",)

# ─────────────────────────────────────────────────────────────
# EmailQueue
# ─────────────────────────────────────────────────────────────
@admin.register(EmailQueue)
class EmailQueueAdmin(admin.ModelAdmin):
    list_display = ("id", "session_id", "to_email", "status", "send_at", "attempt_count", "updated_at")
    list_filter = ("status",)
    search_fields = ("to_email", "session_id")
    ordering = ("-updated_at",)

# ─────────────────────────────────────────────────────────────
# UserProfile (managed=False)
# ─────────────────────────────────────────────────────────────
@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("id", "user_id", "name", "gender", "calendar_type",
                    "birth_date_input", "birth_time_unknown", "created_at", "updated_at", "is_deleted")
    list_filter = ("gender", "calendar_type", "birth_time_unknown", "is_deleted")
    search_fields = ("user_id", "name")
    ordering = ("-updated_at",)

# ─────────────────────────────────────────────────────────────
# PromptTemplate (managed=False)
# ─────────────────────────────────────────────────────────────
@admin.register(PromptTemplate)
class PromptTemplateAdmin(admin.ModelAdmin):
    list_display = ("id", "category_id", "name", "is_active", "model_hint", "updated_at")
    list_filter = ("is_active", "category_id", "model_hint")
    search_fields = ("name",)
    readonly_fields = ("created_at", "updated_at")
    ordering = ("name",)
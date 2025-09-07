from django.contrib import admin
from .models import SajuProfile, SajuConsultation, SajuElement, SajuLuck

@admin.register(SajuProfile)
class SajuProfileAdmin(admin.ModelAdmin):
    list_display = ['name', 'birth_datetime', 'calendar_type', 'gender', 'birthplace', 'created_at', 'is_active']
    list_filter = ['calendar_type', 'gender', 'is_active', 'created_at']
    search_fields = ['name', 'birthplace']
    readonly_fields = ['created_at', 'updated_at']
    date_hierarchy = 'created_at'
    
    fieldsets = (
        ('기본 정보', {
            'fields': ('user', 'name', 'birth_datetime', 'calendar_type', 'gender', 'birthplace')
        }),
        ('사주 데이터', {
            'fields': ('saju_data',)
        }),
        ('메타 정보', {
            'fields': ('is_active', 'created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )

@admin.register(SajuConsultation)
class SajuConsultationAdmin(admin.ModelAdmin):
    list_display = ['profile', 'category', 'question', 'created_at']
    list_filter = ['category', 'created_at']
    search_fields = ['profile__name', 'question', 'answer']
    readonly_fields = ['created_at']
    date_hierarchy = 'created_at'
    
    fieldsets = (
        ('상담 정보', {
            'fields': ('profile', 'category', 'question', 'answer')
        }),
        ('메타 정보', {
            'fields': ('created_at',),
            'classes': ('collapse',)
        }),
    )

@admin.register(SajuElement)
class SajuElementAdmin(admin.ModelAdmin):
    list_display = ['profile', 'element_type', 'gan', 'ji', 'gan_element', 'ji_element', 'hidden_gan']
    list_filter = ['element_type', 'gan_element', 'ji_element']
    search_fields = ['profile__name']
    
    fieldsets = (
        ('오행 정보', {
            'fields': ('profile', 'element_type', 'gan', 'ji', 'gan_element', 'ji_element', 'hidden_gan')
        }),
    )

@admin.register(SajuLuck)
class SajuLuckAdmin(admin.ModelAdmin):
    list_display = ['profile', 'year', 'month', 'luck_type', 'created_at']
    list_filter = ['luck_type', 'year', 'month']
    search_fields = ['profile__name']
    readonly_fields = ['created_at']
    
    fieldsets = (
        ('운세 정보', {
            'fields': ('profile', 'year', 'month', 'luck_type', 'luck_data')
        }),
        ('메타 정보', {
            'fields': ('created_at',),
            'classes': ('collapse',)
        }),
    )

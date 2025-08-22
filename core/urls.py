# core/urls.py
from django.urls import path
from .views import (
    list_categories, create_session, messages, end_session,
    debug_db, session_dump_json, session_dump_txt, session_dump_csv,
    list_sessions,  
    debug_overview,                          # (선택) 개요 API 쓰면 포함
    guard_status, reading_create_demo,       # ← 추가
)

urlpatterns = [
    # 기존 API
    path("categories", list_categories),                   # /api/categories
    path("session", create_session),                       # /api/session
    path("session/<str:sid>/messages", messages),          # /api/session/<sid>/messages (GET/POST)
    path("session/<str:sid>/end", end_session),            # /api/session/<sid>/end
    
    # 리스트 API(선택)
    path("sessions", list_sessions),
    
    # 새로 추가된 두 개
    path("guard/status", guard_status),              # GET
    path("reading/create-demo", reading_create_demo),# POST
    path("reading/demo", reading_create_demo),         # 추가(호환용)

    # 디버그/내보내기
    path("debug/db", debug_db),
    path("debug/overview", debug_overview),      # ← 추가
    path("debug/session/<str:sid>/json", session_dump_json),
    path("debug/session/<str:sid>/txt", session_dump_txt),
    path("debug/session/<str:sid>/csv", session_dump_csv),
]
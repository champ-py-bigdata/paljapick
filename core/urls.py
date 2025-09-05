# core/urls.py
from django.urls import path
from . import views

urlpatterns = [
    # ── Categories ─────────────────────────────────────────────
    # 공개용 간단 리스트
    path("categories", views.api_categories, name="api_categories"),
    # (선택) 로그인 상세 버전: 기존 list_categories도 살려두고 싶으면 별도 path로 유지
    path("categories/detail", views.list_categories, name="categories_detail"),

    # ── Session & Messages ─────────────────────────────────────
    path("session", views.create_session, name="create_session"),                         # POST
    path("session/<str:sid>/messages", views.messages, name="messages"),                  # GET/POST
    path("session/<str:sid>/end", views.end_session, name="end_session"),                 # POST
    path("sessions", views.list_sessions, name="sessions_list"),                          # GET (list)

    # ── Guard & Demo Reading ───────────────────────────────────
    path("guard/status", views.guard_status, name="guard_status"),                        # GET
    path("reading/create-demo", views.reading_create_demo, name="reading_create_demo"),   # POST
    path("reading/demo", views.reading_create_demo, name="reading_demo"),                 # POST (호환용)

    # ── Debug / Export ─────────────────────────────────────────
    path("debug/db", views.debug_db, name="debug_db"),
    path("debug/overview", views.debug_overview, name="debug_overview"),
    path("debug/session/<str:sid>/json", views.session_dump_json, name="session_dump_json"),
    path("debug/session/<str:sid>/txt", views.session_dump_txt, name="session_dump_txt"),
    path("debug/session/<str:sid>/csv", views.session_dump_csv, name="session_dump_csv"),
]
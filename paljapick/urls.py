# paljapick/urls.py — FINAL (정리본)
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

from core import views as core_views
from consult import views as consult_views

urlpatterns = [
    # Admin
    path("admin/", admin.site.urls),

    # Pages (웹 화면 라우트)
    path("", include(("web.urls"), namespace="web")),

    # Saju (별도 앱 URL 사용 중이면 유지)
    path("", include(("saju.urls", "saju"), namespace="saju")),

    # Consult (웹 화면 라우트 — 여기 추가!)
    path("consult/", include(("consult.urls", "consult"), namespace="consult")),

    # ─────────────────────────────────────────────────────────
    # API (공백 없음! 슬래시 유무 모두 허용)
    # ─────────────────────────────────────────────────────────
    # ping
    path("api/ping", consult_views.ping, name="ping"),
    path("api/ping/", consult_views.ping),

    # consult API
    path("api/consult", consult_views.api_consult, name="api_consult"),
    path("api/consult/", consult_views.api_consult),

    # categories (public)
    path("api/categories", core_views.api_categories, name="api_categories"),
    path("api/categories/detail", core_views.list_categories, name="categories_detail"),

    # session create
    path("api/session", core_views.create_session, name="create_session"),
    path("api/session/", core_views.create_session),

    # messages (GET history / POST send)
    path("api/session/<str:sid>/messages", core_views.messages, name="messages"),
    path("api/session/<str:sid>/messages/", core_views.messages),

    # end session
    path("api/session/<str:sid>/end", core_views.end_session, name="end_session"),
    path("api/session/<str:sid>/end/", core_views.end_session),

    # list sessions
    path("api/sessions", core_views.list_sessions, name="sessions_list"),
    path("api/sessions/", core_views.list_sessions),

    # guard
    path("api/guard/status", core_views.guard_status, name="guard_status"),
    path("api/guard/status/", core_views.guard_status),

    # reading demo
    path("api/reading/create-demo", core_views.reading_create_demo, name="reading_create_demo"),
    path("api/reading/create-demo/", core_views.reading_create_demo),
    path("api/reading/demo", core_views.reading_create_demo, name="reading_demo"),
    path("api/reading/demo/", core_views.reading_create_demo),

    # debug
    path("api/debug/db", core_views.debug_db, name="debug_db"),
    path("api/debug/overview", core_views.debug_overview, name="debug_overview"),
    path("api/debug/session/<str:sid>/json", core_views.session_dump_json, name="session_dump_json"),
    path("api/debug/session/<str:sid>/txt", core_views.session_dump_txt, name="session_dump_txt"),
    path("api/debug/session/<str:sid>/csv", core_views.session_dump_csv, name="session_dump_csv"),
]

# 개발 모드 정적/미디어
if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
    urlpatterns += static(settings.MEDIA_URL,  document_root=settings.MEDIA_ROOT)
# paljapick/urls.py — FINAL

from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.contrib.staticfiles.urls import staticfiles_urlpatterns

from core import views as core_views
from consult import views as consult_views

urlpatterns = [
    # Admin
    path("admin/", admin.site.urls),

    # Pages
    path("", include(("web.urls"), namespace="web")),

    # Saju
    path("", include(("saju.urls", "saju"), namespace="saju")),

    # Consult
    path("consult/", include(("consult.urls", "consult"), namespace="consult")),

    # ── API ─────────────────────────────────────────
    path("api/ping", consult_views.ping, name="ping"),
    path("api/ping/", consult_views.ping),

    path("api/consult", consult_views.api_consult, name="api_consult"),
    path("api/consult/", consult_views.api_consult),

    path("api/categories", core_views.api_categories, name="api_categories"),
    path("api/categories/detail", core_views.list_categories, name="categories_detail"),

    path("api/session", core_views.create_session, name="create_session"),
    path("api/session/", core_views.create_session),

    path("api/session/<str:sid>/messages", core_views.messages, name="messages"),
    path("api/session/<str:sid>/messages/", core_views.messages),

    path("api/session/<str:sid>/end", core_views.end_session, name="end_session"),
    path("api/session/<str:sid>/end/", core_views.end_session),

    path("api/sessions", core_views.list_sessions, name="sessions_list"),
    path("api/sessions/", core_views.list_sessions),

    path("api/guard/status", core_views.guard_status, name="guard_status"),
    path("api/guard/status/", core_views.guard_status),

    path("api/reading/create-demo", core_views.reading_create_demo, name="reading_create_demo"),
    path("api/reading/create-demo/", core_views.reading_create_demo),
    path("api/reading/demo", core_views.reading_create_demo, name="reading_demo"),
    path("api/reading/demo/", core_views.reading_create_demo),

    path("api/debug/db", core_views.debug_db, name="debug_db"),
    path("api/debug/overview", core_views.debug_overview, name="debug_overview"),
    path("api/debug/session/<str:sid>/json", core_views.session_dump_json, name="session_dump_json"),
    path("api/debug/session/<str:sid>/txt",  core_views.session_dump_txt,  name="session_dump_txt"),
    path("api/debug/session/<str:sid>/csv",  core_views.session_dump_csv,  name="session_dump_csv"),
]

# ── 개발 모드에서 정적/미디어 확실히 노출 ──────────────────────────
if settings.DEBUG:
    # /static/* (admin/css 포함) — finder 기반
    urlpatterns = staticfiles_urlpatterns() + urlpatterns
    # collectstatic 결과(staticfiles/)도 함께 서빙(이중 안전장치)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
    # /media/*
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
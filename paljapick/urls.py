from django.conf import settings
from django.contrib import admin
from django.urls import include, path

from consult import views as consult_views
from core import views as core_views
from core import views_stream
from rag import views as rag_views

api_patterns = [
    path("ping", consult_views.ping, name="ping"),
    path("consult", consult_views.api_consult, name="api_consult"),
    path("categories", core_views.api_categories, name="api_categories"),
    path("session", core_views.create_session, name="create_session"),
    path("session/<str:sid>/messages", core_views.messages, name="messages"),
    path("session/<str:sid>/end", core_views.end_session, name="end_session"),
    path("message/<int:mid>/feedback", core_views.message_feedback, name="message_feedback"),
    path("knowledge/<slug:doc_id>", rag_views.knowledge_doc, name="knowledge_doc"),
    path("session/<str:sid>/export.<str:fmt>", core_views.session_export, name="session_export"),
    path("sessions", core_views.list_sessions, name="sessions_list"),
    path("guard/status", core_views.guard_status, name="guard_status"),
    path("v2/chat/<str:sid>/stream", views_stream.chat_stream, name="chat_stream"),
]

# 원본 프런트가 끝에 /를 붙여 호출하는 경우가 있어 둘 다 받는다.
api_urls = []
for p in api_patterns:
    api_urls.append(p)
    api_urls.append(path(str(p.pattern) + "/", p.callback))

urlpatterns = [
    path("healthz", core_views.healthz, name="healthz"),
    path("admin/", admin.site.urls),
    path("api/", include(api_urls)),
    path("consult/", include("consult.urls")),
    path("", include("web.urls")),
]

# S7: 디버그 API는 개발 환경에서만 연다.
if settings.DEBUG:
    urlpatterns.insert(0, path("api/debug/overview", core_views.debug_overview, name="debug_overview"))

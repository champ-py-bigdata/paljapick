from django.urls import path
from . import views

app_name = "consult"

urlpatterns = [
    # 카테고리 선택 페이지 (종 누르면 여기로 이동)
    path("", views.category, name="category"),

    # 상담 결과 화면
    path("result/", views.consult_result, name="consult_result"),

    # 헬스체크
    path("ping", views.ping, name="ping"),
    path("ping/", views.ping),

    # LLM 상담/요약 API
    path("api/", views.api_consult, name="api_consult"),

    # 상담 요약 이메일 보내기 (POST)
    path("send-email", views.send_summary_email, name="send_summary_email"),
]
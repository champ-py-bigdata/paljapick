from django.urls import path
from . import views
from .api_saju import ExtractData
from .api_consult import Consult
from .api_email import SendSummaryEmail  # 이메일 API (분리된 파일)
# from django.views.generic import TemplateView  # ← 더 이상 불필요

urlpatterns = [
    # 페이지
    path("", views.dashboard_page, name="dashboard_page"),  # 대시보드 (메인)
    path("saju/", views.saju_page, name="saju_page"),       # 사주 데이터
    path("categories/", views.categories_page, name="categories_page"),  # 상담 카테고리
    path("consult/", views.consult_page, name="consult_page"),          # 상담 챗봇

    # ✅ consult/result는 CSRF 쿠키 보장 뷰로 연결
    path("consult/result/", views.ConsultResultView.as_view(), name="consult_result"),

    # API
    path("api/saju",    ExtractData.as_view(), name="api_saju"),
    path("api/consult", Consult.as_view(),     name="api_consult"),

    # 이메일 전송 API
    path("api/send_summary_email/", SendSummaryEmail.as_view(), name="send_summary_email"),
]

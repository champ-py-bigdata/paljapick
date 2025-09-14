# web/urls.py — FINAL MERGED

from django.urls import path
from . import views

app_name = "web"

# home_page 또는 home 중 존재하는 쪽으로 라우팅
home_view = getattr(views, "home_page", None) or getattr(views, "home", None)

urlpatterns = [
    # 홈
    path("", home_view, name="home"),

    # 계정
    path("login",  views.login_view,  name="login"),
    path("logout", views.logout_view, name="logout"),
    path("signup", getattr(views, "signup_view", views.login_view), name="signup"),
    path("profile", getattr(views, "profile_view", home_view), name="profile"),

    # 카테고리
    path("categories", views.categories_page, name="categories"),
    path("categories/<slug:cat>/go", views.choose_category, name="choose_category"),

    # 사주
    path("reading/new",        views.reading_new,    name="reading_new"),
    path("reading/mine",       views.reading_mine,   name="reading_mine"),
    path("reading/<int:rid>",  views.reading_detail, name="reading_detail"),

    # 챗봇
    path("chat/",            views.chatbot, name="chat_root"),
    path("chat/<uuid:sid>/", views.chatbot, name="chat_sid_uuid"),
    path("chat/<str:sid>/",  views.chatbot, name="chat_sid"),

    # 상담 요약
    path("consult/result",     views.consult_result_page, name="consult_result"),
    path("consult/send-email", views.send_summary_email,  name="consult_send_email"),
]
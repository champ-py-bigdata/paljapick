# web/urls.py
from django.urls import path
from .views import (
    # 홈
    home_page,
    # 계정
    login_view, signup_view, profile_view, logout_view,
    # 코어
    categories_page, chat_page, my_sessions_page,
    # 사주
    reading_new, reading_mine, reading_detail,
)

urlpatterns = [
    path("", home_page, name="home"),

    # 계정
    path("login", login_view, name="login"),
    path("signup", signup_view, name="signup"),
    path("profile", profile_view, name="profile"),
    path("logout", logout_view, name="logout"),

    # 카테고리/챗봇/세션
    path("categories", categories_page, name="categories"),
    path("chat/<str:sid>", chat_page, name="chat"),
    path("my-sessions", my_sessions_page, name="my_sessions"),

    # 사주
    path("reading/new", reading_new, name="reading_new"),
    path("reading/mine", reading_mine, name="reading_mine"),
    path("reading/<int:rid>", reading_detail, name="reading_detail"),
]
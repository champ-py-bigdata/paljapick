from django.urls import path

from . import views

app_name = "web"

urlpatterns = [
    path("", views.home_page, name="home"),
    # 계정
    path("login", views.login_view, name="login"),
    path("logout", views.logout_view, name="logout"),
    path("signup", views.signup_view, name="signup"),
    path("trial", views.trial_view, name="trial"),
    path("profile", views.profile_view, name="profile"),
    path("account/delete", views.delete_account, name="delete_account"),
    # 카테고리·상담
    path("categories", views.categories_page, name="categories"),
    path("categories/<slug:cat>/go", views.choose_category, name="choose_category"),
    path("consult/start", views.start_consult, name="start_consult"),
    path("chat/", views.chatbot, name="chat_root"),
    path("chat/<str:sid>/", views.chatbot, name="chat_sid"),
    path("my-sessions", views.my_sessions_page, name="my_sessions"),
    # 사주
    path("reading/new", views.reading_new, name="reading_new"),
    path("reading/mine", views.reading_mine, name="reading_mine"),
    path("reading/<int:rid>", views.reading_detail, name="reading_detail"),
    path("reading/<int:rid>/settings", views.reading_settings, name="reading_settings"),
    path("reading/<int:rid>/oneliner", views.reading_oneliner, name="reading_oneliner"),
    path("help/calc", views.calc_rules, name="calc_rules"),
]

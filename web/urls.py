from django.urls import path

from . import views, views_memory

app_name = "web"

urlpatterns = [
    path("", views.home_page, name="home"),
    # 계정
    path("login", views.login_view, name="login"),
    path("logout", views.logout_view, name="logout"),
    path("signup", views.signup_view, name="signup"),
    path("trial", views.trial_view, name="trial"),
    path("profile", views.profile_view, name="profile"),
    path("profile/verify-email", views.resend_verification, name="resend_verification"),
    path("account/delete", views.delete_account, name="delete_account"),
    # 카테고리·상담
    path("categories", views.categories_page, name="categories"),
    path("consult/start", views.start_consult, name="start_consult"),
    path("chat/", views.chatbot, name="chat_root"),
    path("chat/<str:sid>/", views.chatbot, name="chat_sid"),
    path("my-sessions", views.my_sessions_page, name="my_sessions"),
    path("my-sessions/<str:sid>/summary", views.session_summary, name="session_summary"),
    path("my-sessions/<str:sid>/summary/email", views.session_summary_email, name="session_summary_email"),
    # F5 상담 메모리
    path("memory", views_memory.memory_page, name="memory"),
    path("memory/toggle", views_memory.memory_toggle, name="memory_toggle"),
    path("memory/<int:mid>/delete", views_memory.memory_delete, name="memory_delete"),
    path("memory/clear", views_memory.memory_clear, name="memory_clear"),
    # 사주
    path("reading/new", views.reading_new, name="reading_new"),
    path("reading/mine", views.reading_mine, name="reading_mine"),
    path("reading/<int:rid>", views.reading_detail, name="reading_detail"),
    path("reading/<int:rid>/city", views.reading_city, name="reading_city"),
    path("reading/<int:rid>/settings", views.reading_settings, name="reading_settings"),
    path("reading/<int:rid>/flow", views.reading_flow, name="reading_flow"),
    path("reading/<int:rid>/oneliner", views.reading_oneliner, name="reading_oneliner"),
    path("reading/<int:rid>/delete", views.reading_delete, name="reading_delete"),
    path("privacy", views.privacy, name="privacy"),
    path("help/calc", views.calc_rules, name="calc_rules"),
]

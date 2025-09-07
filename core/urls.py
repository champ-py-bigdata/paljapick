# core/urls.py
from django.urls import path
from .views import home, chatbot

app_name = "core"

urlpatterns = [
    path("", home, name="home"),
    path("chat/", chatbot, name="chatbot"),
]
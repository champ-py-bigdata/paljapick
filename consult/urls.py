from django.urls import path

from . import views

app_name = "consult"

urlpatterns = [
    path("", views.category, name="category"),
    path("result/", views.consult_result, name="consult_result"),
    path("send-email", views.send_summary_email, name="send_summary_email"),
]

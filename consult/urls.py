from django.urls import path

from . import views

app_name = "consult"

urlpatterns = [
    path("", views.category, name="category"),
    path("result/", views.consult_result, name="consult_result"),
]

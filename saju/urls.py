# saju/urls.py  ✅ 추천(원래대로)
from django.urls import path
from . import views

app_name = "saju"

urlpatterns = [
    # 내 사주 (회원 정보 기반)
    path("mine/", views.my_mansae, name="mine"),
    path("mine/table1/", views.my_mansae_table1, name="mine_table1"),
    path("mine/table2/", views.my_mansae_table2, name="mine_table2"),

    # 타인 사주 (한 번 입력)
    path("new/", views.new_mansae, name="new"),
    path("other/table1/", views.other_mansae_table1, name="other_table1"),
    path("other/table2/", views.other_mansae_table2, name="other_table2"),
]
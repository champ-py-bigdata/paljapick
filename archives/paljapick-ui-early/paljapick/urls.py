from django.contrib import admin
from django.urls import path, include
from saju.views import api_mansae  # API 스텁

urlpatterns = [
    path('admin/', admin.site.urls),
    path("", include(("core.urls", "core"), namespace="core")),
    path("accounts/", include(("accounts.urls", "accounts"), namespace="accounts")),
    path("saju/", include(("saju.urls", "saju"), namespace="saju")),
    # JS에서 호출하는 API 스텁
    path("api/mansae", api_mansae, name="api_mansae"),
]
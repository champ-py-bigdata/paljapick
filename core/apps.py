# core/apps.py
from django.apps import AppConfig

class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"

    def ready(self):
        # 읽기 전용/편의 모델 등록용
        from . import models_extra  # noqa: F401
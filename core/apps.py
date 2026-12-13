from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"

    def ready(self):
        from . import accounts  # noqa: F401  소셜 계정 저장 신호(keep_only_provider_id) 등록

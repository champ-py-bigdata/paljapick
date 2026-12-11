"""로컬 개발용 설정."""

from .base import *  # noqa: F403
from .base import SECRET_KEY as _SECRET_KEY

DEBUG = True
# 로컬 전용 키. 운영(prod.py)에서는 SECRET_KEY 환경 변수가 없으면 시작하지 않는다.
SECRET_KEY = _SECRET_KEY or "dev-only-not-for-production"  # noqa: S105
ALLOWED_HOSTS = ["127.0.0.1", "localhost", "[::1]"]

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

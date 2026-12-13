"""테스트용 설정. LLM은 실제로 호출하지 않는다."""

import os

from .base import *  # noqa: F403

DEBUG = False
SECRET_KEY = "test-only"  # noqa: S105
ALLOWED_HOSTS = ["testserver", "localhost"]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]  # 테스트 속도용
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
os.environ.setdefault("CONSULT_MOCK", "1")
# 세션 종료 뒤 백그라운드 MemoryWriter를 띄우지 않는다. 테스트는 agents.memory_writer.process_session을 직접 부른다
MEMORY_WRITE_ON_END = False
# 사후 LLM 판정은 소형 모델을 한 번 더 부른다. 가짜 모델의 응답 순서를 쓰는 기존 테스트를 지키려고 끄고,
# tests/test_judge.py에서만 켠다
VERIFIER_JUDGE = False

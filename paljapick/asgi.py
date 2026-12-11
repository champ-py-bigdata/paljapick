"""ASGI 진입점. 운영에서는 DJANGO_SETTINGS_MODULE=paljapick.settings.prod를 쓴다."""

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "paljapick.settings.prod")

application = get_asgi_application()

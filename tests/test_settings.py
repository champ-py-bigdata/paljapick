import importlib
import sys

import pytest
from django.core.exceptions import ImproperlyConfigured


def _import_prod(monkeypatch, **env):
    for k in ("SECRET_KEY", "DATABASE_URL", "SENTRY_DSN"):
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    for mod in ("paljapick.settings.prod", "paljapick.settings.base"):
        sys.modules.pop(mod, None)
    return importlib.import_module("paljapick.settings.prod")


def test_prod_requires_secret_key(monkeypatch):
    """S4: 운영 설정은 SECRET_KEY가 없으면 시작하지 않는다."""
    with pytest.raises(ImproperlyConfigured):
        _import_prod(monkeypatch, DATABASE_URL="postgres://u:p@h/db")


def test_prod_security_flags(monkeypatch):
    prod = _import_prod(
        monkeypatch,
        SECRET_KEY="x" * 50,
        DATABASE_URL="postgres://u:p@h/db",
        RAILWAY_PUBLIC_DOMAIN="demo.up.railway.app",
    )
    assert prod.DEBUG is False
    assert prod.SESSION_COOKIE_SECURE and prod.CSRF_COOKIE_SECURE and prod.SECURE_SSL_REDIRECT
    assert "demo.up.railway.app" in prod.ALLOWED_HOSTS
    assert "https://demo.up.railway.app" in prod.CSRF_TRUSTED_ORIGINS


def test_prod_render_hosts(monkeypatch):
    """Render: 공개 주소와 헬스체크 Host(localhost)를 허용한다."""
    for k in ("RAILWAY_PUBLIC_DOMAIN", "ALLOWED_HOSTS", "CSRF_TRUSTED_ORIGINS"):
        monkeypatch.delenv(k, raising=False)
    prod = _import_prod(
        monkeypatch,
        SECRET_KEY="x" * 50,
        DATABASE_URL="postgres://u:p@h/db",
        RENDER="true",
        RENDER_EXTERNAL_HOSTNAME="paljapick.onrender.com",
    )
    assert "paljapick.onrender.com" in prod.ALLOWED_HOSTS
    assert "localhost" in prod.ALLOWED_HOSTS
    assert "https://paljapick.onrender.com" in prod.CSRF_TRUSTED_ORIGINS


def test_prod_localhost_only_on_render(monkeypatch):
    for k in ("RENDER", "RENDER_EXTERNAL_HOSTNAME", "ALLOWED_HOSTS"):
        monkeypatch.delenv(k, raising=False)
    prod = _import_prod(monkeypatch, SECRET_KEY="x" * 50, DATABASE_URL="postgres://u:p@h/db")
    assert "localhost" not in prod.ALLOWED_HOSTS

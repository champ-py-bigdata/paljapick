import uuid
from datetime import date

import pytest

from core.models import Category, ConversationSession, SajuReading


@pytest.fixture
def make_user(django_user_model):
    def _make(username="alice", password="S3cure-pass!"):
        return django_user_model.objects.create_user(
            username=username, password=password, email=f"{username}@example.com"
        )

    return _make


@pytest.fixture
def user(make_user):
    return make_user()


@pytest.fixture
def reading(user):
    return SajuReading.objects.create(user=user, calendar_type="SOLAR", birth_date_input=date(1995, 3, 1))


@pytest.fixture
def session(user, reading):
    return ConversationSession.objects.create(
        id=str(uuid.uuid4()), user=user, category=Category.objects.get(key="LOVE"), reading=reading
    )


@pytest.fixture
def auth_client(client, user):
    client.force_login(user)
    return client

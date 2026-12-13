import pytest
from django.contrib.auth import get_user_model

from core.models import ConversationMessage, ConversationSession, SajuReading

pytestmark = pytest.mark.django_db
User = get_user_model()

SIGNUP = {
    "username": "newbie",
    "email": "newbie@example.com",
    "birth_year": "1995",
    "birth_month": "3",
    "birth_day": "1",
    "birth_time": "13:30",
    "calendar_type": "SOLAR",
}


def test_signup_rejects_weak_password(client):
    """S2: 가입 시 비밀번호 검증을 실행한다."""
    resp = client.post("/signup", {**SIGNUP, "password": "1234", "password2": "1234"})
    assert resp.status_code == 400
    assert not User.objects.filter(username="newbie").exists()


def test_signup_creates_user_and_reading(client):
    pw = "Tiger-river-42"
    resp = client.post("/signup", {**SIGNUP, "password": pw, "password2": pw})
    assert resp.status_code == 302  # 예전 가입 폼처럼 생년월일을 같이 보내면 사주도 만든다
    reading = SajuReading.objects.get(user__username="newbie")
    assert str(reading.birth_date_input) == "1995-03-01"
    assert reading.model_version.startswith("engine-")  # 사주 엔진으로 계산


def test_login_ignores_external_next(client, user):
    resp = client.post("/login?next=https://evil.example/", {"username": "alice", "password": "S3cure-pass!"})
    assert resp.status_code == 302
    assert resp["Location"] == "/"


def test_login_keeps_internal_next(client, user):
    resp = client.post("/login?next=/my-sessions", {"username": "alice", "password": "S3cure-pass!"})
    assert resp["Location"] == "/my-sessions"


def test_login_lockout_after_failures(client, user):
    """S3: 같은 아이디·IP로 5번 실패하면 올바른 비밀번호도 막힌다."""
    for _ in range(5):
        client.post("/login", {"username": "alice", "password": "wrong"})
    resp = client.post("/login", {"username": "alice", "password": "S3cure-pass!"})
    assert resp.status_code == 429
    assert "_auth_user_id" not in client.session


def test_delete_account_removes_everything(auth_client, user, session):
    """S5: 탈퇴하면 사주·세션·메시지가 함께 지워진다."""
    ConversationMessage.objects.create(session=session, role="user", content="hi")
    resp = auth_client.post("/account/delete", {"password": "S3cure-pass!"})
    assert resp.status_code == 302
    assert not User.objects.filter(pk=user.pk).exists()
    assert not SajuReading.objects.exists()
    assert not ConversationSession.objects.exists()
    assert not ConversationMessage.objects.exists()


def test_delete_account_requires_password(auth_client, user):
    auth_client.post("/account/delete", {"password": "nope"})
    assert User.objects.filter(pk=user.pk).exists()


def test_old_category_and_result_pages_redirect(auth_client):
    """옛 두루마리 화면 주소: 주제는 홈에서 고르고(design v6), 요약은 상담 기록에서 본다 (F3)."""
    assert auth_client.get("/categories")["Location"] == "/"
    assert auth_client.get("/consult/")["Location"] == "/"
    assert auth_client.get("/consult/result/")["Location"] == "/my-sessions"
    assert auth_client.get("/categories/love/go").status_code == 404
    assert not ConversationSession.objects.exists()


def test_reading_new_validates_year(auth_client):
    resp = auth_client.post("/reading/new", {"birth_date_input": "1800-01-01"})
    assert resp.status_code == 400


def test_reading_detail_is_owner_only(client, make_user, reading):
    client.force_login(make_user("mallory"))
    assert client.get(f"/reading/{reading.id}").status_code == 404


@pytest.mark.parametrize("path", ["/", "/login", "/signup"])
def test_public_pages_render(client, path):
    assert client.get(path).status_code == 200


@pytest.mark.parametrize(
    "path", ["/", "/profile", "/my-sessions", "/reading/new", "/account/delete", "/memory"]
)
def test_logged_in_pages_render(auth_client, reading, path):
    assert auth_client.get(path).status_code == 200


def test_chat_and_reading_pages_render(auth_client, session, reading):
    assert auth_client.get(f"/chat/{session.id}/").status_code == 200
    assert auth_client.get(f"/reading/{reading.id}").status_code == 200
    assert auth_client.get(f"/reading/{reading.id}?v=2").status_code == 200

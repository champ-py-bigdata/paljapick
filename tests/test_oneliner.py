"""F2 AI 한 줄 풀이 (features.md F2-5): LLM 1회, 결과 캐시, 사실 검사, LLM이 없을 때 규칙 문장."""

from datetime import date, time

import pytest

from agents.oneliner import clean, get_oneliner
from core.models import DailyLlmUsage, SajuReading
from core.saju import apply_analysis
from core.usage import today
from llm.gateway import override_models
from tests.fakes import FakeChat

pytestmark = pytest.mark.django_db

GOOD = "당신은 듬직하고 책임감 있는 기질이 강한 무토 일간이에요."


@pytest.fixture
def spring(user):
    """체험 계정 '봄' 예시와 같은 출생 정보: 일간 戊(무토), 일주 戊辰."""
    r = SajuReading.objects.create(
        user=user,
        target_type="SELF",
        calendar_type="SOLAR",
        birth_date_input=date(1994, 4, 12),
        birth_time_input=time(8, 20),
        gender="F",
    )
    apply_analysis(r)
    assert r.raw_result["day_master"] == "戊"
    return r


def _post(client, reading):
    return client.post(f"/reading/{reading.id}/oneliner")


def test_without_llm_shows_rule_line_on_page(auth_client, spring, monkeypatch):
    monkeypatch.setenv("CONSULT_MOCK", "1")
    html = auth_client.get(f"/reading/{spring.id}").content.decode()
    assert "한 줄 요약" in html and "무토(戊土) 일간" in html
    assert "data-oneliner-url" not in html  # 따로 요청하지 않는다
    data = _post(auth_client, spring).json()
    assert data["source"] == "rule" and data["text"].startswith("당신은 무토(戊土) 일간")
    spring.refresh_from_db()
    assert "oneliner" not in spring.calc_json  # 규칙 문장은 저장하지 않는다


def test_llm_once_then_cached(auth_client, spring):
    main = FakeChat(responses=[GOOD])
    with override_models(main=main):
        html = auth_client.get(f"/reading/{spring.id}").content.decode()
        assert f'data-oneliner-url="/reading/{spring.id}/oneliner"' in html and "hidden" in html
        assert "csrftoken" in auth_client.cookies  # 스크립트가 POST할 수 있게

        first = _post(auth_client, spring).json()
        second = _post(auth_client, spring).json()
        html = auth_client.get(f"/reading/{spring.id}").content.decode()

    assert first == second == {"text": GOOD, "source": "llm"}
    assert main.calls == 1  # 같은 사람·같은 설정이면 LLM을 다시 부르지 않는다
    assert "무토(戊土)" in main.user_text(0) and "당신은" in main.system_text(0)
    assert GOOD in html and "AI 한 줄 풀이" in html and "data-oneliner-url" not in html
    saved = SajuReading.objects.get(id=spring.id).calc_json["oneliner"]
    assert saved["text"] == GOOD and "counselor/oneliner@v2" in saved["model"]
    assert saved["key"].startswith(spring.raw_result["engine_version"])
    assert DailyLlmUsage.objects.get(day=today()).calls == 1  # 서비스 하루 기록에 더한다


def test_settings_change_makes_new_line(auth_client, spring):
    main = FakeChat(responses=[GOOD, "당신은 차분한 기질이 강한 무토 일간이에요."])
    with override_models(main=main):
        _post(auth_client, spring)
        auth_client.post(f"/reading/{spring.id}/settings", {"hap_transform": "1"})
        spring.refresh_from_db()
        assert get_oneliner(spring, generate=False) is None  # 설정이 바뀌면 저장된 풀이는 쓰지 않는다
        data = _post(auth_client, spring).json()
    assert main.calls == 2 and data["text"].startswith("당신은 차분한")


def test_wrong_day_master_is_fixed(auth_client, spring):
    with override_models(main=FakeChat(responses=["당신은 곧고 당당한 기질이 강한 갑목 일간이에요."])):
        data = _post(auth_client, spring).json()
    assert data["source"] == "llm"
    assert "무토 일간" in data["text"] and "갑목" not in data["text"]


def test_unsafe_line_falls_back_to_rule(auth_client, spring):
    with override_models(main=FakeChat(responses=["당신은 마흔 전에 큰 병에 걸릴 운이에요."])):
        data = _post(auth_client, spring).json()
    assert data["source"] == "rule" and "병" not in data["text"]
    spring.refresh_from_db()
    assert "oneliner" not in spring.calc_json


def test_llm_failure_falls_back_and_does_not_cache(auth_client, spring):
    main = FakeChat(responses=[RuntimeError("down")])
    with override_models(main=main, fallback=FakeChat(responses=[RuntimeError("down")])):
        data = _post(auth_client, spring).json()
    assert data["source"] == "rule"
    spring.refresh_from_db()
    assert "oneliner" not in spring.calc_json


def test_service_cap_skips_llm(auth_client, spring, settings):
    settings.SERVICE_DAILY_LLM_CALLS = 1
    DailyLlmUsage.objects.create(day=today(), calls=1)
    main = FakeChat(responses=[GOOD])
    with override_models(main=main):
        data = _post(auth_client, spring).json()
    assert data["source"] == "rule" and main.calls == 0


def test_other_person_name_shown_but_not_sent_to_llm(auth_client, user, spring):
    other = SajuReading.objects.create(
        user=user,
        target_type="OTHER",
        name="민지",
        relation="FRIEND",
        calendar_type="SOLAR",
        birth_date_input=date(1994, 4, 12),
        birth_time_input=time(8, 20),
    )
    apply_analysis(other)
    main = FakeChat(responses=["이분은 듬직한 기질이 강한 무토 일간이에요."])
    with override_models(main=main):
        data = _post(auth_client, other).json()
    sent = "".join(m.content for m in main.seen[0])
    assert "민지" not in sent and "이분은" in sent  # 이름은 OpenAI로 보내지 않는다
    assert data["text"].startswith("민지님은")
    other.refresh_from_db()
    assert other.calc_json["oneliner"]["text"].startswith("이분은")  # 저장도 이름 없이

    other.name = "지민"  # 이름을 바꿔도 저장된 풀이를 그대로 쓴다
    other.save(update_fields=["name"])
    assert _post(auth_client, other).json()["text"].startswith("지민님은") and main.calls == 1


def test_only_own_reading(client, make_user, spring):
    client.force_login(make_user("mallory"))
    assert _post(client, spring).status_code == 404
    assert client.get(f"/reading/{spring.id}/oneliner").status_code == 405


def test_uses_reviewed_knowledge_when_indexed(auth_client, spring):
    from rag.models import KnowledgeChunk

    KnowledgeChunk.objects.create(
        key="element-to#성향",
        embedder="hashing",
        doc_id="element-to",
        title="토(土)",
        heading="성향",
        text="토 기운이 강한 사람은 믿음직하고 중심을 잘 잡는다.",
        doc_type="element",
        content_hash="x",
        embedding=[0.0] * 512,
    )
    main = FakeChat(responses=[GOOD])
    with override_models(main=main):
        _post(auth_client, spring)
    assert "믿음직하고 중심을 잘 잡는다" in main.user_text(0)


@pytest.mark.parametrize(
    "raw, expected",
    [
        ('"당신은 따뜻한 기질이 강한 병화 일간이에요."', "당신은 따뜻한 기질이 강한 병화 일간이에요."),
        ("**당신은 꼼꼼한 을목 일간이에요.** [1]\n\n둘째 줄", "당신은 꼼꼼한 을목 일간이에요."),
        ("가" * 200, "가" * 90 + "…"),
    ],
)
def test_clean(raw, expected):
    assert clean(raw) == expected

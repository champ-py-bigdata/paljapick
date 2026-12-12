"""llm/gateway.py — 재시도 → 대체 모델 → 예외, 메시지 예산, 호출 기록 (agents.md 7장). 네트워크를 쓰지 않는다."""

import time

import pytest
from pydantic import BaseModel

from llm import gateway
from llm.gateway import LLMBudgetExceeded, LLMTimeout, LLMUnavailable, message_budget, override_models
from tests.fakes import FakeChat, bad_request, rate_limited, server_error, timed_out


@pytest.fixture(autouse=True)
def no_wait(settings):
    settings.LLM_RETRY_WAIT = 0.0  # 재시도 대기 없이
    settings.LLM_RETRIES = 2


class Pick(BaseModel):
    color: str
    n: int


def _models(record):
    return [a["model"] for a in record]


def test_complete_returns_text_model_and_records_usage():
    main = FakeChat(responses=["  안녕  "], model_name="main-x")
    with override_models(main=main), message_budget() as budget:
        reply = gateway.complete("시스템", "질문", label="t/a@v1")
    assert reply == gateway.Reply("안녕", "main-x")
    assert main.system_text() == "시스템" and main.user_text() == "질문"
    usage = budget.usage()
    assert usage["calls"] == 1 and usage["attempts"] == 1
    assert usage["detail"][0]["label"] == "t/a@v1" and usage["detail"][0]["model"] == "main-x"


def test_transient_errors_are_retried_twice_before_success():
    main = FakeChat(responses=[rate_limited(), server_error(), "됐다"], model_name="main-x")
    fallback = FakeChat(responses=["대체"], model_name="fb-x")
    with override_models(main=main, fallback=fallback), message_budget() as budget:
        assert gateway.complete("s", "u").text == "됐다"
    attempts = budget.calls[0].attempts
    assert [a["ok"] for a in attempts] == [False, False, True]
    assert [a.get("error") for a in attempts[:2]] == ["RateLimitError", "InternalServerError"]
    assert fallback.calls == 0


def test_persistent_errors_go_to_fallback_model():
    main = FakeChat(responses=[server_error()], model_name="main-x")
    fallback = FakeChat(responses=["대체 답"], model_name="fb-x")
    with override_models(main=main, fallback=fallback), message_budget() as budget:
        reply = gateway.complete("s", "u")
    assert reply == gateway.Reply("대체 답", "fb-x")  # 실제로 답한 모델을 기록한다
    assert main.calls == 3 and _models(budget.calls[0].attempts) == ["main-x"] * 3 + ["fb-x"]


def test_everything_fails_raises_for_node_to_handle():
    with override_models(
        main=FakeChat(responses=[server_error()]), fallback=FakeChat(responses=[server_error()])
    ):
        with pytest.raises(Exception, match="500"):
            gateway.complete("s", "u")


@pytest.mark.parametrize(
    "error, main_calls, fallback_calls",
    [
        (bad_request(), 1, 1),  # 잘못된 요청: 재시도 안 함, 대체 모델은 시도
        (rate_limited("insufficient_quota"), 1, 1),  # 한도 소진: 다시 불러도 소용없음
    ],
)
def test_non_transient_errors_skip_retry(error, main_calls, fallback_calls):
    main, fallback = FakeChat(responses=[error]), FakeChat(responses=["대체"])
    with override_models(main=main, fallback=fallback):
        assert gateway.complete("s", "u").text == "대체"
    assert (main.calls, fallback.calls) == (main_calls, fallback_calls)


def test_timeout_is_neither_retried_nor_handed_to_fallback():
    main, fallback = FakeChat(responses=[timed_out()]), FakeChat(responses=["대체"])
    with override_models(main=main, fallback=fallback), pytest.raises(LLMTimeout):
        gateway.complete("s", "u")
    assert (main.calls, fallback.calls) == (1, 0)


def test_structured_output_and_fallback_on_bad_json():
    small = FakeChat(responses=['{"color": "red", "n": 3}', "이건 JSON이 아님"], model_name="small-x")
    fallback = FakeChat(responses=['{"color": "blue", "n": 1}'], model_name="fb-x")
    with override_models(small=small, fallback=fallback):
        assert gateway.structured("s", "u", Pick) == (Pick(color="red", n=3), "small-x")
        assert gateway.structured("s", "u", Pick) == (Pick(color="blue", n=1), "fb-x")


def test_call_cap_per_message():
    main = FakeChat(responses=["a"])
    with override_models(main=main), message_budget(max_calls=2):
        gateway.complete("s", "u")
        gateway.complete("s", "u")
        with pytest.raises(LLMBudgetExceeded, match="2회"):
            gateway.complete("s", "u")
    assert main.calls == 2  # 상한을 넘긴 호출은 모델을 부르지 않는다


def test_deadline_shortens_timeout_and_stops_new_calls(settings):
    settings.LLM_TIMEOUT_MAIN = 20
    with message_budget(seconds=5):
        assert 4 < gateway._reserve("main") <= 5  # 남은 시간이 타임아웃이 된다
    with message_budget(seconds=1), pytest.raises(LLMBudgetExceeded, match="시간"):
        gateway._reserve("main")


def test_unavailable_model_is_not_counted():
    with override_models(main=FakeChat(responses=["a"])), message_budget() as budget:
        with pytest.raises(LLMUnavailable):
            gateway.structured("s", "u", Pick)  # 소형 모델을 넣지 않았다
    assert budget.calls == []


def test_mock_mode(monkeypatch):
    monkeypatch.setenv("CONSULT_MOCK", "1")
    assert not gateway.llm_enabled()
    assert gateway.complete("s", "u") == gateway.Reply(gateway.MOCK_REPLY, "mock")
    with pytest.raises(LLMUnavailable):
        gateway.structured("s", "u", Pick)


def test_real_model_is_built_without_sdk_retries(monkeypatch):
    """실제 모델 객체: 공급자 문자열로 만들고, SDK 재시도는 끈다 (게이트웨이 재시도와 곱해지지 않게). 호출은 하지 않는다."""
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-not-used")
    gateway._build_model.cache_clear()
    model = gateway._build_model("openai:gpt-4o-mini", 0.2, 300, 7)
    assert type(model).__name__ == "ChatOpenAI"
    assert (model.model_name, model.max_retries, model.request_timeout, model.temperature) == (
        "gpt-4o-mini",
        0,
        7,
        0.2,
    )


def test_fallback_model_skipped_when_same_as_primary(settings, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-not-used")
    settings.LLM_MAIN_MODEL = settings.LLM_FALLBACK_MODEL = "openai:gpt-4o-mini"
    chain = gateway._chain("main", 0.7, 100, 10, shape=lambda m: m)
    assert type(chain).__name__ == "RunnableRetry"  # with_fallbacks로 감싸지 않았다
    settings.LLM_FALLBACK_MODEL = "openai:gpt-4.1-mini"
    assert type(gateway._chain("main", 0.7, 100, 10, shape=lambda m: m)).__name__ == "RunnableWithFallbacks"


def test_retry_waits_grow(settings):
    """대기 시간이 실제로 들어가는지 (지수 백오프). 0.05초 → 0.1초."""
    settings.LLM_RETRY_WAIT = 0.05
    main = FakeChat(responses=[server_error(), server_error(), "ok"])
    with override_models(main=main):
        start = time.monotonic()
        gateway.complete("s", "u")
    assert time.monotonic() - start >= 0.1


def test_no_retry_when_time_is_nearly_up():
    """일시 오류라도 남은 시간이 2초 미만이면 다시 부르지 않는다 (대체 모델로 바로)."""

    class SlowThenLimited(FakeChat):
        def _call(self, messages, stop=None, run_manager=None, **kwargs):
            gateway._budget.get().deadline -= 2.0  # 응답을 기다리는 사이 시간이 흘렀다
            return super()._call(messages, stop, run_manager, **kwargs)

    main, fallback = SlowThenLimited(responses=[rate_limited()]), FakeChat(responses=["대체"])
    with override_models(main=main, fallback=fallback), message_budget(seconds=3.5):
        assert gateway.complete("s", "u").text == "대체"
    assert main.calls == 1

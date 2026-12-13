"""모든 LLM 호출의 단일 진입점 (design.md 10장, agents.md 7장).

호출 하나의 흐름 ─ agents.md 7장 "LLM 일시 오류: 재시도 2회 → 대체 모델 → 안내 문구"

    주 모델 ──(일시 오류: 429·5xx·연결)──> 재시도 2회 (지수 백오프 + 지터)
       └─ 그래도 실패 ──> 대체 모델 1회 (`with_fallbacks`)
                            └─ 그래도 실패 ──> 예외 → 노드가 안내 문구·규칙으로 대신한다

- 모델은 LangChain `init_chat_model("공급자:모델")`로 만든다. 공급자를 바꾸려면 설정의 모델 문자열만 바꾼다.
- **시간 초과는 재시도하지도, 대체 모델로 넘기지도 않는다.** 이미 시간 예산을 다 썼기 때문이다 (`LLMTimeout`).
  한도 소진(`insufficient_quota`)도 다시 불러 봐야 소용없으므로 재시도하지 않는다.
- **메시지 하나의 예산** (`message_budget`): LLM 호출 4회, 20초 하드 상한. 넘으면 `LLMBudgetExceeded`.
  호출마다 남은 시간을 타임아웃으로 쓰므로, 응답을 기다리다 20초를 넘기지 않는다.
- **스트리밍** (`stream` → `TextStream`, M4): 같은 재시도·대체 모델 규칙을 첫 조각을 받기 전까지만 적용한다. 첫 조각
  뒤의 실패·시간 초과와 20초 상한은 예외 대신 멈추고 `cut`으로 남긴다 (이미 화면에 나간 문장은 되돌릴 수 없다).
- 호출 기록(모델·토큰·걸린 시간·재시도·대체 모델 사용)은 콜백으로 모아 답변의 실행 기록(trace)에 남긴다.
  나중에 Langfuse를 붙일 때도 같은 콜백 자리에 붙인다.

LangGraph 노드 `RetryPolicy` 대신 호출 단위 `with_retry`를 쓰는 이유: 노드 재시도는 프롬프트 조립·검색까지 다시
실행하고, "재시도 → 대체 모델" 순서를 표현하지 못하며, 실패를 노드 밖으로 던져야 해서 Router의 규칙 대체 같은
노드별 우아한 실패와 함께 쓸 수 없다. (agents.md 5장에 기록)

테스트: `override_models(main=FakeListChatModel(...))`로 가짜 모델을 넣는다. 재시도·대체 모델 감싸기는 그대로 적용된다.
"""

from __future__ import annotations

import logging
import os
import random
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import lru_cache
from typing import TYPE_CHECKING, Any, Literal, TypeVar
from uuid import UUID

import openai
from django.conf import settings
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.exceptions import (
    ModelAPIError,
    ModelConnectionError,
    ModelError,
    ModelRateLimitError,
    ModelTimeoutError,
    OutputParserException,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from langchain_core.outputs import LLMResult
from langchain_core.runnables import Runnable, RunnableConfig, RunnableLambda
from pydantic import BaseModel, ValidationError

if TYPE_CHECKING:
    from agents.prompts import Prompt

logger = logging.getLogger(__name__)

Tier = Literal["main", "small"]
T = TypeVar("T", bound=BaseModel)

MOCK_REPLY = "데모 응답: (LLM 없이) 통합 경로 확인용입니다."
MIN_SECONDS_TO_START = 2.0  # 남은 시간이 이보다 적으면 새 호출을 시작하지 않는다


# ── 예외 ────────────────────────────────────────────────────────────────
class LLMError(Exception):
    """게이트웨이가 던지는 예외의 부모. 노드는 이것(과 공급자 예외)을 잡아 대체 응답을 쓴다."""


class LLMUnavailable(LLMError):
    """LLM을 쓸 수 없는 설정 (CONSULT_MOCK=1)."""


class LLMBudgetExceeded(LLMError):
    """메시지 하나의 호출 횟수·시간 예산을 넘었다."""


class LLMTimeout(LLMError):
    """시간 초과. 재시도·대체 모델로 넘기지 않는다."""


# ── 설정 ────────────────────────────────────────────────────────────────
def llm_enabled() -> bool:
    """실제(또는 테스트용 가짜) LLM을 부를 수 있는가. CONSULT_MOCK=1이면 노드는 규칙·고정 답변으로 대신한다."""
    return bool(_overrides) or os.getenv("CONSULT_MOCK") != "1"


def model_name(tier: Tier) -> str:
    """설정된 '공급자:모델' 문자열."""
    return settings.LLM_SMALL_MODEL if tier == "small" else settings.LLM_MAIN_MODEL


def _timeout_for(tier: Tier) -> float:
    return float(settings.LLM_TIMEOUT_SMALL if tier == "small" else settings.LLM_TIMEOUT_MAIN)


@lru_cache(maxsize=64)
def _build_model(name: str, temperature: float, max_tokens: int, timeout_s: int) -> BaseChatModel:
    """실제 모델. 타임아웃은 만들 때 정해야 한다 (구조화 출력 경로는 호출 시점 인자를 버린다).
    타임아웃을 초 단위로 묶어 캐시 크기를 제한한다."""
    from langchain.chat_models import init_chat_model

    return init_chat_model(
        name,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=timeout_s,
        max_retries=0,  # 재시도는 게이트웨이가 한다. SDK 기본값(2)을 두면 시도 횟수가 곱해진다
    )


# ── 테스트용 모델 바꿔 끼우기 ────────────────────────────────────────────
_overrides: dict[str, BaseChatModel | None] = {}


@contextmanager
def override_models(
    *,
    main: BaseChatModel | None = None,
    small: BaseChatModel | None = None,
    fallback: BaseChatModel | None = None,
) -> Iterator[None]:
    """테스트에서 가짜 모델을 끼운다. 넣지 않은 역할은 '없음'으로 본다 (실제 API를 부르지 않게)."""
    saved = dict(_overrides)
    _overrides.clear()
    _overrides.update({"main": main, "small": small, "fallback": fallback})
    try:
        yield
    finally:
        _overrides.clear()
        _overrides.update(saved)


def _model(
    role: str, name: str | None, temperature: float, max_tokens: int, timeout_s: float
) -> BaseChatModel | None:
    if _overrides:
        return _overrides.get(role)
    if not name:
        return None
    return _build_model(name, temperature, max_tokens, max(1, int(timeout_s)))


# ── 메시지 하나의 예산과 호출 기록 ──────────────────────────────────────
@dataclass
class CallRecord:
    label: str  # 프롬프트 태그 (counselor/_base@v2) 또는 호출 이름
    tier: str
    attempts: list[dict] = field(
        default_factory=list
    )  # 시도마다 {model, ok, ms, input_tokens, output_tokens, error}

    @property
    def model(self) -> str | None:
        """실제로 답한 모델 (대체 모델로 넘어갔으면 그 모델)."""
        ok = [a for a in self.attempts if a.get("ok")]
        return ok[-1]["model"] if ok else None

    def as_dict(self) -> dict:
        return {"label": self.label, "tier": self.tier, "model": self.model, "attempts": self.attempts}


@dataclass
class Budget:
    max_calls: int
    deadline: float  # time.monotonic() 기준
    calls: list[CallRecord] = field(default_factory=list)

    def remaining(self) -> float:
        return self.deadline - time.monotonic()

    def usage(self) -> dict:
        """실행 기록용 요약: 호출 수, 시도 수, 토큰 합계, 호출별 상세."""
        attempts = [a for c in self.calls for a in c.attempts]
        return {
            "calls": len(self.calls),
            "attempts": len(attempts),
            "input_tokens": sum(a.get("input_tokens") or 0 for a in attempts),
            "output_tokens": sum(a.get("output_tokens") or 0 for a in attempts),
            "detail": [c.as_dict() for c in self.calls],
        }


_budget: ContextVar[Budget | None] = ContextVar("llm_budget", default=None)


@contextmanager
def message_budget(max_calls: int | None = None, seconds: float | None = None) -> Iterator[Budget]:
    """상담 메시지 하나를 처리하는 동안의 LLM 예산 (agents.md 7장: 4회, 20초)."""
    budget = Budget(
        max_calls=max_calls if max_calls is not None else settings.LLM_MAX_CALLS_PER_MESSAGE,
        deadline=time.monotonic() + (seconds if seconds is not None else settings.LLM_DEADLINE_SECONDS),
    )
    token = _budget.set(budget)
    try:
        yield budget
    finally:
        _budget.reset(token)


def _reserve(tier: Tier) -> float:
    """예산을 확인한다. 반환: 이번 호출에 쓸 타임아웃(초) = min(등급별 타임아웃, 남은 시간)."""
    budget = _budget.get()
    timeout = _timeout_for(tier)
    if budget is None:
        return timeout
    if len(budget.calls) >= budget.max_calls:
        raise LLMBudgetExceeded(f"메시지당 LLM 호출 상한 {budget.max_calls}회")
    remaining = budget.remaining()
    if remaining < MIN_SECONDS_TO_START:
        raise LLMBudgetExceeded(f"시간 예산 소진 (남은 {remaining:.1f}초)")
    return min(timeout, remaining)


def _run(label: str, tier: Tier, chain: Runnable, messages: list[BaseMessage]) -> tuple[Any, CallRecord]:
    """호출 기록을 열고 실행한다. 모델을 실제로 부를 때만 예산의 호출 수에 넣는다."""
    record = CallRecord(label=label, tier=tier)
    budget = _budget.get()
    if budget is not None:
        budget.calls.append(record)
    out = chain.invoke(messages, {"callbacks": [_Recorder(record)], "run_name": label})
    return out, record


class _Recorder(BaseCallbackHandler):
    """시도마다 모델·토큰·걸린 시간을 남긴다. 재시도와 대체 모델 시도도 각각 한 줄."""

    def __init__(self, record: CallRecord):
        self.record = record
        self._started: dict[UUID, tuple[float, str]] = {}

    def on_chat_model_start(self, serialized: dict, messages: list, *, run_id: UUID, **kwargs: Any) -> None:
        params = kwargs.get("invocation_params") or {}
        name = params.get("model") or params.get("model_name") or params.get("_type") or "?"
        self._started[run_id] = (time.monotonic(), str(name))

    def on_llm_end(self, response: LLMResult, *, run_id: UUID, **kwargs: Any) -> None:
        start, name = self._started.pop(run_id, (time.monotonic(), "?"))
        attempt: dict[str, Any] = {"model": name, "ok": True, "ms": int((time.monotonic() - start) * 1000)}
        gen = response.generations[0][0] if response.generations and response.generations[0] else None
        message = getattr(gen, "message", None)
        if message is not None:
            attempt["model"] = (message.response_metadata or {}).get("model_name") or name
            usage = getattr(message, "usage_metadata", None) or {}
            attempt["input_tokens"] = usage.get("input_tokens")
            attempt["output_tokens"] = usage.get("output_tokens")
        self.record.attempts.append(attempt)

    def on_llm_error(self, error: BaseException, *, run_id: UUID, **kwargs: Any) -> None:
        start, name = self._started.pop(run_id, (time.monotonic(), "?"))
        self.record.attempts.append(
            {
                "model": name,
                "ok": False,
                "ms": int((time.monotonic() - start) * 1000),
                "error": type(error).__name__,
            }
        )


# ── 재시도·대체 모델 ────────────────────────────────────────────────────
def is_retryable(exc: BaseException) -> bool:
    """일시 오류만 재시도한다: 429(한도 소진 제외)·5xx·연결 오류. 시간 초과·잘못된 요청·인증 오류는 아니다.
    일시 오류라도 메시지의 남은 시간이 모자라면 다시 부르지 않는다.

    LangChain의 공급자 공통 예외(`ModelRateLimitError` 등)로 먼저 판단한다. langchain-openai는 OpenAI 예외를
    이것과 openai 예외를 함께 상속한 클래스로 바꿔 던진다. 다른 공급자로 바꿔도 같은 규칙이 적용된다.
    openai 예외 판정은 공통 예외로 감싸지 않는 경로(임베딩 등)를 위해 남긴다."""
    if isinstance(exc, (ModelTimeoutError, openai.APITimeoutError)):
        transient = False
    elif isinstance(exc, (ModelRateLimitError, openai.RateLimitError)):
        transient = getattr(exc, "code", None) != "insufficient_quota"
    else:
        transient = isinstance(
            exc, (ModelAPIError, ModelConnectionError, openai.InternalServerError, openai.APIConnectionError)
        )
    budget = _budget.get()
    return transient and (budget is None or budget.remaining() >= MIN_SECONDS_TO_START)


def _no_timeout_escape(runnable: Runnable) -> Runnable:
    """시간 초과를 `LLMTimeout`으로 바꿔, 재시도·대체 모델이 손대지 않게 한다."""

    def call(inp: Any, config: RunnableConfig) -> Any:
        try:
            return runnable.invoke(inp, config)
        except (ModelTimeoutError, openai.APITimeoutError) as e:
            raise LLMTimeout(str(e)) from e

    return RunnableLambda(call, name=getattr(runnable, "name", None) or "llm")


# 대체 모델로 넘길 실패: 공급자 오류 전부(시간 초과 제외, 위에서 바뀜)와 구조화 출력 해석 실패
_FALLBACK_ON = (ModelError, openai.APIError, OutputParserException, ValidationError, ValueError)


def _chain(
    tier: Tier, temperature: float, max_tokens: int, timeout: float, shape
) -> Runnable[Sequence[BaseMessage], Any]:
    primary = _model(tier, model_name(tier), temperature, max_tokens, timeout)
    if primary is None:
        raise LLMUnavailable(f"{tier} 모델이 없다")
    chain: Runnable = _no_timeout_escape(shape(primary)).with_retry(
        retry_if_exception_type=is_retryable,
        stop_after_attempt=1 + settings.LLM_RETRIES,
        # tenacity가 initial을 multiplier로 바꿨다 (LangChain은 값을 그대로 넘긴다)
        exponential_jitter_params={
            "multiplier": settings.LLM_RETRY_WAIT,
            "max": 4.0,
            "jitter": settings.LLM_RETRY_WAIT,
        },  # type: ignore[typeddict-unknown-key]
    )
    fallback_name = settings.LLM_FALLBACK_MODEL
    if _overrides or (fallback_name and fallback_name != model_name(tier)):
        fallback = _model("fallback", fallback_name, temperature, max_tokens, timeout)
        if fallback is not None:
            chain = chain.with_fallbacks(
                [_no_timeout_escape(shape(fallback))], exceptions_to_handle=_FALLBACK_ON
            )
    return chain


def _messages(system: str, user: str) -> list[BaseMessage]:
    return [SystemMessage(content=system), HumanMessage(content=user)]


# ── 공개 API ────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Reply:
    text: str
    model: str  # 실제로 답한 모델


def complete(
    system: str,
    user: str,
    *,
    tier: Tier = "main",
    temperature: float = 0.7,
    max_tokens: int = 900,
    label: str = "complete",
) -> Reply:
    """글 답변 하나. CONSULT_MOCK=1이면 고정 답변(model="mock")."""
    if not llm_enabled():
        return Reply(MOCK_REPLY, "mock")
    chain = _chain(tier, temperature, max_tokens, _reserve(tier), shape=lambda m: m)
    message, record = _run(label, tier, chain, _messages(system, user))
    text = message.content if isinstance(message.content, str) else str(message.content)
    return Reply(text.strip(), record.model or "?")


class TextStream:
    """글 답변을 조각으로 받는다 (스트리밍 경로의 Counselor, agents.md 6장). `for piece in stream:`으로 읽고, 다 읽은
    뒤 `model`(실제로 답한 모델)과 `cut`(중간에 끊겼는지)을 본다.

    실패 처리는 `complete`와 같은 규칙을 **첫 조각을 받기 전까지만** 적용한다: 일시 오류는 재시도 → 그래도 실패하면
    대체 모델 → 그래도 실패하면 예외. 시간 초과는 재시도·대체 모델 없이 `LLMTimeout`.
    첫 조각을 받은 뒤의 실패·시간 초과, 그리고 메시지 시간 예산(20초 하드 상한)이 다 된 경우는 예외 대신 **멈추고
    `cut=True`** 로 남긴다. 이미 화면에 나간 문장은 되돌릴 수 없으므로, 지금까지 나온 글로 마무리한다 (agents.md 7장).
    (`with_retry`는 `stream`을 지원하지 않아 — 전체 응답을 한 번에 돌려준다 — 같은 규칙을 여기서 직접 구현한다.)
    """

    def __init__(
        self, system: str, user: str, *, tier: Tier, temperature: float, max_tokens: int, label: str
    ) -> None:
        self._messages = _messages(system, user)
        self._tier = tier
        self._temperature = temperature
        self._max_tokens = max_tokens
        self.label = label
        self.model: str | None = None
        self.cut = False
        self.cut_reason: str | None = None
        self._started = False

    def __iter__(self) -> Iterator[str]:
        if self._started:
            raise RuntimeError("TextStream은 한 번만 읽을 수 있다")
        self._started = True
        if not llm_enabled():
            self.model = "mock"
            yield MOCK_REPLY
            return
        timeout = _reserve(self._tier)
        primary = _model(self._tier, model_name(self._tier), self._temperature, self._max_tokens, timeout)
        if primary is None:
            raise LLMUnavailable(f"{self._tier} 모델이 없다")
        fallback_name = settings.LLM_FALLBACK_MODEL
        fallback = None
        if _overrides or (fallback_name and fallback_name != model_name(self._tier)):
            fallback = _model("fallback", fallback_name, self._temperature, self._max_tokens, timeout)

        record = CallRecord(label=self.label, tier=self._tier)
        budget = _budget.get()
        if budget is not None:
            budget.calls.append(record)
        config: RunnableConfig = {"callbacks": [_Recorder(record)], "run_name": self.label}

        plan = [primary] * (1 + settings.LLM_RETRIES)
        retry_no = 0
        while True:
            model = plan[retry_no] if retry_no < len(plan) else fallback
            assert model is not None
            got_any, cut = False, None
            pieces = model.stream(self._messages, config)
            try:
                for chunk in pieces:
                    text = chunk.content if isinstance(chunk.content, str) else ""
                    if text:
                        got_any = True
                        yield text
                    if budget is not None and budget.remaining() <= 0:
                        cut = "deadline"
                        break
            except Exception as exc:
                if got_any:
                    logger.warning(
                        "llm stream cut after first chunk (%s): %s", self.label, type(exc).__name__
                    )
                    cut = type(exc).__name__
                elif isinstance(exc, (ModelTimeoutError, openai.APITimeoutError)):
                    raise LLMTimeout(str(exc)) from exc
                else:
                    on_primary = retry_no < len(plan)
                    if on_primary and retry_no + 1 < len(plan) and is_retryable(exc):
                        _sleep_before_retry(retry_no + 1)
                        retry_no += 1
                        continue
                    if on_primary and fallback is not None and isinstance(exc, _FALLBACK_ON):
                        retry_no = len(plan)
                        continue
                    raise
            finally:
                close = getattr(pieces, "close", None)
                if close is not None:
                    close()  # 멈췄거나 읽는 쪽이 그만 읽으면 HTTP 스트림을 닫는다
            if cut:
                self._stop(record, cut)
            else:
                self.model = record.model or "?"
            return

    def _stop(self, record: CallRecord, reason: str) -> None:
        """끊긴 시도를 기록에 남긴다. 받은 조각은 답변으로 쓰였으므로 답한 모델은 그 시도의 모델이다.
        (끊긴 스트림은 끝에 오는 토큰 사용량을 받지 못한다)"""
        self.cut = True
        self.cut_reason = reason
        if record.attempts:
            record.attempts[-1]["cut"] = reason
            record.attempts[-1]["ok"] = True
        self.model = record.model or "?"


def _sleep_before_retry(attempt: int) -> None:
    """`with_retry`와 같은 지수 백오프 + 지터 (최대 4초). 메시지의 남은 시간을 넘겨 기다리지 않는다."""
    wait = min(settings.LLM_RETRY_WAIT * 2 ** (attempt - 1) + random.uniform(0, settings.LLM_RETRY_WAIT), 4.0)  # noqa: S311
    budget = _budget.get()
    if budget is not None:
        wait = min(wait, max(0.0, budget.remaining() - MIN_SECONDS_TO_START))
    if wait > 0:
        time.sleep(wait)


def stream(
    system: str,
    user: str,
    *,
    tier: Tier = "main",
    temperature: float = 0.7,
    max_tokens: int = 900,
    label: str = "stream",
) -> TextStream:
    """글 답변을 조각으로 (`TextStream`). CONSULT_MOCK=1이면 고정 답변 한 조각(model="mock")."""
    return TextStream(system, user, tier=tier, temperature=temperature, max_tokens=max_tokens, label=label)


def structured(
    system: str,
    user: str,
    schema: type[T],
    *,
    tier: Tier = "small",
    temperature: float = 0.0,
    max_tokens: int = 400,
    label: str = "structured",
) -> tuple[T, str]:
    """Pydantic 스키마로 구조화 출력 (`with_structured_output`, JSON 스키마 strict). 반환: (값, 실제 모델)."""
    if not llm_enabled():
        raise LLMUnavailable("CONSULT_MOCK=1: 구조화 출력은 규칙으로 대신한다")
    chain = _chain(
        tier,
        temperature,
        max_tokens,
        _reserve(tier),
        shape=lambda m: m.with_structured_output(schema, method="json_schema", strict=True),
    )
    out, record = _run(label, tier, chain, _messages(system, user))
    if not isinstance(out, schema):
        raise ValueError(f"구조화 출력이 {schema.__name__}가 아님: {type(out).__name__}")
    return out, record.model or "?"


def generate(prompt: Prompt, **context: Any) -> Reply:
    """YAML 프롬프트(system·user 템플릿)로 글 답변. 모델 등급·온도·길이는 프롬프트 설정을 따른다."""
    return complete(
        prompt.render("system", **context),
        prompt.render("user", **context),
        tier=prompt.model_tier,
        temperature=prompt.temperature,
        max_tokens=prompt.max_tokens,
        label=prompt.tag,
    )


def generate_structured(prompt: Prompt, schema: type[T], **context: Any) -> tuple[T, str]:
    return structured(
        prompt.render("system", **context),
        prompt.render("user", **context),
        schema,
        tier=prompt.model_tier,
        temperature=prompt.temperature,
        max_tokens=prompt.max_tokens,
        label=prompt.tag,
    )


def embeddings(model: str = "text-embedding-3-small", *, http_client: Any = None):
    """임베딩 모델 (LangChain `OpenAIEmbeddings`, 96개씩 묶어 보냄). tiktoken 길이 검사를 끈다: 지식 조각은 짧고,
    켜 두면 첫 호출에 인코딩 파일을 내려받는다 (오프라인 CI에서 실패). http_client는 시험·프록시용."""
    from langchain_openai import OpenAIEmbeddings

    return OpenAIEmbeddings(
        model=model,
        chunk_size=96,
        check_embedding_ctx_length=False,
        max_retries=2,
        request_timeout=30,
        http_client=http_client,
    )

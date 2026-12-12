"""테스트용 가짜 LLM (agents.md 9장: LangChain FakeListChatModel).

`FakeChat`은 FakeListChatModel에 세 가지를 더한다.
- 받은 메시지 기록 (`seen`) — 프롬프트 조립을 확인하려고
- 응답 자리에 예외를 넣으면 그 차례에 예외를 던진다 — 재시도·대체 모델 시험용
- `with_structured_output` — JSON 문자열 응답을 스키마로 해석한다 (FakeListChatModel은 도구 호출이 없어 지원하지 않음)
"""

from __future__ import annotations

from typing import Any

import httpx
import openai
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.messages import BaseMessage
from langchain_core.runnables import RunnableLambda
from pydantic import Field

_REQ = httpx.Request("POST", "https://api.example.test/v1/chat/completions")


class FakeChat(FakeListChatModel):
    responses: list[Any]  # str 또는 Exception
    model_name: str = "fake-model"
    seen: list[list[BaseMessage]] = Field(default_factory=list)

    @property
    def _identifying_params(self) -> dict[str, Any]:
        return {"model": self.model_name}

    def _call(self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs: Any) -> str:
        self.seen.append(list(messages))
        response = self.responses[self.i % len(self.responses)]
        self.i += 1
        if isinstance(response, BaseException):
            raise response
        return response

    def with_structured_output(self, schema, **kwargs: Any):
        return self | RunnableLambda(lambda message: schema.model_validate_json(message.content))

    @property
    def calls(self) -> int:
        return len(self.seen)

    def system_text(self, n: int = -1) -> str:
        return self.seen[n][0].content

    def user_text(self, n: int = -1) -> str:
        return self.seen[n][-1].content


def rate_limited(code: str | None = None) -> openai.RateLimitError:
    body = {"error": {"code": code}} if code else None
    err = openai.RateLimitError("429", response=httpx.Response(429, request=_REQ), body=body)
    err.code = code
    return err


def server_error() -> openai.InternalServerError:
    return openai.InternalServerError("500", response=httpx.Response(500, request=_REQ), body=None)


def bad_request() -> openai.BadRequestError:
    return openai.BadRequestError("400", response=httpx.Response(400, request=_REQ), body=None)


def timed_out() -> openai.APITimeoutError:
    return openai.APITimeoutError(request=_REQ)

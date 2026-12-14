"""실제 운영 경로(ChatOpenAI → OpenAI SDK → HTTP)를 가짜 HTTP 서버로 시험한다. 네트워크·API 키를 쓰지 않는다.

FakeChat 시험은 LangChain 인터페이스만 본다. 여기서는 OpenAI가 실제로 받는 요청 본문(구조화 출력 strict 스키마,
모델 이름)과 실제 오류 응답(500 → 재시도 → 대체 모델)이 게이트웨이를 거쳐 어떻게 처리되는지 본다.
"""

import json

import httpx
import pytest
from langchain.chat_models import init_chat_model

from agents.nodes.router import RouterOutput
from llm import gateway
from llm.gateway import message_budget, override_models
from rag.embeddings import OpenAIEmbedder


class FakeOpenAI:
    """/chat/completions·/embeddings를 흉내 낸다. 응답 차례마다 (상태 코드, 본문)을 꺼낸다."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests: list[dict] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        self.requests.append({"path": request.url.path, **body})
        status, payload = self.responses.pop(0)
        return httpx.Response(status, json=payload)

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self))


def completion(content: str, model: str = "gpt-4o-mini-2024-07-18") -> tuple[int, dict]:
    return 200, {
        "id": "chatcmpl-x",
        "object": "chat.completion",
        "created": 0,
        "model": model,
        "choices": [
            {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": content}}
        ],
        "usage": {"prompt_tokens": 120, "completion_tokens": 30, "total_tokens": 150},
    }


SERVER_ERROR = (500, {"error": {"message": "boom", "type": "server_error"}})


def chat(server: FakeOpenAI, model: str = "gpt-4o-mini"):
    """게이트웨이의 _build_model과 같은 설정에 가짜 HTTP 클라이언트만 바꾼 실제 ChatOpenAI."""
    return init_chat_model(
        f"openai:{model}", api_key="sk-test", max_retries=0, timeout=5, http_client=server.client()
    )


@pytest.fixture(autouse=True)
def no_wait(settings):
    settings.LLM_RETRY_WAIT = 0.0


def test_router_structured_output_sends_strict_json_schema():
    decision = RouterOutput(
        intent="concept_question",
        categories=["SELF"],
        time_text=None,
        year=None,
        month=None,
        search_query="편인",
        needs_memory=False,
        risk_flags=[],
        about_partner=False,
    )
    server = FakeOpenAI(completion(decision.model_dump_json()))
    with override_models(small=chat(server)), message_budget() as budget:
        out, model = gateway.structured("system", "편인이 뭐야?", RouterOutput, label="router/route@v1")

    assert out == decision and model == "gpt-4o-mini-2024-07-18"
    sent = server.requests[0]
    fmt = sent["response_format"]
    assert fmt["type"] == "json_schema" and fmt["json_schema"]["strict"] is True
    schema = fmt["json_schema"]["schema"]
    assert set(schema["required"]) == set(RouterOutput.model_fields)  # strict: 모든 필드 필수
    assert schema["additionalProperties"] is False
    assert [m["role"] for m in sent["messages"]] == ["system", "user"]
    assert budget.usage()["input_tokens"] == 120 and budget.usage()["output_tokens"] == 30


def test_real_500s_are_retried_then_fallback_answers():
    primary = FakeOpenAI(SERVER_ERROR, SERVER_ERROR, SERVER_ERROR)
    fallback = FakeOpenAI(completion("대체 모델 답", model="gpt-4.1-mini-2025-04-14"))
    with override_models(main=chat(primary), fallback=chat(fallback, "gpt-4.1-mini")), message_budget() as b:
        reply = gateway.complete("s", "u")
    assert reply == gateway.Reply("대체 모델 답", "gpt-4.1-mini-2025-04-14")
    assert len(primary.requests) == 3 and len(fallback.requests) == 1  # 1회 + 재시도 2회 → 대체 1회
    assert [a["ok"] for a in b.calls[0].attempts] == [False, False, False, True]
    # langchain-openai가 OpenAI 예외를 공급자 공통 예외(ModelAPIError)로 감싸 던진다
    assert b.calls[0].attempts[0]["error"] == "OpenAIAPIError"


@pytest.mark.parametrize(
    "status, payload, retried",
    [
        (429, {"error": {"message": "slow down", "type": "rate_limit", "code": "rate_limit_exceeded"}}, True),
        (
            429,
            {"error": {"message": "no money", "type": "insufficient_quota", "code": "insufficient_quota"}},
            False,
        ),
        (400, {"error": {"message": "bad", "type": "invalid_request_error"}}, False),
        (401, {"error": {"message": "key", "type": "invalid_api_key"}}, False),
    ],
)
def test_real_error_responses_retry_only_transient(status, payload, retried):
    """실제 SDK가 만든 예외로 재시도 여부를 판정한다 (공급자 공통 예외로 감싸진 상태)."""
    primary = FakeOpenAI(*[(status, payload)] * 3)
    fallback = FakeOpenAI(completion("대체"))
    with override_models(main=chat(primary), fallback=chat(fallback, "gpt-4.1-mini")):
        assert gateway.complete("s", "u").text == "대체"
    assert len(primary.requests) == (3 if retried else 1)


def test_real_timeout_skips_retry_and_fallback():
    def hang(request):
        raise httpx.ReadTimeout("slow", request=request)

    model = init_chat_model(
        "openai:gpt-4o-mini",
        api_key="sk-test",
        max_retries=0,
        timeout=1,
        http_client=httpx.Client(transport=httpx.MockTransport(hang)),
    )
    fallback = FakeOpenAI(completion("대체"))
    with override_models(main=model, fallback=chat(fallback)), pytest.raises(gateway.LLMTimeout):
        gateway.complete("s", "u")
    assert fallback.requests == []


def test_openai_embedder_goes_through_gateway(monkeypatch):
    texts = [f"조각 {i}" for i in range(100)]
    server = FakeOpenAI(
        *[
            (
                200,
                {
                    "object": "list",
                    "model": "text-embedding-3-small",
                    "data": [
                        {"object": "embedding", "index": i, "embedding": [3.0, 4.0] + [0.0] * 1534}
                        for i in range(n)
                    ],
                    "usage": {"prompt_tokens": 1, "total_tokens": 1},
                },
            )
            for n in (96, 4)
        ]
    )
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    real = gateway.embeddings
    monkeypatch.setattr(gateway, "embeddings", lambda model: real(model, http_client=server.client()))

    vectors = OpenAIEmbedder().embed(texts)
    assert vectors.shape == (100, 1536)
    assert [len(r["input"]) for r in server.requests] == [96, 4]  # 96개씩 묶어 보낸다
    assert vectors[0][:2].tolist() == pytest.approx([0.6, 0.8])  # 길이 1로 정규화
    assert isinstance(server.requests[0]["input"][0], str)  # 토큰 id가 아니라 원문 (tiktoken 미사용)
    assert OpenAIEmbedder().embed([]).shape == (0, 1536)

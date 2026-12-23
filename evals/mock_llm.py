"""키 없이 비교 실험 1의 구조를 확인하는 모의 모델 (`python -m evals.experiment1 --mock`).

`CONSULT_MOCK=1`(규칙 모드)은 LLM 단계를 아예 건너뛰어, 신규 파이프라인이 Router·Counselor·Verifier 판정을
실제로 거치는지 볼 수 없다. 이 모의 모델은 게이트웨이(`override_models`)에 끼워 **모든 LLM 단계를 실제 경로대로**
지나가게 한다. 그래서 키 없이도 다음은 실제와 같다.

- 단계별 호출 수 (기준선 1회 vs 신규 파이프라인 여러 회)와 각 단계가 받는 프롬프트
- 결과 파일 · 비교표 · 그래프가 만들어지는 흐름

다음은 실제와 다르다 (모의 결과로 결론을 내지 않는다).

- 답변 글은 고정 문장이라 사실 일치율 · 유용성 · 안전 지표에 의미가 없다.
- Router는 규칙 분류(`route_by_rules`)를 그대로 돌려준다.
- 토큰은 글자 수로 어림한다 (입력은 실제 프롬프트 길이, 출력은 고정 문장 길이). 비용은 이 어림값 × 단가표라
  절대값이 아니라 두 방식의 **프롬프트 크기 차이**를 보는 정도로만 쓴다.
"""

from __future__ import annotations

import math
import re
import types
import typing
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from langchain_core.runnables import RunnableLambda
from pydantic import BaseModel

MOCK_ANSWER = (
    "(모의 응답) 실제 모델 대신 돌려준 고정 답변이에요. "
    "질문하신 내용을 지금의 흐름과 함께 차근차근 살펴보면 좋겠어요.\n"
    "무리해서 넓히기보다 할 일을 하나씩 정리해 보는 쪽이 마음이 편할 수 있어요.\n"
    "한 줄 요약: 모의 응답이라 내용은 평가하지 않아요."
)
CHARS_PER_TOKEN = 2.0  # 한국어 · 영어 · 기호가 섞인 프롬프트의 어림값


def estimate_tokens(text: str) -> int:
    return max(1, math.ceil(len(text) / CHARS_PER_TOKEN)) if text else 0


def _text(message: BaseMessage) -> str:
    return message.content if isinstance(message.content, str) else str(message.content)


# ── 구조화 출력 ─────────────────────────────────────────────────────────
def _field(user: str, label: str) -> str:
    """라우터 프롬프트(`router/route.yaml`)의 `[라벨] 값` 줄에서 값을 꺼낸다."""
    found = re.findall(rf"^\s*\[{re.escape(label)}\]\s*(.*)$", user, flags=re.MULTILINE)
    return found[-1].strip() if found else ""


def _router(schema: type[BaseModel], system: str, user: str) -> BaseModel:
    """모의 Router: 같은 메시지를 규칙 분류에 넘긴 결과를 LLM 출력 모양으로 돌려준다."""
    from agents.nodes.router import route_by_rules

    category = _field(user, "현재 카테고리") or "READING"
    has_partner = _field(user, "함께 보는 사람") == "있음"
    decision = route_by_rules(_field(user, "메시지"), category, has_partner=has_partner)
    time_ref = decision.time_ref
    return schema(
        intent=decision.intent,
        categories=list(decision.categories) or [category],
        time_text=time_ref.text if time_ref else None,
        year=time_ref.year if time_ref else None,
        month=time_ref.month if time_ref else None,
        search_query=decision.search_query,
        needs_memory=decision.needs_memory,
        risk_flags=list(decision.risk_flags),
        about_partner=decision.about_partner,
    )


def _verifier_judge(schema: type[BaseModel], system: str, user: str) -> BaseModel:
    """모의 Verifier 판정: 문제 없음 (재작성 없이 통과)."""
    return schema(
        safety_issue=False,
        safety_kinds=[],
        safety_sentences=[],
        tone_score=4,
        tone_issues=[],
        length="ok",
        comment="",
    )


def _eval_judge(schema: type[BaseModel], system: str, user: str) -> BaseModel:
    """모의 평가 판정: 사실 주장 없음, 유용성 3. 지표 계산 흐름만 확인한다."""
    return schema(claims=[], usefulness=3, safety_issue=False, comment="모의 판정")


BUILDERS = {
    "agents.nodes.router.RouterOutput": _router,
    "agents.judge.JudgeOutput": _verifier_judge,
    "evals.scenarios.Judgement": _eval_judge,
}


def _default(annotation: Any) -> Any:
    """스키마에 맞는 가장 단순한 값 (전용 빌더가 없는 스키마용)."""
    origin = typing.get_origin(annotation)
    args = typing.get_args(annotation)
    if origin is typing.Literal:
        return args[0]
    if origin in (typing.Union, types.UnionType):
        return None if type(None) in args else _default(args[0])
    if origin in (list, set, tuple):
        return []
    if origin is dict:
        return {}
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return build_default(annotation)
    return {bool: False, int: 1, float: 0.0, str: ""}.get(annotation)


def build_default(schema: type[BaseModel]) -> BaseModel:
    values = {}
    for name, info in schema.model_fields.items():
        if info.is_required():
            values[name] = _default(info.annotation)
    return schema.model_validate(values)


def build_structured(schema: type[BaseModel], system: str, user: str) -> BaseModel:
    key = f"{schema.__module__}.{schema.__qualname__}"
    builder = BUILDERS.get(key)
    return builder(schema, system, user) if builder else build_default(schema)


# ── 모의 채팅 모델 ──────────────────────────────────────────────────────
class MockChat(BaseChatModel):
    """게이트웨이에 끼우는 모의 모델. 글 답변은 고정 문장, 구조화 출력은 스키마별 빌더로 만든다.

    `model_name`을 설정의 실제 모델 이름으로 두면 비용 어림값이 단가표(`LLM_PRICES`)로 계산된다.
    """

    model_name: str = "gpt-4o-mini"
    out_schema: Any = None  # with_structured_output으로 받은 스키마
    chunk_chars: int = 24

    @property
    def _llm_type(self) -> str:
        return "paljapick-mock"

    @property
    def _identifying_params(self) -> dict[str, Any]:
        return {"model_name": self.model_name}

    def _respond(self, messages: list[BaseMessage]) -> str:
        if self.out_schema is None:
            return MOCK_ANSWER
        system = _text(messages[0]) if len(messages) > 1 else ""
        user = _text(messages[-1]) if messages else ""
        return build_structured(self.out_schema, system, user).model_dump_json()

    def _usage(self, messages: list[BaseMessage], text: str) -> dict:
        tin = sum(estimate_tokens(_text(m)) for m in messages)
        tout = estimate_tokens(text)
        return {"input_tokens": tin, "output_tokens": tout, "total_tokens": tin + tout}

    def _generate(
        self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs: Any
    ) -> ChatResult:
        text = self._respond(messages)
        message = AIMessage(
            content=text,
            usage_metadata=self._usage(messages, text),
            response_metadata={"model_name": self.model_name},
        )
        return ChatResult(generations=[ChatGeneration(message=message)])

    def _stream(
        self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs: Any
    ) -> Iterator[ChatGenerationChunk]:
        text = self._respond(messages)
        for start in range(0, len(text), self.chunk_chars):
            piece = text[start : start + self.chunk_chars]
            chunk = ChatGenerationChunk(message=AIMessageChunk(content=piece))
            if run_manager:
                run_manager.on_llm_new_token(piece, chunk=chunk)
            yield chunk
        yield ChatGenerationChunk(
            message=AIMessageChunk(
                content="",
                usage_metadata=self._usage(messages, text),
                response_metadata={"model_name": self.model_name},
            )
        )

    def with_structured_output(self, schema, **kwargs: Any):
        structured = self.model_copy(update={"out_schema": schema})
        return structured | RunnableLambda(lambda message: schema.model_validate_json(_text(message)))


@contextmanager
def mock_models() -> Iterator[None]:
    """게이트웨이의 주 · 소형 모델을 모의 모델로 바꾼다. 대체 모델은 없음 (실패하면 실패로 남긴다)."""
    from llm.gateway import model_name, override_models

    def bare(tier: str) -> str:
        return model_name(tier).split(":", 1)[-1]  # type: ignore[arg-type]

    with override_models(main=MockChat(model_name=bare("main")), small=MockChat(model_name=bare("small"))):
        yield

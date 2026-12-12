"""LLM 호출 단일 진입점 (M0).

원본에는 core/llm.py, core/services/llm_openai.py, consult/services/llm_openai.py 세 곳에
비슷한 래퍼가 있었다. M0에서는 이 파일 하나로 합치고, M1 이후 `llm/gateway.py`
(LangChain init_chat_model)로 옮긴다.
"""

from __future__ import annotations

import os
from typing import Any

from django.conf import settings
from pydantic import BaseModel

DEFAULT_SYSTEM = "너는 공손한 한국어 상담가다. 모르면 모른다고 말하고, 과장/단정은 피하라."
MOCK_REPLY = "데모 응답: (LLM 없이) 통합 경로 확인용입니다."


def _mock_on() -> bool:
    return os.getenv("CONSULT_MOCK") == "1"


def llm_enabled() -> bool:
    """실제 LLM을 부를 수 있는가. CONSULT_MOCK=1(테스트·키 없는 로컬)이면 규칙·고정 답변으로 대신한다."""
    return not _mock_on()


def model_for(tier: str) -> str:
    return settings.OPENAI_SMALL_MODEL if tier == "small" else settings.OPENAI_MODEL


def _client():
    from openai import OpenAI

    return OpenAI(
        api_key=os.getenv("OPENAI_API_KEY"),
        base_url=os.getenv("OPENAI_BASE_URL") or None,
        timeout=20.0,
        max_retries=2,
    )


def chat_complete(
    prompt_text: str,
    system: str | None = None,
    model: str | None = None,
    temperature: float = 0.7,
    max_tokens: int = 900,
) -> dict[str, Any]:
    """프롬프트 하나를 보내 답변 하나를 받는다. 반환: {"content", "model", "usage"}"""
    model = model or settings.OPENAI_MODEL
    if _mock_on():
        return {"content": MOCK_REPLY, "model": "mock", "usage": None}

    resp = _client().chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system or DEFAULT_SYSTEM},
            {"role": "user", "content": prompt_text},
        ],
        temperature=temperature,
        max_tokens=max_tokens,
    )
    return {
        "content": (resp.choices[0].message.content or "").strip(),
        "model": model,
        "usage": getattr(resp, "usage", None),
    }


def chat_structured(
    user: str,
    *,
    system: str,
    schema: type[BaseModel],
    model: str | None = None,
    temperature: float = 0.0,
    max_tokens: int = 400,
) -> BaseModel:
    """구조화 출력 (Pydantic 스키마 그대로 받는다). Router처럼 분류·추출에 쓴다. mock이면 RuntimeError."""
    if _mock_on():
        raise RuntimeError("CONSULT_MOCK=1: 구조화 출력은 규칙으로 대신한다")
    resp = _client().beta.chat.completions.parse(
        model=model or settings.OPENAI_SMALL_MODEL,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        response_format=schema,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    parsed = resp.choices[0].message.parsed
    if parsed is None:  # 모델이 거절한 경우
        raise ValueError(resp.choices[0].message.refusal or "구조화 출력 없음")
    return parsed

"""LLM 호출 단일 진입점 (M0).

원본에는 core/llm.py, core/services/llm_openai.py, consult/services/llm_openai.py 세 곳에
비슷한 래퍼가 있었다. M0에서는 이 파일 하나로 합치고, M1 이후 `llm/gateway.py`
(LangChain init_chat_model)로 옮긴다.
"""

from __future__ import annotations

import os
from typing import Any

from django.conf import settings

DEFAULT_SYSTEM = "너는 공손한 한국어 상담가다. 모르면 모른다고 말하고, 과장/단정은 피하라."
MOCK_REPLY = "데모 응답: (LLM 없이) 통합 경로 확인용입니다."


def _mock_on() -> bool:
    return os.getenv("CONSULT_MOCK") == "1"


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

# consult/services/llm_openai.py
from __future__ import annotations
import os, json
from typing import Dict, List, Any, Optional

# ─────────────────────────────────────────────────────────
# ENV & 기본값
# ─────────────────────────────────────────────────────────
DEFAULT_MODEL  = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
DEFAULT_SYSTEM = os.getenv(
    "CONSULT_SYSTEM",
    "너는 공손한 한국어 상담가다. 모르면 모른다고 말하고, 과장/단정은 피하라."
)
MOCK_ON = os.getenv("CONSULT_MOCK") == "1"

# ─────────────────────────────────────────────────────────
# OpenAI 클라이언트
# ─────────────────────────────────────────────────────────
def _openai_client():
    """환경변수에서 키/엔드포인트를 읽어 OpenAI 클라이언트 생성"""
    from openai import OpenAI
    return OpenAI(
        api_key=os.getenv("OPENAI_API_KEY"),
        base_url=os.getenv("OPENAI_BASE_URL")  # 없으면 기본 api.openai.com
    )

# ─────────────────────────────────────────────────────────
# 1) 단문 프롬프트 → 한 번의 답변 (코어 POST에서 사용)
#    반환형: {"content": str, "model": str, "usage": Usage|None}
# ─────────────────────────────────────────────────────────
def chat_complete(
    prompt_text: str,
    system: Optional[str] = None,
    model: Optional[str] = None,
    temperature: float = 0.7,
) -> Dict[str, Any]:
    """단문 프롬프트를 LLM에 보내 한 번의 답변을 생성"""
    if MOCK_ON:
        return {"content": "데모 응답: (LLM 없이) 통합 경로 확인용입니다.", "model": "mock", "usage": None}

    client = _openai_client()
    resp = client.chat.completions.create(
        model=model or DEFAULT_MODEL,
        messages=[
            {"role": "system", "content": system or DEFAULT_SYSTEM},
            {"role": "user", "content": prompt_text},
        ],
        temperature=temperature,
    )
    choice = resp.choices[0].message
    return {
        "content": (choice.content or "").strip(),
        "model": model or DEFAULT_MODEL,
        "usage": getattr(resp, "usage", None),
    }

# ─────────────────────────────────────────────────────────
# 2) 대화 이력 기반 호출 (messages 배열 직접 전달)
#    반환형: str (답변 텍스트)
# ─────────────────────────────────────────────────────────
def chat_reply(
    messages: List[Dict[str, str]],
    temperature: float = 0.7,
    model: Optional[str] = None
) -> str:
    """대화 이력(messages)을 그대로 넘겨 답변을 생성"""
    if MOCK_ON:
        return "데모 응답: (LLM 없이) 통합 경로 확인용입니다."

    msgs = messages or []
    if not msgs or msgs[0].get("role") != "system":
        msgs = [{"role": "system", "content": DEFAULT_SYSTEM}] + msgs

    client = _openai_client()
    resp = client.chat.completions.create(
        model=model or DEFAULT_MODEL,
        messages=msgs,
        temperature=temperature,
        max_tokens=900,
    )
    return (resp.choices[0].message.content or "").strip()

# ─────────────────────────────────────────────────────────
# 3) 단문 질문용 헬퍼
# ─────────────────────────────────────────────────────────
def ask_llm(
    prompt: str,
    temperature: float = 0.7,
    model: Optional[str] = None
) -> str:
    """단문 질문 → 답변 문자열만"""
    return chat_reply([{"role": "user", "content": prompt.strip()}],
                      temperature=temperature, model=model)

# ─────────────────────────────────────────────────────────
# 4) JSON Schema 강제 추출 (정형 데이터 반환)
#    반환형: Dict[str, Any]
# ─────────────────────────────────────────────────────────
def extract_json(
    user_text: str,
    json_schema: Dict[str, Any],
    system: Optional[str] = None,
    model: Optional[str] = None
) -> Dict[str, Any]:
    """LLM의 JSON Schema 출력 기능을 이용해 구조화 데이터 추출"""
    if MOCK_ON:
        return {}  # 필요하면 테스트용 더미 JSON 작성

    client = _openai_client()
    resp = client.chat.completions.create(
        model=model or DEFAULT_MODEL,
        messages=[
            {"role": "system", "content": system or DEFAULT_SYSTEM},
            {"role": "user", "content": user_text.strip()},
        ],
        response_format={
            "type": "json_schema",
            "json_schema": {"name": "extract", "schema": json_schema},
        },
        temperature=0,
        max_tokens=1200,
    )
    return json.loads(resp.choices[0].message.content or "{}")
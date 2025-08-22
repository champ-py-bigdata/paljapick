# core/services/llm_openai.py
import os
import json
from typing import List, Dict, Any
from openai import OpenAI

# 🔐 환경변수 기반 설정 (하드코딩 금지)
client = OpenAI(
    api_key=os.getenv("OPENAI_API_KEY"),
    base_url=os.getenv("OPENAI_BASE_URL"),  # 설정 안 하면 기본값 사용
)
MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

# 기본/카테고리 시스템 프롬프트
SYSTEM = "너는 공손한 한국어 어시스턴트다. 불확실하면 추측하지 말고 모르는 부분을 분명히 말해라."

CATEGORY_SYSTEMS = {
    "LOVE":       "너는 연애/인간관계 상담가다. 공감과 실용 조언을 한국어로 제공해라.",
    "MONEY":      "너는 금전/재물 상담가다. 절약/소득/위험관리 측면을 균형있게 조언해라.",
    "STUDY":      "너는 진로/학업 코치다. 학습전략/진로탐색/동기부여를 구체적으로 조언해라.",
    "HEALTH":     "너는 건강/생활습관 코치다. 수면/운동/식습관을 현실적이고 안전하게.",
    "PERSONALITY":"너는 성격/자아성찰 상담가다. 가치/강점/패턴을 이해돕고 행동제안을 하라.",
    "EMOTION":    "너는 심리/감정관리 상담가다. 감정인식→조절전략→실천계획을 제안해라.",
    "FUTURE":     "너는 미래예측 가이드다. 불확실성 전제, 시나리오/리스크/준비전략 제시.",
    "DECISION":   "너는 결정도우미다. 기준정의→옵션비교→장단점→권고/자율성 존중.",
}

def _prepend(messages: List[Dict[str, str]], category_key: str | None):
    """기본 SYSTEM + 카테고리 SYSTEM을 앞에 붙임"""
    sys_msgs = [{"role": "system", "content": SYSTEM}]
    if category_key:
        s = CATEGORY_SYSTEMS.get(category_key.upper())
        if s:
            sys_msgs.append({"role": "system", "content": s})
    return sys_msgs + messages


def chat(
    messages: List[Dict[str, str]],
    category_key: str | None = None,
    temperature: float = 0.7,
    model: str | None = None,
) -> str:
    final = _prepend(messages, category_key)
    r = client.chat.completions.create(
        model=model or MODEL,
        messages=final,
        temperature=temperature,
        max_tokens=900,
    )
    return (r.choices[0].message.content or "").strip()


# ✅ (선택) 단문 질문용 - 직접 호출보단 core.llm.ask_llm() 사용 권장
def ask_llm(prompt: str, temperature: float = 0.7, model: str | None = None) -> str:
    final = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": prompt.strip()},
    ]
    r = client.chat.completions.create(
        model=model or MODEL,
        messages=final,
        temperature=temperature,
        max_tokens=900,
    )
    return (r.choices[0].message.content or "").strip()


# ✅ (선택) 구조화 추출(JSON Schema 강제)
def extract_json(
    user_text: str,
    json_schema: Dict[str, Any],
    system: str,
    model: str | None = None,
) -> Dict[str, Any]:
    """
    예) schema = {
      "type":"object",
      "properties":{"score":{"type":"integer"}, "advice":{"type":"string"}},
      "required":["score","advice"],
      "additionalProperties": False
    }
    """
    r = client.chat.completions.create(
        model=model or MODEL,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user_text.strip()},
        ],
        response_format={
            "type": "json_schema",
            "json_schema": {"name": "extract", "schema": json_schema},
        },
        temperature=0,
        max_tokens=1200,
    )
    return json.loads(r.choices[0].message.content or "{}")
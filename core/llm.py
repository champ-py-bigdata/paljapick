# core/llm.py
import os
from typing import List, Dict

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "openai").lower()

def chat(
    messages: List[Dict[str, str]],
    category_key: str | None = None,
    temperature: float = 0.7,
    model: str | None = None,
) -> str:
    """
    전역 LLM 엔트리 포인트. (뷰/서비스 코드는 이 함수만 import해서 사용 권장)
    실제 호출은 provider 어댑터로 위임함.
    """
    if LLM_PROVIDER == "openai":
        try:
            from .services.llm_openai import chat as _openai_chat
            return _openai_chat(
                messages, category_key=category_key,
                temperature=temperature, model=model
            )
        except Exception as e:
            return f"(임시 응답) OpenAI 호출 실패: {e}"

    # Fallback(키/어댑터 없을 때도 시연 가능)
    last_user = ""
    for m in reversed(messages):
        if m.get("role") == "user":
            last_user = m.get("content", "")
            break
    return f"(샘플) '{last_user}'에 대한 조언입니다. 실제 API 키 설정 시 정식 답변이 출력됩니다."


# ✅ 선택1: 단문 질문용 편의 래퍼
def ask_llm(
    prompt: str,
    category_key: str | None = None,
    temperature: float = 0.7,
    model: str | None = None,
) -> str:
    """
    한 문장(프롬프트)만 던지고 답만 받고 싶은 곳에서 사용.
    내부적으로 chat()을 재사용.
    """
    return chat(
        [{"role": "user", "content": prompt.strip()}],
        category_key=category_key,
        temperature=temperature,
        model=model,
    )


# ✅ 선택2: 구조화 추출(JSON Schema 강제) - OpenAI에서만 지원
def extract_json(
    user_text: str,
    json_schema: dict,
    system: str,
    model: str | None = None,
) -> dict:
    """
    OpenAI provider일 때만 실제 호출, 그 외에는 안내 메시지 반환.
    """
    if LLM_PROVIDER != "openai":
        return {"error": "extract_json is only supported with OpenAI provider."}
    from .services.llm_openai import extract_json as _extract
    return _extract(user_text, json_schema, system, model=model)
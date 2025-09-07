# -*- coding: utf-8 -*-
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, ValidationError, field_validator
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny
import re

# LLM 호출/프롬프트
from .services.llm_openai import chat_reply
from .services.prompts_consult import CONSULT_SYSTEM, build_consult_prompt

# ===== 요약용 설정 =====
SUMMARIZER_SYSTEM = (
    "너는 한국어 상담 요약가다. 아래 대화를 3~6개의 핵심 불릿(●)으로 정리하고 "
    "마지막 줄에 '한 줄 정리:'로 시작하는 한 문장을 추가해. 과장 없이 구체적이고 간결하게."
)

def build_full_summary_prompt(history: List[Dict[str, str]]) -> str:
    lines = ["[대화 로그 (처음→마지막)]"]
    for m in history or []:
        role = m.get("role")
        who = "사용자" if role == "user" else ("상담가" if role == "assistant" else (role or "시스템"))
        lines.append(f"{who}: {m.get('content','').strip()}")
    lines.append("")
    lines.append("위 전체 대화의 핵심만 ● 불릿 3~6개로 정리하고, 마지막 줄에 '한 줄 정리:' 한 문장으로 요약해줘.")
    return "\n".join(lines)

# ===== 이후 턴(챗봇형) 가이드 =====
CHITCHAT_GUIDE = (
    "이후부터는 사주 전체 해설을 반복하지 말고, 사용자의 질문 '주제'를 우선 반영해 "
    "항상 사주 프로필(이전 컨텍스트)에 근거하여 간결하고 명확하게 답하라. "
    "불확실하면 가정과 한계를 밝혀라. 필요하면 1문장 정도 되물어 대화를 자연스럽게 이어가라."
)

# ===== 입력 검증 =====
class ConsultIn(BaseModel):
    # 요약만 호출할 수도 있으므로 Optional 허용
    category: Optional[str] = None
    question: str = ""
    profile: Dict[str, Any] = {}
    history: List[Dict[str, str]] = []
    summarize: bool = False

    @field_validator("category")
    @classmethod
    def check_cat(cls, v):
        if v is None:
            return v
        allowed = {"love","money","career","health","self","mind","future","decide","reading"}
        if v not in allowed:
            raise ValueError(f"category must be one of {sorted(allowed)}")
        return v

# ===== 메인 뷰 =====
class Consult(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        # 1) 입력 검증
        try:
            data = ConsultIn(**request.data)
        except ValidationError as e:
            return Response({"error":"validation_error","detail": e.errors()}, status=400)

        try:
            # 2) 요약 전용 모드 (가장 먼저 분기해서 새 답변 생성하지 않음)
            if data.summarize:
                hist = data.history or []
                if not hist:
                    return Response({"summary":"(요약할 대화가 없습니다.)", "category": data.category or ""})
                summary_prompt = build_full_summary_prompt(hist)
                summary = chat_reply([
                    {"role":"system","content": SUMMARIZER_SYSTEM},
                    {"role":"user","content": summary_prompt},
                ])

                # TL;DR → 한 줄 정리 (혹시 모델이 TL;DR로 출력했을 때 대비)
                summary = re.sub(r'^\s*TL;DR\s*:', '한 줄 정리:', summary, flags=re.IGNORECASE|re.MULTILINE)

                return Response({"summary": summary, "category": data.category or ""})

            # 3) 일반 답변 생성
            # 3-1) 시스템 규칙 + 최근 몇 턴 컨텍스트
            messages = [{"role":"system","content": CONSULT_SYSTEM}]
            for m in (data.history or [])[-8:]:
                if m.get("role") in ("user","assistant"):
                    messages.append({"role": m["role"], "content": m.get("content","")})

            # 3-2) 첫 턴 vs 이후 턴
            if not data.history:
                # 첫 턴: 사주+카테고리 종합 해설
                if not data.category:
                    return Response({"error":"category_required_on_first_turn"}, status=400)
                user_prompt = build_consult_prompt(
                    profile_json=data.profile,
                    category=data.category,
                    question=data.question or ""
                )
            else:
                # 이후: 챗봇형(주제 우선, 사주 근거)
                messages.insert(1, {"role":"system","content": CHITCHAT_GUIDE})
                user_prompt = data.question or "계속"

            messages.append({"role":"user","content": user_prompt})

            # 3-3) LLM 호출
            answer = chat_reply(messages)
            return Response({
                "assistant": answer,
                "category": data.category or ""
            })

        except Exception as e:
            return Response({"error": str(e)}, status=500)
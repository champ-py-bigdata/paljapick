"""그래프 노드. M1 골격 단계에서는 대부분 가짜 구현이고, agents.md 11장 순서대로 하나씩 바꿔 끼운다.

| 노드 | 지금 | 바꿔 끼울 때 |
|---|---|---|
| router | 키워드 규칙 | M3: 소형 LLM 구조화 출력 (+ self_harm 규칙은 유지) |
| saju_analyst | SajuReading 저장값 | M1 끝: saju_engine |
| retriever | 빈 근거 | M3: M2 하이브리드 검색 |
| counselor | 기존 상담 프롬프트 + chat_complete | M3 초: 카테고리별 YAML 프롬프트 |
| smalltalk | 고정 답변 | M3: 소형 LLM |
| verifier | 항상 통과 | M3 끝: 문장 규칙 검사 |
| guardrail | 정해진 안내 (실제 구현) | — |
"""

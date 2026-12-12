"""③ Retriever (코드, LLM 없음) — 지금은 빈 근거. M3에서 M2 하이브리드 검색(pgvector + BM25 + RRF)을 연결한다."""

from agents.nodes._stage import emit_stage
from agents.state import ConsultState


def retriever(state: ConsultState) -> dict:
    emit_stage("retrieve")
    return {"evidence": [], "memories": []}

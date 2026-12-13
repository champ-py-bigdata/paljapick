"""지식 문서 전문 보기 (F4 근거 카드 → "전문 보기")."""

from functools import lru_cache

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from core.markdown import render
from rag.knowledge import KNOWLEDGE_DIR, load_docs
from rag.models import KnowledgeChunk


@lru_cache(maxsize=1)
def _docs_by_id() -> dict:
    """배포마다 문서가 바뀌므로 프로세스 동안 한 번만 읽는다."""
    return {d.id: d for d in load_docs(KNOWLEDGE_DIR)}


@login_required
@require_GET
def knowledge_doc(request, doc_id: str):
    """색인에 들어간 문서만 보여 준다. 답변이 인용할 수 있었던 문서만 열리게 하려는 것 (검수 전 초안 노출 방지)."""
    doc = _docs_by_id().get(doc_id)
    if doc is None or not KnowledgeChunk.objects.filter(doc_id=doc_id).exists():
        return JsonResponse({"error": "not_found", "message": "문서를 찾을 수 없습니다."}, status=404)
    return JsonResponse(
        {
            "id": doc.id,
            "title": doc.meta.get("title", doc.id),
            "reviewed": doc.reviewed,
            "sections": [
                {"heading": s.heading, "html": render(s.text, citations=False)} for s in doc.sections
            ],
        },
        json_dumps_params={"ensure_ascii": False},
    )

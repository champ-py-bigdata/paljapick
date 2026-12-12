"""지식 문서 → `KnowledgeChunk` 색인 (design.md 5.1 `kb_myeongri`).

- 형식 검사를 통과하지 못한 문서가 하나라도 있으면 색인하지 않는다.
- 검수한(`reviewed: true`) 문서만 넣는다. `include_unreviewed=True`는 로컬 실험용.
- 글이 바뀐 청크만 다시 임베딩하고, 문서에서 사라진 청크는 지운다. 그래서 배포할 때마다 돌려도 싸다.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from django.db import transaction

from rag.embeddings import Embedder
from rag.knowledge import KNOWLEDGE_DIR, Chunk, index_chunks, load_docs, validate_all
from rag.search import chunk_key, embed_text


class KnowledgeInvalid(Exception):
    def __init__(self, problems: dict[str, list[str]]):
        self.problems = problems
        super().__init__(f"형식 오류가 있는 문서 {len(problems)}개")


@dataclass
class IndexReport:
    embedder: str
    docs: int
    chunks: int
    embedded: int  # 새로 임베딩한 청크
    unchanged: int
    deleted: int


def content_hash(chunk: Chunk) -> str:
    meta = "|".join([chunk.type, ",".join(chunk.categories), ",".join(chunk.tags)])
    return hashlib.sha256(f"{embed_text(chunk)}\n{meta}".encode()).hexdigest()


def collect_chunks(root: Path = KNOWLEDGE_DIR, include_unreviewed: bool = False) -> list[Chunk]:
    docs = load_docs(root)
    problems = validate_all(docs)
    if problems:
        raise KnowledgeInvalid(problems)
    if include_unreviewed:
        for d in docs:
            d.meta = {**d.meta, "reviewed": True}
    return index_chunks(docs)


def build_index(
    embedder: Embedder,
    *,
    root: Path = KNOWLEDGE_DIR,
    include_unreviewed: bool = False,
    full: bool = False,
) -> IndexReport:
    from rag.models import KnowledgeChunk

    chunks = collect_chunks(root, include_unreviewed)
    wanted = {chunk_key(c): (c, content_hash(c)) for c in chunks}
    existing = {
        row.key: row
        for row in KnowledgeChunk.objects.filter(embedder=embedder.name).only("id", "key", "content_hash")
    }

    stale = [
        key
        for key, (_, h) in wanted.items()
        if full or key not in existing or existing[key].content_hash != h
    ]
    vectors = embedder.embed([embed_text(wanted[k][0]) for k in stale]) if stale else []

    with transaction.atomic():
        gone = [row.id for key, row in existing.items() if key not in wanted]
        KnowledgeChunk.objects.filter(id__in=gone).delete()
        for key, vec in zip(stale, vectors, strict=True):
            chunk, h = wanted[key]
            KnowledgeChunk.objects.update_or_create(
                embedder=embedder.name,
                key=key,
                defaults={
                    "doc_id": chunk.doc_id,
                    "title": chunk.title,
                    "heading": chunk.heading,
                    "text": chunk.text,
                    "doc_type": chunk.type,
                    "categories": list(chunk.categories),
                    "tags": list(chunk.tags),
                    "content_hash": h,
                    "embedding": [float(x) for x in vec],
                },
            )

    return IndexReport(
        embedder=embedder.name,
        docs=len({c.doc_id for c in chunks}),
        chunks=len(chunks),
        embedded=len(stale),
        unchanged=len(chunks) - len(stale),
        deleted=len(gone),
    )

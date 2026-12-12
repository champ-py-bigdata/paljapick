from django.db import models
from pgvector.django import VectorField


class KnowledgeChunk(models.Model):
    """`kb_myeongri` 컬렉션의 청크 하나 (지식 문서의 `##` 구역 하나 × 임베딩 하나).

    임베딩 종류마다 따로 저장해 두면 비교 실험(text-embedding-3-small vs 다른 모델)을 같은 DB에서 할 수 있다.
    PostgreSQL이 아니면(SQLite 로컬 개발) embedding은 글자로 저장되고 검색은 메모리에서 한다.
    """

    key = models.CharField(max_length=200)  # "<doc_id>#<구역 제목>"
    embedder = models.CharField(max_length=60)
    doc_id = models.CharField(max_length=100, db_index=True)
    title = models.CharField(max_length=100)
    heading = models.CharField(max_length=100)
    text = models.TextField()
    doc_type = models.CharField(max_length=20)
    categories = models.JSONField(default=list)
    tags = models.JSONField(default=list)
    content_hash = models.CharField(max_length=64)  # 임베딩한 글이 바뀌었는지 (바뀐 청크만 다시 임베딩)
    embedding = VectorField()  # 차원은 임베딩마다 다르다 (openai 1536, hashing 512)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["embedder", "key"], name="uniq_chunk_per_embedder")]

    def __str__(self) -> str:
        return f"{self.key} ({self.embedder})"

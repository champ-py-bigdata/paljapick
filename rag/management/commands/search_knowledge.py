"""색인에서 검색해 본다 (features.md A1: 검색 테스트는 관리 명령으로).

python manage.py search_knowledge "돈이 언제 들어올까?" --category MONEY
"""

from django.core.management.base import BaseCommand

from rag.embeddings import get_embedder
from rag.search import get_searcher


class Command(BaseCommand):
    help = "지식 색인에서 질문으로 검색해 상위 결과와 순위 근거를 보여 준다."

    def add_arguments(self, parser):
        parser.add_argument("query")
        parser.add_argument("--category", action="append", default=[], help="상담 카테고리 키 (여러 번 가능)")
        parser.add_argument("--embedder", choices=["openai", "hashing"])
        parser.add_argument("--mode", choices=["hybrid", "vector", "bm25"], default="hybrid")
        parser.add_argument("-k", type=int, default=5)

    def handle(self, *args, **opts):
        searcher = get_searcher(get_embedder(opts["embedder"]))
        if not searcher.chunks:
            self.stdout.write("색인이 비어 있다. 먼저 `python manage.py index_knowledge`를 돌린다.")
            return
        hits = searcher.search(opts["query"], categories=opts["category"], k=opts["k"], mode=opts["mode"])
        for i, h in enumerate(hits, 1):
            boosts = f" +{','.join(h.boosts)}" if h.boosts else ""
            self.stdout.write(
                f"{i}. {h.chunk.title} · {h.chunk.heading}  "
                f"(점수 {h.score:.4f}, 벡터 {h.vector_rank or '-'}위, BM25 {h.bm25_rank or '-'}위{boosts})"
            )

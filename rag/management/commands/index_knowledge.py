"""지식 문서를 검색 색인에 넣는다 (features.md A1: 재인덱싱은 관리 명령으로).

    python manage.py index_knowledge                 # 바뀐 청크만
    python manage.py index_knowledge --full          # 모두 다시 임베딩
    python manage.py index_knowledge --embedder hashing --include-unreviewed   # 로컬 실험

배포할 때 migrate 다음에 `--if-possible`로 돌린다. 임베딩 API가 실패해도 서버는 뜨고, 이전 색인을 그대로 쓴다.
"""

from django.core.management.base import BaseCommand, CommandError

from rag.embeddings import get_embedder
from rag.ingest import KnowledgeInvalid, build_index


class Command(BaseCommand):
    help = "knowledge/*.md를 청크로 나눠 임베딩하고 KnowledgeChunk에 저장한다."

    def add_arguments(self, parser):
        parser.add_argument(
            "--embedder", choices=["openai", "hashing"], help="기본: RAG_EMBEDDER 또는 키 유무"
        )
        parser.add_argument("--full", action="store_true", help="바뀌지 않은 청크도 다시 임베딩")
        parser.add_argument(
            "--include-unreviewed", action="store_true", help="검수 전 문서도 넣는다 (로컬 실험용, 운영 금지)"
        )
        parser.add_argument(
            "--if-possible", action="store_true", help="실패해도 오류로 끝내지 않는다 (배포용)"
        )

    def handle(self, *args, **opts):
        try:
            embedder = get_embedder(opts["embedder"])
            report = build_index(embedder, include_unreviewed=opts["include_unreviewed"], full=opts["full"])
        except KnowledgeInvalid as e:
            for path, errs in e.problems.items():
                self.stderr.write(f"{path}: {'; '.join(errs)}")
            return self._fail(str(e), opts)
        except Exception as e:  # 임베딩 API 오류 등
            return self._fail(f"색인 실패: {e.__class__.__name__}: {e}", opts)

        self.stdout.write(
            f"[{report.embedder}] 문서 {report.docs}개 · 청크 {report.chunks}개 "
            f"(새로 임베딩 {report.embedded}, 그대로 {report.unchanged}, 삭제 {report.deleted})"
        )

    def _fail(self, msg, opts):
        if opts["if_possible"]:
            self.stderr.write(self.style.WARNING(f"{msg} — 이전 색인을 그대로 쓴다"))
            return
        raise CommandError(msg)

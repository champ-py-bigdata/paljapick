"""검색 평가: Recall@5와 MRR (design.md 9장, M2 완료 기준 Recall@5 ≥ 0.8).

    uv run python -m evals.retrieval                       # 키 없으면 hashing 임베딩
    uv run python -m evals.retrieval --embedder openai     # OPENAI_API_KEY 필요
    uv run python -m evals.retrieval --show-misses

DB 없이 knowledge/ 문서를 바로 메모리에 색인해서 잰다. 검수 전 문서도 넣는다 (`--reviewed-only`로 끌 수 있다).

- Recall@5: 정답 문서(answer 또는 also_ok)가 상위 5개 안에 든 질문의 비율
- MRR: 첫 정답 문서 순위의 역수 평균 (5위 밖이면 0)
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

import yaml

from rag.embeddings import get_embedder
from rag.ingest import collect_chunks
from rag.search import HybridSearcher

EVAL_FILE = Path(__file__).resolve().parent / "retrieval.yaml"
TARGET_RECALL = 0.8
MODES = ("bm25", "vector", "hybrid")


@dataclass(frozen=True)
class Case:
    id: str
    question: str
    category: str
    answer: str
    also_ok: tuple[str, ...] = ()

    @property
    def gold(self) -> set[str]:
        return {self.answer, *self.also_ok}


@dataclass
class Result:
    mode: str
    recall: float
    mrr: float
    misses: list[tuple[Case, list[str]]]


def load_cases(path: Path = EVAL_FILE) -> list[Case]:
    rows = yaml.safe_load(path.read_text(encoding="utf-8"))
    return [Case(**{**r, "also_ok": tuple(r.get("also_ok") or ())}) for r in rows]


def evaluate(searcher: HybridSearcher, cases: list[Case], mode: str = "hybrid", k: int = 5) -> Result:
    hits = 0
    rr = 0.0
    misses = []
    for case in cases:
        docs = [h.doc_id for h in searcher.search(case.question, categories=[case.category], k=k, mode=mode)]
        rank = next((i + 1 for i, d in enumerate(docs) if d in case.gold), None)
        if rank:
            hits += 1
            rr += 1 / rank
        else:
            misses.append((case, docs))
    n = len(cases) or 1
    return Result(mode, hits / n, rr / n, misses)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--embedder", choices=["openai", "hashing"])
    ap.add_argument("--reviewed-only", action="store_true", help="검수한 문서만 색인 (운영과 같은 조건)")
    ap.add_argument("--show-misses", action="store_true")
    args = ap.parse_args(argv)

    embedder = get_embedder(args.embedder)
    chunks = collect_chunks(include_unreviewed=not args.reviewed_only)
    searcher = HybridSearcher.in_memory(chunks, embedder)
    cases = load_cases()
    print(
        f"임베딩 {embedder.name} · 문서 {len({c.doc_id for c in chunks})}개 · 청크 {len(chunks)}개 · 질문 {len(cases)}개"
    )

    results = {mode: evaluate(searcher, cases, mode) for mode in MODES}
    print(f"{'방식':<8}{'Recall@5':>10}{'MRR':>8}")
    for r in results.values():
        print(f"{r.mode:<8}{r.recall:>10.3f}{r.mrr:>8.3f}")

    if args.show_misses:
        for case, docs in results["hybrid"].misses:
            print(
                f"- {case.id} {case.question}\n    정답 {case.answer} / 받은 결과 {', '.join(docs) or '(없음)'}"
            )

    ok = results["hybrid"].recall >= TARGET_RECALL
    print(f"hybrid Recall@5 {'통과' if ok else '미달'} (목표 {TARGET_RECALL})")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

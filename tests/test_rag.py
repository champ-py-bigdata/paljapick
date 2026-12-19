"""하이브리드 검색·색인 (design.md 5장). LLM·임베딩 API를 부르지 않는다 (hashing 임베딩)."""

from pathlib import Path
from textwrap import dedent

import numpy as np
import pytest
from django.core.management import call_command

from evals.retrieval import TARGET_RECALL, evaluate, load_cases
from rag.embeddings import HashingEmbedder, get_embedder
from rag.ingest import build_index, collect_chunks
from rag.knowledge import Chunk
from rag.models import KnowledgeChunk
from rag.search import HybridSearcher, get_searcher, saju_doc_ids
from rag.tokenizer import tokenize


def _chunk(doc_id, heading, text, categories=("SELF",), tags=()):
    return Chunk(doc_id, doc_id, heading, text, "ten_god", tuple(categories), tuple(tags))


def _doc(root: Path, doc_id: str, body: str, reviewed: bool = True, categories: str = "[MONEY]"):
    meta = f"""
        id: {doc_id}
        title: {doc_id}
        type: ten_god
        categories: {categories}
        tags: [시험]
        reviewed: {"true" if reviewed else "false"}
        updated: 2026-12-13
    """
    (root / f"{doc_id}.md").write_text(f"---\n{dedent(meta).strip()}\n---\n{body}", encoding="utf-8")


def _body(*sections):
    return "\n\n".join(f"## {h}\n{t * 60}" for h, t in sections)


# ── 토큰화 ──────────────────────────────────────────────────────────────
def test_tokenizer_keeps_domain_terms_and_expands_groups():
    tokens = tokenize("나는 왜 재성이 없어?")
    assert "재성" in tokens  # 사용자 사전이 없으면 "재/성"으로 잘린다
    assert {"편재", "정재"} <= set(tokens)
    assert "왜" not in tokens


# ── 임베딩 ──────────────────────────────────────────────────────────────
def test_hashing_embedder_is_normalized_and_deterministic():
    e = HashingEmbedder()
    a, b, c = e.embed(["편재는 움직이는 돈", "편재는 움직이는 돈", "물 기운과 겨울"])
    assert np.isclose(np.linalg.norm(a), 1.0)
    assert np.allclose(a, b)
    assert a @ b > a @ c


def test_get_embedder_without_key_is_hashing(monkeypatch):
    monkeypatch.delenv("RAG_EMBEDDER", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert get_embedder().name == HashingEmbedder.name
    with pytest.raises(ValueError):
        get_embedder("nope")


# ── 검색 ────────────────────────────────────────────────────────────────
def test_saju_doc_ids_only_present_elements():
    ids = saju_doc_ids({"편재": 20.0, "정관": 0.0}, {"목": 30.0, "수": 0})
    assert ids == {"tengod-pyeonjae", "element-mok"}


def test_boosts_and_per_doc_limit():
    chunks = [_chunk("doc-a", f"구역{i}", "재물 이야기 " * 10, categories=("MONEY",)) for i in range(4)]
    chunks += [_chunk("doc-b", "구역", "재물 이야기 " * 10, categories=("LOVE",))]
    searcher = HybridSearcher.in_memory(chunks, HashingEmbedder())

    hits = searcher.search("재물", categories=["LOVE"], k=5)
    assert [h.doc_id for h in hits].count("doc-a") == 2  # 한 문서에서 최대 2조각
    assert hits[0].doc_id == "doc-b" and "category" in hits[0].boosts

    hits = searcher.search("재물", saju_docs={"doc-a"}, k=1)
    assert hits[0].doc_id == "doc-a" and hits[0].boosts == ("saju",)


def test_modes_and_empty_index():
    searcher = HybridSearcher.in_memory(
        [_chunk("doc-a", "정의", "편재는 유동 자산이다 " * 5)], HashingEmbedder()
    )
    for mode in ("hybrid", "vector", "bm25"):
        assert searcher.search("편재", mode=mode)[0].doc_id == "doc-a"
    assert HybridSearcher.in_memory([], HashingEmbedder()).search("편재") == []


# ── 평가 (M2 완료 기준) ──────────────────────────────────────────────────
def test_retrieval_eval_meets_target():
    """평가셋 30문항의 hybrid Recall@5 ≥ 0.8. 키 없는 hashing 임베딩 기준 (OpenAI는 더 높아야 한다)."""
    cases = load_cases()
    assert len(cases) >= 30 and len({c.id for c in cases}) == len(cases)
    chunks = collect_chunks(include_unreviewed=True)
    doc_ids = {c.doc_id for c in chunks}
    assert all(c.gold <= doc_ids for c in cases), "평가셋 정답이 없는 문서를 가리킨다"

    result = evaluate(HybridSearcher.in_memory(chunks, HashingEmbedder()), cases)
    assert result.recall >= TARGET_RECALL, [c.id for c, _ in result.misses]


# ── 색인 (DB) ───────────────────────────────────────────────────────────
@pytest.mark.django_db
def test_build_index_is_incremental(tmp_path):
    e = HashingEmbedder()
    _doc(tmp_path, "tengod-aa", _body(("한 줄 정의", "편재 "), ("성향", "활동 ")))
    _doc(tmp_path, "tengod-bb", _body(("한 줄 정의", "정재 ")), reviewed=False)

    r = build_index(e, root=tmp_path)
    assert (r.docs, r.chunks, r.embedded, r.deleted) == (1, 2, 2, 0)  # 검수 전 문서는 빠진다
    assert set(KnowledgeChunk.objects.values_list("key", flat=True)) == {
        "tengod-aa#한 줄 정의",
        "tengod-aa#성향",
    }

    r = build_index(e, root=tmp_path)
    assert (r.embedded, r.unchanged) == (0, 2)  # 바뀐 것이 없으면 다시 임베딩하지 않는다

    _doc(tmp_path, "tengod-aa", _body(("한 줄 정의", "편재 바뀜 ")))
    r = build_index(e, root=tmp_path)
    assert (r.chunks, r.embedded, r.deleted) == (1, 1, 1)

    hits = get_searcher(e).search("편재 바뀜")
    assert hits[0].doc_id == "tengod-aa"


@pytest.mark.django_db
def test_build_index_refuses_invalid_docs(tmp_path):
    from rag.ingest import KnowledgeInvalid

    _doc(tmp_path, "tengod-aa", "## 성향\n짧다")
    with pytest.raises(KnowledgeInvalid):
        build_index(HashingEmbedder(), root=tmp_path)
    assert not KnowledgeChunk.objects.exists()


@pytest.mark.django_db
def test_index_and_search_commands(capsys):
    call_command("index_knowledge", "--embedder", "hashing", "--include-unreviewed")
    out = capsys.readouterr().out
    assert "문서 31개" in out

    call_command(
        "search_knowledge", "재성이 없으면 돈복이 없나요", "--embedder", "hashing", "--category", "MONEY"
    )
    out = capsys.readouterr().out
    first = out.splitlines()[0]
    assert first.startswith("1. ") and "재성" in first  # 금전 가이드의 "재성이 없거나 약할 때" 또는 재성 문서


@pytest.mark.django_db
def test_index_command_if_possible_does_not_fail(monkeypatch, capsys):
    def boom(*a, **kw):
        raise RuntimeError("API down")

    monkeypatch.setattr("rag.management.commands.index_knowledge.build_index", boom)
    call_command("index_knowledge", "--embedder", "hashing", "--if-possible")
    assert "이전 색인을 그대로 쓴다" in capsys.readouterr().err


# ── 카테고리 가이드 고정 · 종류 빼기 (2026-12-20) ─────────────────────────
def _typed(doc_id, heading, text, type_, categories):
    return Chunk(doc_id, doc_id, heading, text, type_, tuple(categories), ())


def test_pin_guide_adds_category_guide_when_missing():
    chunks = [_typed(f"doc-{i}", "구역", "사람 이야기 " * 10, "ten_god", ("LOVE",)) for i in range(6)]
    chunks += [
        _typed("guide-self", "한 줄 정의", "성격 자아성찰 " * 10, "guide", ("SELF",)),
        _typed("guide-self", "사주에서 보는 것", "일간 십성 " * 10, "guide", ("SELF",)),
    ]
    searcher = HybridSearcher.in_memory(chunks, HashingEmbedder())
    plain = searcher.search("사람", categories=["SELF"], k=5)
    assert "guide-self" not in {h.doc_id for h in plain}
    pinned = searcher.search("사람", categories=["SELF"], k=5, pin_guide=True)
    assert len(pinned) == 5 and pinned[-1].doc_id == "guide-self" and "guide" in pinned[-1].boosts


def test_exclude_types_drops_compat():
    chunks = [
        _typed("compat-overview", "올해 두 사람에게", "올해 운세 " * 10, "compat", ("LOVE",)),
        _typed("luck-seun", "세운을 읽는 법", "올해 운세 " * 10, "luck", ("FUTURE",)),
    ]
    searcher = HybridSearcher.in_memory(chunks, HashingEmbedder())
    assert "compat-overview" in {h.doc_id for h in searcher.search("올해 운세", k=5)}
    hits = searcher.search("올해 운세", k=5, exclude_types={"compat"})
    assert [h.doc_id for h in hits] == ["luck-seun"]

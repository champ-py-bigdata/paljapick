"""지식 문서 형식 검사 (rag.knowledge). DB를 쓰지 않는다."""

from pathlib import Path
from textwrap import dedent

from rag.knowledge import (
    KNOWLEDGE_DIR,
    doc_files,
    index_chunks,
    load_doc,
    load_docs,
    validate_all,
    validate_doc,
)

SECTION = "가" * 120  # 구역 길이 하한(40자)과 상한(900자) 사이


def write(tmp: Path, name: str, meta: str, body: str | None = None) -> Path:
    body = body if body is not None else f"## 한 줄 정의\n{SECTION}\n\n## 성향\n{SECTION}\n"
    p = tmp / name
    p.write_text(f"---\n{dedent(meta).strip()}\n---\n{body}", encoding="utf-8")
    return p


GOOD = """
    id: tengod-test
    title: 시험(試驗)
    type: ten_god
    categories: [MONEY]
    tags: [재물]
    reviewed: true
    updated: 2026-12-12
"""


def test_every_knowledge_doc_is_valid():
    problems = validate_all(load_docs())
    assert problems == {}, "\n".join(f"{p}: {e}" for p, es in problems.items() for e in es)


def test_template_and_readme_are_not_docs():
    names = {p.name for p in doc_files(KNOWLEDGE_DIR)}
    assert "_template.md" not in names and "README.md" not in names


def test_good_doc_passes(tmp_path):
    assert validate_doc(load_doc(write(tmp_path, "tengod-test.md", GOOD))) == []


def test_missing_and_unknown_fields(tmp_path):
    meta = GOOD.replace("    reviewed: true\n", "") + "    author: me\n"
    errs = validate_doc(load_doc(write(tmp_path, "tengod-test.md", meta)))
    assert any("`reviewed`가 없다" in e for e in errs)
    assert any("알 수 없는 머리말 항목: author" in e for e in errs)


def test_id_must_match_file_name(tmp_path):
    errs = validate_doc(load_doc(write(tmp_path, "other-name.md", GOOD)))
    assert any("파일 이름" in e for e in errs)


def test_bad_type_category_and_reviewed(tmp_path):
    meta = GOOD.replace("ten_god", "essay").replace("[MONEY]", "[MONEY, LUCK]").replace("true", '"yes"')
    errs = validate_doc(load_doc(write(tmp_path, "tengod-test.md", meta)))
    assert any("type `essay`" in e for e in errs)
    assert any("없는 카테고리: LUCK" in e for e in errs)
    assert any("reviewed는 true 또는 false" in e for e in errs)


def test_body_rules(tmp_path):
    body = f"머리글\n\n## 성향\n짧다\n\n## 성향\n{'나' * 1000}\n"
    errs = validate_doc(load_doc(write(tmp_path, "tengod-test.md", GOOD, body)))
    assert any("첫 `##` 제목 앞에 글이 있다" in e for e in errs)
    assert any("첫 구역은 `## 한 줄 정의`" in e for e in errs)
    assert any("너무 짧다" in e for e in errs)
    assert any("너무 길다" in e for e in errs)
    assert any("두 번 나온다" in e for e in errs)


def test_duplicate_ids_and_missing_related(tmp_path):
    a = tmp_path / "a"
    a.mkdir()
    write(a, "tengod-test.md", GOOD + "    related: [element-nowhere]\n")
    b = tmp_path / "b"
    b.mkdir()
    write(b, "tengod-test.md", GOOD)
    problems = validate_all(load_docs(tmp_path))
    joined = " ".join(e for es in problems.values() for e in es)
    assert "id `tengod-test`가" in joined
    assert "related에 없는 문서: element-nowhere" in joined


def test_only_reviewed_docs_become_chunks(tmp_path):
    write(tmp_path, "tengod-test.md", GOOD + "    aliases: [시험성]\n")
    write(tmp_path, "tengod-draft.md", GOOD.replace("tengod-test", "tengod-draft").replace("true", "false"))
    chunks = index_chunks(load_docs(tmp_path))
    assert {c.doc_id for c in chunks} == {"tengod-test"}
    assert [c.heading for c in chunks] == ["한 줄 정의", "성향"]
    assert chunks[0].categories == ("MONEY",) and chunks[0].tags == ("재물", "시험성")

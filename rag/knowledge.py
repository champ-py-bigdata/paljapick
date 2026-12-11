"""지식 문서(knowledge/*.md)를 읽고 형식을 검사한다. Django에 의존하지 않는다.

형식은 docs/design.md 5.2, 쓰는 법은 knowledge/README.md에 있다.
CI는 tests/test_knowledge.py로 모든 문서를 검사한다. 로컬에서는 `python -m rag.knowledge`.
"""

from __future__ import annotations

import datetime as dt
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import frontmatter

from core.categories import CATEGORY_KEYS

KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "knowledge"

DOC_TYPES = {
    "ten_god": "십성",
    "element": "오행",
    "strength": "신강·신약",
    "relation": "합·충",
    "luck": "대운·세운",
    "guide": "카테고리별 해석 가이드",
    "compat": "궁합",
    "unseong": "12운성 (M5 여유 시)",
    "sinsal": "신살 (M5 여유 시)",
}

REQUIRED_FIELDS = ("id", "title", "type", "categories", "tags", "reviewed", "updated")
OPTIONAL_FIELDS = ("related", "aliases", "sources")
FIRST_SECTION = "한 줄 정의"

# 청크 = `##` 구역 하나. 너무 짧으면 검색에 걸려도 쓸 내용이 없고, 너무 길면 엉뚱한 내용이 섞인다.
# 목표는 300~600자, 아래는 검사에서 막는 한계다.
SECTION_MIN_CHARS = 40
SECTION_MAX_CHARS = 900

ID_PATTERN = re.compile(r"^[a-z]+(-[a-z0-9]+)+$")
SECTION_HEADING = re.compile(r"^## +(.+?)\s*$", re.MULTILINE)


@dataclass(frozen=True)
class Section:
    heading: str
    text: str  # 제목 아래 본문 (### 소제목 포함)


@dataclass
class KnowledgeDoc:
    path: Path
    meta: dict
    sections: list[Section] = field(default_factory=list)
    preamble: str = ""  # 첫 `##` 앞에 있는 글 (비어 있어야 한다)

    @property
    def id(self) -> str:
        return str(self.meta.get("id", ""))

    @property
    def reviewed(self) -> bool:
        return self.meta.get("reviewed") is True


@dataclass(frozen=True)
class Chunk:
    """검색 단위. M2의 인덱싱 스크립트가 이 값을 그대로 넣는다."""

    doc_id: str
    title: str
    heading: str
    text: str
    type: str
    categories: tuple[str, ...]
    tags: tuple[str, ...]


def split_sections(body: str) -> tuple[str, list[Section]]:
    matches = list(SECTION_HEADING.finditer(body))
    if not matches:
        return body.strip(), []
    preamble = body[: matches[0].start()].strip()
    sections = []
    for m, nxt in zip(matches, [*matches[1:], None], strict=True):
        end = nxt.start() if nxt else len(body)
        sections.append(Section(heading=m.group(1), text=body[m.end() : end].strip()))
    return preamble, sections


def doc_files(root: Path = KNOWLEDGE_DIR) -> list[Path]:
    """`_`로 시작하는 파일(템플릿)과 README는 문서가 아니다."""
    return sorted(p for p in root.rglob("*.md") if not p.name.startswith("_") and p.name != "README.md")


def load_doc(path: Path) -> KnowledgeDoc:
    post = frontmatter.load(path)
    preamble, sections = split_sections(post.content)
    return KnowledgeDoc(path=path, meta=dict(post.metadata), sections=sections, preamble=preamble)


def load_docs(root: Path = KNOWLEDGE_DIR) -> list[KnowledgeDoc]:
    return [load_doc(p) for p in doc_files(root)]


def _str_list(value) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) and v.strip() for v in value)


def validate_doc(doc: KnowledgeDoc) -> list[str]:
    """문서 하나의 형식 오류. 다른 문서를 봐야 하는 검사(id 중복, related)는 validate_all에서 한다."""
    errors: list[str] = []
    meta = doc.meta

    for key in REQUIRED_FIELDS:
        if key not in meta:
            errors.append(f"머리말에 `{key}`가 없다")
    unknown = set(meta) - set(REQUIRED_FIELDS) - set(OPTIONAL_FIELDS)
    if unknown:
        errors.append(f"알 수 없는 머리말 항목: {', '.join(sorted(unknown))}")

    doc_id = meta.get("id")
    if "id" in meta:
        if not isinstance(doc_id, str) or not ID_PATTERN.match(doc_id):
            errors.append(f"id `{doc_id}`는 영문 소문자와 하이픈만 쓴다 (예: tengod-pyeonjae)")
        elif doc_id != doc.path.stem:
            errors.append(f"id `{doc_id}`와 파일 이름 `{doc.path.name}`이 다르다")

    if "title" in meta and not (isinstance(meta["title"], str) and meta["title"].strip()):
        errors.append("title이 비어 있다")
    if "type" in meta and meta["type"] not in DOC_TYPES:
        errors.append(f"type `{meta['type']}`은 {', '.join(DOC_TYPES)} 중 하나여야 한다")
    if "categories" in meta:
        cats = meta["categories"]
        if not _str_list(cats) or not cats:
            errors.append("categories는 카테고리 키 목록이다 (예: [MONEY, CAREER])")
        else:
            bad = [c for c in cats if c not in CATEGORY_KEYS]
            if bad:
                errors.append(f"없는 카테고리: {', '.join(bad)}")
    if "tags" in meta and (not _str_list(meta["tags"]) or not meta["tags"]):
        errors.append("tags는 검색어 목록이다 (한 개 이상)")
    if "reviewed" in meta and not isinstance(meta["reviewed"], bool):
        errors.append("reviewed는 true 또는 false다")
    if "updated" in meta and not isinstance(meta["updated"], dt.date):
        errors.append("updated는 날짜다 (예: 2026-12-12)")
    for key in OPTIONAL_FIELDS:
        if key in meta and not _str_list(meta[key]):
            errors.append(f"{key}는 문자열 목록이다")

    if doc.preamble:
        errors.append("첫 `##` 제목 앞에 글이 있다 (모든 본문은 `##` 구역 안에 둔다)")
    if not doc.sections:
        errors.append("`##` 구역이 하나도 없다")
    elif doc.sections[0].heading != FIRST_SECTION:
        errors.append(f"첫 구역은 `## {FIRST_SECTION}`이어야 한다")
    seen = set()
    for s in doc.sections:
        if s.heading in seen:
            errors.append(f"`## {s.heading}` 구역이 두 번 나온다")
        seen.add(s.heading)
        n = len(s.text)
        if n < SECTION_MIN_CHARS:
            errors.append(f"`## {s.heading}` 구역이 너무 짧다 ({n}자, {SECTION_MIN_CHARS}자 이상)")
        elif n > SECTION_MAX_CHARS:
            errors.append(f"`## {s.heading}` 구역이 너무 길다 ({n}자, {SECTION_MAX_CHARS}자 이하로 나눈다)")
    return errors


def validate_all(docs: list[KnowledgeDoc]) -> dict[str, list[str]]:
    """파일 경로 → 오류 목록. 오류가 없는 파일은 빠진다."""
    problems: dict[str, list[str]] = {}
    ids: dict[str, Path] = {}
    for doc in docs:
        errs = validate_doc(doc)
        if doc.id in ids:
            errs.append(f"id `{doc.id}`가 {ids[doc.id].name}에도 있다")
        ids.setdefault(doc.id, doc.path)
        if errs:
            problems[str(doc.path)] = errs
    for doc in docs:
        missing = [r for r in doc.meta.get("related") or [] if r not in ids]
        if missing:
            problems.setdefault(str(doc.path), []).append(f"related에 없는 문서: {', '.join(missing)}")
    return problems


def index_chunks(docs: list[KnowledgeDoc]) -> list[Chunk]:
    """검색에 넣을 청크. 검수한(reviewed: true) 문서만 넣는다."""
    return [
        Chunk(
            doc_id=doc.id,
            title=str(doc.meta["title"]),
            heading=s.heading,
            text=s.text,
            type=str(doc.meta["type"]),
            categories=tuple(doc.meta["categories"]),
            tags=tuple(doc.meta["tags"]) + tuple(doc.meta.get("aliases") or ()),
        )
        for doc in docs
        if doc.reviewed
        for s in doc.sections
    ]


def main() -> int:
    docs = load_docs()
    problems = validate_all(docs)
    for path, errs in problems.items():
        print(path)
        for e in errs:
            print(f"  - {e}")
    reviewed = sum(d.reviewed for d in docs)
    print(f"문서 {len(docs)}개 (검수 {reviewed}개), 오류 있는 문서 {len(problems)}개")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

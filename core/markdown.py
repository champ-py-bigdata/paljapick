"""LLM 답변·지식 문서 마크다운 → 안전한 HTML (서버에서 렌더링).

platform.md는 브라우저에서 `marked` + `DOMPurify`로 렌더링하기로 했다. 지금은 비스트리밍 경로라 서버에서
`markdown-it-py`로 렌더링한다. 외부 스크립트를 내려받지 않아도 되고, 안전 규칙을 한곳에서 시험할 수 있다.
M4 SSE에서 문장 단위로 내보낼 때 브라우저 렌더링으로 옮길지 다시 정한다. (platform.md 6장에 기록)

안전 규칙
- 원시 HTML을 끈다 (`html: False`): `<script>`·`<img onerror>` 같은 글은 글자 그대로 보인다.
- 링크·이미지·자동 링크를 끈다: LLM이 만든 주소로 사용자를 보내거나 추적 이미지를 불러오지 않게.
- 답변 속 `[n]` 인용은 근거 카드로 가는 버튼으로 바꾼다 (이미 이스케이프된 본문에서 숫자만 고른다).
"""

from __future__ import annotations

import re

from markdown_it import MarkdownIt

_md = MarkdownIt(
    "commonmark", {"html": False, "linkify": False, "typographer": False, "breaks": True}
).disable(["link", "image", "autolink", "html_inline", "html_block", "reference"])
_CITE = re.compile(r"\[(\d{1,2})\]")


def render(text: str, *, citations: bool = True) -> str:
    html = _md.render(text or "")
    if citations:
        html = _CITE.sub(
            r'<button type="button" class="cite" data-cite="\1" aria-label="근거 \1 보기">\1</button>', html
        )
    return html

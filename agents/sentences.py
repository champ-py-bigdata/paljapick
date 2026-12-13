"""스트리밍 답변의 문장 버퍼 (agents.md 6장).

LLM 토큰을 모으다가 문장이 끝나면 그 문장을 내준다. Counselor는 문장마다 Verifier 규칙을 돌려 통과·교정한 문장만
화면으로 보낸다 (이미 보낸 문장은 되돌릴 수 없으므로).

**토큰이 어디서 잘려 들어와도 같은 문장이 나와야 한다** (agents.md 9장, `tests/test_sentences.py`가 무작위 분할로 확인).
그래서 문장 끝 기호 뒤의 공백이 다 들어오고 **다음 글자가 보일 때** 문장을 자른다. 공백·줄바꿈은 앞 문장 끝에 붙여
내보내므로, 내보낸 조각을 그대로 이으면 원문과 똑같다 (마크다운 줄 구조가 유지된다).

문장 끝으로 보는 것
- `.` `?` `!` 뒤에 공백 — 단, 줄 첫머리의 목록 번호(`1. `)는 아니다. `3.5`처럼 공백이 없으면 아니다.
- 줄바꿈
- 위 두 경우(`.?!`·`요` 뒤 공백)라도 다음 글자가 `[`(인용 번호)이면 자르지 않는다.
- `요` 뒤에 공백 — 단, 어미로 끝나는 `요`만 ("좋아요 그리고"). "필요 없어요", "중요 포인트"의 `요`는 낱말의 일부라
  자르면 "병원 갈 필요 없어" 같은 위험 표현이 두 조각으로 나뉘어 검사를 빠져나간다. 그래서 `요` 앞 글자가 흔한 어미
  글자일 때만 자른다.
"""

from __future__ import annotations

import re

# 어미 "…요"의 앞 글자 (에요·예요·어요·아요·해요·세요·네요·게요·래요·군요·나요·가요·까요·데요·지요·고요·
# 거든요·걸요·니요·워요·와요·봐요·돼요·줘요·져요·쳐요·켜요·려요·여요·대요·내요·서요·써요·라요).
# 필요·중요·주요·수요·강요·개요·소요·동요처럼 낱말 끝인 "요"는 넣지 않는다.
_YO_ENDINGS = "에예어아해세네게래군나가까데지고든걸니워와봐돼줘져쳐켜려여대내서써라죠"
# 다음 글자가 "["이면 자르지 않는다: 프롬프트가 인용 번호를 문장 끝에 붙이게 해서("좋아요 [1].") 번호가 다음
# 조각으로 넘어가지 않게.
_BOUNDARY = re.compile(rf"(?:[.?!]|(?<=[{_YO_ENDINGS}])요)\s+(?=[^\s\[])|\n\s*(?=\S)")
_LIST_NUMBER = re.compile(r"[ \t]*\d{1,3}")


def _is_list_number(text: str, dot: int, line_start: bool) -> bool:
    """text[dot]의 "."이 줄 첫머리 목록 번호("1.")의 점인가. 버퍼 맨 앞이 줄 첫머리인지는 밖에서 알려 준다
    (앞 문장이 줄바꿈으로 끝났는지). 버퍼 맨 앞을 무조건 줄 첫머리로 보면, 조각을 나눠 넣을 때와 한 번에 넣을 때
    자르는 자리가 달라진다."""
    nl = text.rfind("\n", 0, dot)
    if nl < 0 and not line_start:
        return False
    return bool(_LIST_NUMBER.fullmatch(text, nl + 1, dot))


class SentenceBuffer:
    """`feed(조각)`은 이번에 끝난 문장 목록, `flush()`는 남은 글 (스트림이 끝났을 때)."""

    def __init__(self) -> None:
        self._buf = ""
        self._line_start = True  # 버퍼 맨 앞이 줄 첫머리인가

    def feed(self, chunk: str) -> list[str]:
        if not chunk:
            return []
        self._buf += chunk
        out, last = [], 0
        for m in _BOUNDARY.finditer(self._buf):
            if self._buf[m.start()] == "." and _is_list_number(self._buf, m.start(), self._line_start):
                continue
            out.append(self._buf[last : m.end()])
            last = m.end()
            self._line_start = "\n" in m.group()
        self._buf = self._buf[last:]
        return out

    def flush(self) -> str:
        rest, self._buf = self._buf, ""
        self._line_start = True
        return rest


class MarkerSplitter:
    """답변 본문과 구분자 뒤(추천 질문)를 나눈다. 구분자가 조각 경계에서 잘려 들어와도 본문으로 새지 않게,
    구분자의 앞부분일 수 있는 꼬리는 다음 조각이 올 때까지 붙잡아 둔다."""

    def __init__(self, marker: str) -> None:
        self.marker = marker
        self._held = ""
        self.found = False
        self.tail = ""  # 구분자 뒤 글 (추천 질문)

    def feed(self, chunk: str) -> str:
        """본문으로 내보낼 글."""
        if self.found:
            self.tail += chunk
            return ""
        text = self._held + chunk
        i = text.find(self.marker)
        if i >= 0:
            self.found = True
            self._held = ""
            self.tail = text[i + len(self.marker) :]
            return text[:i]
        keep = self._partial_marker_len(text)
        self._held = text[len(text) - keep :] if keep else ""
        return text[: len(text) - keep]

    def flush(self) -> str:
        rest, self._held = self._held, ""
        return rest

    def _partial_marker_len(self, text: str) -> int:
        for n in range(min(len(self.marker) - 1, len(text)), 0, -1):
            if text.endswith(self.marker[:n]):
                return n
        return 0

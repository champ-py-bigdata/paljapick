"""④ Counselor — 카테고리별 프롬프트(agents/prompts/counselor/*.yaml) + 사주 사실 + 근거로 답변을 쓴다.

- 공통 규칙(_base.yaml) 뒤에 카테고리 관점을 붙인다. Router가 카테고리를 2~3개 고르면 관점을 순서대로 이어 붙여
  한 번만 호출한다 (복합 질문 v1, agents.md 3장 ④).
- 답변 끝의 구분자 뒤는 추천 후속 질문으로 떼어 낸다 (스트리밍과 구조화 출력을 함께 쓰기 어려워서).
- 근거에 없는 인용 번호([7] 등)는 지운다. 근거 카드와 번호가 어긋나지 않게.
- Verifier가 재작성을 요청하면(rewrites > 0) 지적 사항을 붙여 다시 쓴다.
  재작성 호출이 실패하면(일시 오류·예산 소진) 첫 답변을 그대로 두고, Verifier가 엔진 값으로 고친다.
- F8 궁합: 함께 볼 사람을 불러왔고 질문이 그 사람에 관한 것이면(`route.about_partner`) 궁합 관점(compat.yaml)을
  붙이고 상대 사주·두 사주 비교를 함께 보낸다. 상대의 이름·생년월일은 보내지 않고 "상대"라고 부르게 한다.
- LLM 호출은 llm.gateway를 거친다 (재시도·대체 모델·메시지 예산).
- 스트리밍 경로(state["streaming"], v2 SSE)는 `_counsel_streaming`: 토큰을 문장 버퍼에 모아 문장마다 Verifier
  규칙으로 고친 뒤 내보낸다. 재작성은 없다.
"""

from __future__ import annotations

import logging
import re
import time

from langgraph.config import get_stream_writer

from agents.nodes._stage import emit_stage
from agents.nodes.verifier import EMPTY_AFTER_FIX
from agents.prompts import load_prompt
from agents.sentences import MarkerSplitter, SentenceBuffer
from agents.state import ConsultState, Fix
from agents.verify_rules import pair_from, verify_sentence
from llm import gateway

logger = logging.getLogger(__name__)

FALLBACK_REPLY = "지금은 답변을 만들 수 없어요. 잠시 후 다시 시도해 주세요."
NO_READING_REPLY = (
    "상담하려면 먼저 사주를 등록해 주세요. 내 사주 등록 화면에서 생년월일과 태어난 시간을 고르면 돼요."
)
SUGGESTION_MARKER = "<<추천 질문>>"
MAX_SUGGESTIONS = 3
CITATION = re.compile(r"[ \t]?\[(\d{1,2})\]")  # 앞 공백 한 칸까지: 번호를 지울 때 "있어요 ."처럼 남지 않게
# LLM에 보내는 사주 값. 이름·생년월일·성별 같은 개인 정보는 보내지 않는다 (해석에 필요 없음)
SAJU_FIELDS_FOR_LLM = {
    "day_master", "pillars", "pillar_ten_gods", "strength", "relations", "elements", "ten_gods", "config_line",
}  # fmt: skip
CATEGORY_FILES = {"LOVE", "MONEY", "CAREER", "HEALTH", "SELF", "MIND", "FUTURE", "DECIDE", "READING"}
# F8: LLM에 보내는 두 사주 비교 값. 상대 사주 번호와 Verifier 대조용 값은 보내지 않는다
COMPAT_FIELDS_FOR_LLM = {
    "day_masters", "day_master_flow", "day_master_bond", "partner_for_me", "me_for_partner", "relations",
    "complements", "shared", "seun", "partner_daeun", "notes",
}  # fmt: skip


def pair_context(state: ConsultState) -> dict | None:
    """F8: 질문이 불러온 사람에 관한 것이고(Router `about_partner`) 상대 사주·비교 결과가 있으면 프롬프트에 넣을 값.
    상대의 이름·생년월일·성별은 넣지 않는다 (내 사주와 같은 규칙)."""
    route, partner, compat = state.get("route"), state.get("partner"), state.get("compat")
    if not (route and route.about_partner and partner and compat):
        return None
    return {
        "relation": compat.relation,
        "partner": partner.model_dump(include=SAJU_FIELDS_FOR_LLM, exclude_none=True),
        "caveats": list(state.get("partner_caveats") or []),
        "compat": compat.model_dump(include=COMPAT_FIELDS_FOR_LLM, exclude_none=True),
    }


def build_messages(state: ConsultState) -> tuple[str, str, str]:
    """(system, user, 프롬프트 태그). 테스트와 평가에서 프롬프트를 그대로 보려고 따로 둔다."""
    base = load_prompt("counselor", "_base")
    route = state.get("route")
    categories = [c for c in ((route.categories if route else None) or []) if c in CATEGORY_FILES]
    categories = categories or [state["session_category"]]
    perspectives = [
        load_prompt("counselor", c.lower()).render("perspective") for c in dict.fromkeys(categories)
    ]

    pair = pair_context(state)
    tag = base.tag
    if pair:
        compat = load_prompt("counselor", "compat")
        perspectives.append(compat.render("perspective"))
        tag = f"{base.tag}+compat@v{compat.version}"

    saju = state.get("saju")
    luck = state.get("luck")
    saju_json = saju.model_dump(include=SAJU_FIELDS_FOR_LLM, exclude_none=True) if saju else None
    system = base.render(
        "system", perspectives=perspectives, risk_flags=list(route.risk_flags) if route else [], pair=pair
    )
    user = base.render(
        "user",
        saju=saju_json,
        pair=pair,
        luck=luck.model_dump(exclude_none=True) if luck else None,
        caveats=state.get("caveats") or [],
        evidence=state.get("evidence") or [],
        memories=state.get("memories") or [],
        history=state.get("history") or [],
        question=state["user_message"],
        time_text=route.time_ref.text if route and route.time_ref else "",
        suggestion_marker=SUGGESTION_MARKER,
    )
    verdict = state.get("verdict")
    if state.get("rewrites") and verdict and verdict.reasons:
        user += "\n\n[다시 쓰기] 이전 답변에서 고칠 점: " + "; ".join(verdict.reasons)
    return system, user, tag


def split_suggestions(text: str) -> tuple[str, list[str]]:
    body, _, tail = text.partition(SUGGESTION_MARKER)
    suggestions = [re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", line).strip() for line in tail.splitlines()]
    return body.strip(), [s for s in suggestions if s][:MAX_SUGGESTIONS]


def drop_bad_citations(text: str, n_evidence: int) -> str:
    return CITATION.sub(lambda m: m.group(0) if 1 <= int(m.group(1)) <= n_evidence else "", text)


def counselor(state: ConsultState) -> dict:
    emit_stage("counsel")
    if state.get("route") and state["route"].intent != "concept_question" and state.get("saju") is None:
        return {"answer": NO_READING_REPLY, "answer_model": "rule", "suggestions": []}
    if state.get("streaming"):
        return _counsel_streaming(state)

    system, user, tag = build_messages(state)
    base = load_prompt("counselor", "_base")
    try:
        reply = gateway.complete(
            system,
            user,
            tier=base.model_tier,
            temperature=base.temperature,
            max_tokens=base.max_tokens,
            label=tag,
        )
    except Exception:
        if state.get("rewrites") and state.get("answer"):
            logger.warning("counselor: 재작성 호출 실패 → 첫 답변을 두고 Verifier가 교정", exc_info=True)
            return {}
        logger.exception("counselor: LLM failed")
        return {"answer": FALLBACK_REPLY, "answer_model": "fallback", "suggestions": []}

    body, suggestions = split_suggestions(reply.text)
    body = drop_bad_citations(body, len(state.get("evidence") or []))
    return {
        "answer": body or FALLBACK_REPLY,
        "answer_model": f"{reply.model} {tag}".strip(),
        "suggestions": suggestions,
    }


def _counsel_streaming(state: ConsultState) -> dict:
    """스트리밍 경로 (v2 SSE, agents.md 6장): 토큰 → 구분자 분리 → 문장 버퍼 → 문장마다 Verifier 규칙 → 화면.

    - 검사를 통과했거나 엔진 값으로 고친 문장만 `{"type": "sentence"}`로 내보낸다. 고친·뺀 기록은 `{"type": "fix"}`
      (관리자·개발 화면용)와 상태의 `fixes`에 남긴다. LLM 재작성은 없다 (이미 보낸 문장을 되돌릴 수 없다).
    - 메시지 시간 상한(20초)에 닿거나 첫 조각 뒤에 연결이 끊기면, 지금까지 나온 문장으로 마무리한다.
    - 첫 조각 전에 실패하면(재시도·대체 모델 뒤에도) 안내 문구 하나를 문장으로 보낸다.
    """
    write = _writer()
    system, user, tag = build_messages(state)
    base = load_prompt("counselor", "_base")
    saju, luck, caveats = state.get("saju"), state.get("luck"), state.get("caveats") or []
    pair = pair_from(state)  # F8: 상대에 관한 문장은 상대 사주로 대조한다
    n_evidence = len(state.get("evidence") or [])

    splitter, buffer = MarkerSplitter(SUGGESTION_MARKER), SentenceBuffer()
    out: list[str] = []
    fixes: list[Fix] = []
    started = time.monotonic()
    first_ms: int | None = None

    def emit(piece: str) -> None:
        nonlocal first_ms
        line_start = not out or out[-1].endswith("\n")
        fixed, violations = verify_sentence(
            drop_bad_citations(piece, n_evidence), saju, luck, caveats, line_start=line_start, pair=pair
        )
        for v in violations:
            fix = Fix(kind=v.kind, before=v.sentence, after=v.after)
            fixes.append(fix)
            write({"type": "fix", "fix": fix.model_dump()})
        if fixed.strip() or (fixed and out):  # 맨 앞의 빈 줄은 내보내지 않는다
            out.append(fixed)
            if first_ms is None and fixed.strip():
                first_ms = int((time.monotonic() - started) * 1000)
            write({"type": "sentence", "text": fixed})

    text_stream = gateway.stream(
        system,
        user,
        tier=base.model_tier,
        temperature=base.temperature,
        max_tokens=base.max_tokens,
        label=tag,
    )
    cut = None
    try:
        for chunk in text_stream:
            for sentence in buffer.feed(splitter.feed(chunk)):
                emit(sentence)
    except Exception:
        if not out:
            logger.exception("counselor(stream): LLM failed before the first sentence")
            write({"type": "sentence", "text": FALLBACK_REPLY})
            return {
                "answer": FALLBACK_REPLY,
                "answer_model": "fallback",
                "suggestions": [],
                "fixes": fixes,
                "stream": _stats(0, None, "error"),
            }
        logger.exception("counselor(stream): failed mid-answer → 지금까지 나온 문장으로 마무리")
        cut = "error"
    cut = cut or text_stream.cut_reason
    # 끝까지 받았거나 본문이 이미 끝났으면(구분자를 봤으면) 남은 글을 마저 내보낸다. 중간에 끊겼으면 끝나지 않은
    # 문장 조각("…이에요. 뒷")은 버린다 — "지금까지 나온 문장으로 마무리" (agents.md 7장)
    if not cut or (splitter.found and cut != "error"):
        for sentence in buffer.feed(splitter.flush()):
            emit(sentence)
        if rest := buffer.flush():
            emit(rest)

    answer = "".join(out).strip()
    if cut:
        logger.warning("counselor(stream): cut (%s) after %d pieces", cut, len(out))
    if not answer:  # 모든 문장이 빠졌거나 빈 답변
        answer = EMPTY_AFTER_FIX
        write({"type": "sentence", "text": answer})
    # 끊긴 답변의 추천 질문은 잘렸을 수 있으므로 쓰지 않는다
    suggestions = (
        split_suggestions(SUGGESTION_MARKER + splitter.tail)[1] if splitter.found and not cut else []
    )
    return {
        "answer": answer,
        "answer_model": f"{text_stream.model or 'fallback'} {tag}".strip(),
        "suggestions": suggestions,
        "fixes": fixes,
        "stream": _stats(len(out), first_ms, cut),
    }


def _stats(pieces: int, first_ms: int | None, cut: str | None) -> dict:
    """실행 기록용: Counselor가 시작해서 첫 문장을 내보내기까지 걸린 시간, 내보낸 조각 수, 끊긴 이유."""
    return {"pieces": pieces, "counsel_first_ms": first_ms, "cut": cut}


def _writer():
    try:
        return get_stream_writer()
    except RuntimeError:  # 그래프 밖에서 노드를 직접 부를 때 (단위 테스트)
        return lambda _event: None

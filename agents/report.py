"""F6 상담 리포트 — 상담 대화를 네 칸으로 정리한다 (features.md F6 고도화).

1. 고민 한 줄 요약 (`concern`)
2. 사주에서 본 핵심 포인트와 근거 (`points`). 근거는 상담 때 답변 아래에 보여 준 근거 카드(F4)를 다시 쓴다.
   LLM은 번호만 고르고, 카드 문구는 저장된 카드에서 그대로 가져온다. 없는 번호는 버린다.
3. 시기별 조언 (`timing`). 대화에 나온 시기만 쓴다.
4. 이번 주 실천 과제 2~3개 (`actions`)

소형 모델 구조화 출력 한 번. 상담 답변과 같은 위험 표현 규칙(`check_safety`)으로 걸러, 고칠 수 있으면 고치고
아니면 그 항목을 뺀다. 같은 내용을 글(`to_markdown`)로도 만들어 복사·텍스트 저장·이메일 본문에 쓴다.
LLM을 쓸 수 없으면(CONSULT_MOCK=1) 대화와 근거 카드만으로 만든 규칙 리포트를 돌려준다 (실천 과제는 비운다).
"""

from __future__ import annotations

from dataclasses import dataclass

from django.utils import timezone
from pydantic import BaseModel

from agents.prompts import load_prompt
from agents.verify_rules import check_safety
from llm import gateway

MAX_MESSAGES = 30
USER_CHARS = 500
ASSISTANT_CHARS = 700  # 핵심 포인트를 뽑아야 해서 답변을 메모리(300자)보다 길게 넘긴다
MAX_EVIDENCE = 12
LIMITS = {"points": 3, "timing": 3, "actions": 3, "basis": 2}


class Point(BaseModel):
    text: str
    basis: list[int]


class Timing(BaseModel):
    when: str
    advice: str


class ReportOutput(BaseModel):
    """LLM 구조화 출력. OpenAI strict 모드라 기본값 없이 모든 칸을 받는다."""

    concern: str
    points: list[Point]
    timing: list[Timing]
    actions: list[str]


@dataclass
class Report:
    data: dict
    model: str

    @property
    def text(self) -> str:
        return to_markdown(self.data)


def _clip(text: str, n: int) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[: n - 1] + "…"


def evidence_from(rows) -> list[dict]:
    """상담 답변에 붙었던 근거 카드(사주 → 지식 순), 같은 카드는 한 번만."""
    seen, out = set(), []
    for cards in rows:
        cards = cards or {}
        for c in cards.get("saju") or []:
            item = {"kind": "saju", "label": c.get("label", ""), "desc": c.get("desc", "")}
            if item["label"] and ("saju", item["label"]) not in seen:
                seen.add(("saju", item["label"]))
                out.append(item)
        for c in cards.get("knowledge") or []:
            label = " · ".join(x for x in (c.get("title"), c.get("heading")) if x)
            item = {"kind": "knowledge", "label": label, "desc": _clip(c.get("summary", ""), 90)}
            if label and ("knowledge", label) not in seen:
                seen.add(("knowledge", label))
                out.append(item)
    return out[:MAX_EVIDENCE]


def _safe(text: str) -> str | None:
    """위험 표현은 고친 문장으로 바꾸고, 고칠 수 없으면 None (그 항목을 뺀다)."""
    text = " ".join((text or "").split())
    if not text:
        return None
    for v in check_safety(text):
        if v.after is None:
            return None
        text = text.replace(v.sentence, v.after)
    return text


def clean(out: ReportOutput, evidence: list[dict]) -> dict:
    points = []
    for p in out.points[: LIMITS["points"]]:
        text = _safe(p.text)
        if not text:
            continue
        idx = [i for i in dict.fromkeys(p.basis) if 1 <= i <= len(evidence)][: LIMITS["basis"]]
        points.append({"text": text, "basis": [evidence[i - 1] for i in idx]})
    timing = []
    for t in out.timing[: LIMITS["timing"]]:
        when, advice = " ".join(t.when.split()), _safe(t.advice)
        if when and advice:
            timing.append({"when": when, "advice": advice})
    actions = [a for a in (_safe(x) for x in out.actions[: LIMITS["actions"]]) if a]
    return {"concern": _safe(out.concern) or "", "points": points, "timing": timing, "actions": actions}


def rule_report(messages: list[dict], evidence: list[dict]) -> dict:
    """LLM 없이: 첫 질문을 고민으로, 근거 카드를 핵심 포인트로."""
    first = next((m["content"] for m in messages if m["role"] == "user"), "")
    points = [{"text": e["desc"] or e["label"], "basis": [e]} for e in evidence if e["kind"] == "saju"]
    return {"concern": _clip(first, 60), "points": points[: LIMITS["points"]], "timing": [], "actions": []}


def build(category: str, messages: list[dict], cards_rows) -> Report:
    """대화(`[{role, content}]`, 오래된 것부터)와 답변 카드로 리포트를 만든다. LLM이 실패하면 예외를 그대로 올린다."""
    messages = messages[-MAX_MESSAGES:]
    evidence = evidence_from(cards_rows)
    if not gateway.llm_enabled():
        return Report(rule_report(messages, evidence), "mock")
    context = {
        "today": timezone.localdate(),
        "category": category,
        "evidence": evidence,
        "messages": [
            {
                "role": m["role"],
                "content": _clip(m["content"], USER_CHARS if m["role"] == "user" else ASSISTANT_CHARS),
            }
            for m in messages
        ],
    }
    out, model = gateway.generate_structured(load_prompt("report", "write"), ReportOutput, **context)
    return Report(clean(out, evidence), model)


def to_markdown(data: dict) -> str:
    """리포트를 글로 (화면 복사·텍스트 저장·이메일 본문). 빈 칸은 제목째 뺀다."""
    parts = []
    if data.get("concern"):
        parts.append(f"## 고민\n{data['concern']}")
    if data.get("points"):
        lines = []
        for p in data["points"]:
            lines.append(f"- {p['text']}")
            for b in p.get("basis") or []:
                lines.append(
                    f"  - 근거: {b['label']} — {b['desc']}" if b.get("desc") else f"  - 근거: {b['label']}"
                )
        parts.append("## 사주에서 본 핵심\n" + "\n".join(lines))
    if data.get("timing"):
        parts.append("## 시기별 조언\n" + "\n".join(f"- {t['when']}: {t['advice']}" for t in data["timing"]))
    if data.get("actions"):
        parts.append(
            "## 이번 주 실천 과제\n" + "\n".join(f"{i}. {a}" for i, a in enumerate(data["actions"], 1))
        )
    return "\n\n".join(parts)

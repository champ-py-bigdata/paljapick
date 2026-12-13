"""F2 AI 한 줄 풀이 — 명식표 위에 올리는 한 문장 (features.md F2-5).

- 사람·계산 설정마다 LLM을 **한 번만** 부르고 `calc_json["oneliner"]`에 저장한다.
  캐시 키는 엔진 결과의 `engine_version + config_hash`에 프롬프트 버전을 더한 것이다.
  설정을 바꿔 다시 계산하거나 프롬프트를 고치면 새로 만든다.
- 상담 답변과 같은 사실·위험 표현 규칙(agents/verify_rules.py)으로 검사한다.
  틀린 일간 같은 값은 엔진 값으로 고치고, 고칠 수 없으면 버리고 규칙 문장을 쓴다.
- LLM을 쓸 수 없을 때(CONSULT_MOCK=1, 서비스 하루 상한, 호출 실패)는 엔진 사실만으로 만든 규칙 문장을 보여 준다.
  규칙 문장은 저장하지 않는다. 나중에 LLM을 쓸 수 있게 되면 그때 만든다.
- 일간 오행의 성향은 검수를 마친 지식 문서(색인된 `element-*`의 "성향" 구역)가 있으면 함께 넣는다.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from django.utils import timezone

from agents.nodes.saju_analyst import facts_for
from agents.prompts import load_prompt
from agents.verify_rules import apply_fixes, check_facts, check_safety
from core.models import SajuReading
from core.saju import ensure_analysis
from core.usage import record_usage, service_cap_reached
from llm import gateway
from saju_engine.tables import ELEMENT_HANJA, ELEMENTS, STEM_ELEMENT, STEM_KO

logger = logging.getLogger(__name__)

MAX_CHARS = 90
ELEMENT_DOC = {
    "목": "element-mok",
    "화": "element-hwa",
    "토": "element-to",
    "금": "element-geum",
    "수": "element-su",
}
KNOWLEDGE_CHARS = 400


@dataclass(frozen=True)
class OneLiner:
    text: str
    source: str  # "llm" | "rule"


def _prompt():
    return load_prompt("counselor", "oneliner")


def day_master_ko(stem: str) -> str:
    """庚 → 경금(庚金)"""
    element = STEM_ELEMENT[stem]
    return f"{STEM_KO[stem]}{element}({stem}{ELEMENT_HANJA[element]})"


def cache_key(raw: dict) -> str:
    return f"{raw.get('engine_version')}:{raw.get('config_hash')}:{_prompt().tag}"


def cached(reading: SajuReading, raw: dict | None) -> OneLiner | None:
    entry = (reading.calc_json or {}).get("oneliner") or {}
    if raw and entry.get("key") == cache_key(raw) and entry.get("text"):
        return OneLiner(personalize(reading, entry["text"]), "llm")
    return None


# 함께 볼 사람의 이름은 LLM에 보내지 않는다 (개인정보처리방침: 상담·풀이에 이름·생년월일을 보내지 않음).
# 프롬프트에는 "이분은"으로 쓰게 하고, 화면에 보여 줄 때 이름으로 바꾼다. 저장도 "이분은"으로 해서 이름을 바꿔도 맞다.
LLM_SUBJECT_OTHER = "이분은"


def personalize(reading: SajuReading, text: str) -> str:
    if reading.target_type == "SELF" or not reading.name:
        return text
    return text.replace("이분은", f"{reading.name}님은", 1).replace("이분", f"{reading.name}님", 1)


def _subject(reading: SajuReading) -> str:
    if reading.target_type == "SELF":
        return "당신은"
    name = reading.name or "이분"
    return f"{name}님은"


def rule_line(reading: SajuReading, raw: dict) -> OneLiner:
    """엔진 사실만으로 만든 문장. 해석은 넣지 않는다. 예: 당신은 경금(庚金) 일간, 신강한 사주예요. 화 기운이 많아요."""
    text = f"{_subject(reading)} {day_master_ko(raw['day_master'])} 일간"
    strength = raw.get("strength")
    text += f", {strength}한 사주예요." if strength in ("신강", "신약") else "이에요."
    elements = raw.get("elements") or {}
    strong = [e for e in ELEMENTS if elements.get(e, 0) >= 25]
    if strong:
        text += f" {'·'.join(strong)} 기운이 많아요."
    return OneLiner(text, "rule")


def _knowledge(element: str) -> str:
    """색인된(검수를 마친) 지식 문서의 "성향" 구역. 없으면 빈 글."""
    from rag.models import KnowledgeChunk

    chunk = (
        KnowledgeChunk.objects.filter(doc_id=ELEMENT_DOC[element], heading="성향")
        .values_list("text", flat=True)
        .first()
    )
    return (chunk or "")[:KNOWLEDGE_CHARS]


def _context(reading: SajuReading, raw: dict) -> dict:
    elements = raw.get("elements") or {}
    gods = sorted(((v, k) for k, v in (raw.get("ten_gods") or {}).items() if v > 0), reverse=True)[:3]
    dm = raw["day_master"]
    return {
        "subject": "당신은" if reading.target_type == "SELF" else LLM_SUBJECT_OTHER,
        "day_master_ko": day_master_ko(dm),
        "strength": raw.get("strength") or "알 수 없음",
        "elements": ", ".join(f"{e} {elements.get(e, 0):g}%" for e in ELEMENTS),
        "strong": "·".join(e for e in ELEMENTS if elements.get(e, 0) >= 25),
        "missing": "·".join(e for e in ELEMENTS if elements.get(e, 0) == 0),
        "ten_gods": ", ".join(k for _, k in gods),
        "knowledge": _knowledge(STEM_ELEMENT[dm]),
    }


def clean(text: str) -> str:
    """첫 줄만, 따옴표·마크다운·인용 번호를 빼고, 길면 문장 끝에서 자른다."""
    line = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
    line = re.sub(r"\[\d+\]", "", line)
    line = line.strip(" \"'“”‘’*#>-").strip()
    if len(line) > MAX_CHARS:
        cut = max(line.rfind(p, 0, MAX_CHARS) for p in ".!?요")
        line = line[: cut + 1] if cut > 20 else line[:MAX_CHARS].rstrip() + "…"
    return line


def checked(text: str, reading: SajuReading, raw: dict) -> str:
    """상담 답변과 같은 규칙으로 검사해, 고칠 수 있는 값은 엔진 값으로 고치고 고칠 수 없는 문장은 뺀다."""
    saju = facts_for(reading, raw)
    violations = check_facts(text, saju, None, list(raw.get("caveats") or [])) + check_safety(text)
    if violations:
        logger.info("oneliner: reading=%s violations=%s", reading.id, [v.reason for v in violations])
        text = apply_fixes(text, violations)
    return text.strip()


def _save(reading: SajuReading, raw: dict, text: str, model: str) -> None:
    reading.refresh_from_db(fields=["calc_json"])
    payload = dict(reading.calc_json or {})
    if (payload.get("raw") or {}).get("config_hash") != raw.get("config_hash"):
        return  # 그사이 설정이 바뀌어 다시 계산됐다. 옛 설정의 풀이는 저장하지 않는다.
    payload["oneliner"] = {
        "key": cache_key(raw),
        "text": text,
        "model": model,
        "created_at": timezone.now().isoformat(timespec="seconds"),
    }
    reading.calc_json = payload
    reading.save(update_fields=["calc_json"])


def get_oneliner(reading: SajuReading, *, generate: bool = True) -> OneLiner | None:
    """저장된 풀이가 있으면 그것을, 없으면 (generate=True일 때) LLM으로 만들어 저장한다.

    계산할 수 없는 사주면 None. generate=False면 저장된 풀이가 없을 때 None (화면이 나중에 따로 요청한다).
    LLM을 쓸 수 없으면 규칙 문장(저장하지 않음).
    """
    raw = ensure_analysis(reading)
    if not raw or not raw.get("day_master"):
        return None
    hit = cached(reading, raw)
    if hit:
        return hit
    if not gateway.llm_enabled() or service_cap_reached():
        return rule_line(reading, raw)
    if not generate:
        return None

    prompt = _prompt()
    with gateway.message_budget() as budget:
        try:
            reply = gateway.generate(prompt, **_context(reading, raw))
        except Exception:
            logger.exception("oneliner: LLM failed (reading=%s)", reading.id)
            return rule_line(reading, raw)
        finally:
            record_usage(budget.usage())

    text = checked(clean(reply.text), reading, raw)
    if not text:
        return rule_line(reading, raw)
    _save(reading, raw, text, f"{reply.model} {prompt.tag}")
    return OneLiner(personalize(reading, text), "llm")

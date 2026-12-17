"""비교 실험 1의 기준선 — 기존(v1.0) 단일 호출 상담 (design.md 9장).

    uv run python -m evals.scenarios --baseline --judge      # 기준선: v1 프롬프트로 LLM 한 번
    uv run python -m evals.scenarios --judge                 # 신규 파이프라인
    uv run python -m evals.compare <기준선.json> <신규.json>  # 두 결과를 한 표로

v1.0 태그의 `consult/services/prompts_consult.py`·`llm_openai.py`를 그대로 옮겼다 (프롬프트 문구는 고치지 않는다).
Router·근거 검색·Verifier·Guardrail 없이 주 모델을 한 번 부른다. 다른 점은 두 가지뿐이다.
- 사주 요약은 지금 엔진 값으로 채운다 (v1 엔진의 12신살은 지금 엔진에 없어 "-"). 두 방식이 같은 사주 사실을 받아야
  사실 일치율 차이가 "구조" 차이가 된다.
- 호출은 LLM 게이트웨이(`gateway.complete`)로 해서 요청 수·비용을 신규 파이프라인과 같은 방식으로 센다.
  v1과 같이 주 모델 · 온도 0.7 · 재시도 없음은 아니다 (게이트웨이 재시도 정책을 따른다).
"""

from __future__ import annotations

import time
from typing import Any

# ── v1.0 프롬프트 (원문 그대로) ─────────────────────────────────────────
V1_DEFAULT_SYSTEM = "너는 공손한 한국어 상담가다. 모르면 모른다고 말하고, 과장/단정은 피하라."

# fmt: off
CONSULT_SYSTEM = """
너는 한국어로 대화하는 '사주(명리) 상담 파트너'다.
• 말투: 친근하고 공손하지만 친구처럼 반말로. 과장/단정 금지, 근거·가정·한계를 분명히.
• 원칙: 사주(천간·지지·지장간·십성·오행 균형·12운성·12신살·신약/신강)를 현실 조언과 연결.
• 민감 주제(의학·법률·투자 등)는 조언 수준으로 제한하고 전문가 상담 권고.
• 길이: 핵심 위주 3~8문장(필요 시 확장). 목록은 과도하게 길지 않게.
"""

# ─────────────────────────────────────────────────────────────────────────────
# 카테고리별 베이스 템플릿
# ─────────────────────────────────────────────────────────────────────────────
TEMPLATES: dict[str, str] = {
    # ——— 기존 카테고리들 ———
    "love": (
        "【상담 주제: 연애/인간관계】\n"
        "■ 관점\n"
        "  - 재성(매력/끌림), 관성(헌신·책임), 식상(표현), 인성(안정감) 흐름과 도화·홍염·원진 등 신살을 함께 보세요.\n"
        "■ 체크리스트\n"
        "  1) 나의 기본 애정 스타일(직진형/관계형/거리두기 등)  2) 반복되는 패턴/트리거  3) 관계에서의 역할 밸런스\n"
        "■ 타임라인\n"
        "  - 3~6개월/1년 단위로 기회·조심 시기 요약(큰 흐름 + 한 문장 권고).\n"
        "■ 실행 팁\n"
        "  - 첫 메시지/만남 빈도/대화 주제 가이드처럼 바로 적용 가능한 팁 2~3개.\n"
        "사용자 질문: {question}\n"
    ),
    "money": (
        "【상담 주제: 금전/재물】\n"
        "■ 관점\n"
        "  - 재성(수입/현금흐름), 비겁(파트너십·경쟁), 관성(규율·리스크관리), 식상(생산성)을 중심으로 운성 시기와 함께.\n"
        "■ 체크리스트\n"
        "  1) 수입의 원천/다변화  2) 지출 패턴/누수  3) 리스크 허용도와 투자 태도  4) 단기/중기 목표(KPI)\n"
        "■ 타임라인\n"
        "  - 분기·반기·연 단위로 ‘확장/유지/보수’ 권고.\n"
        "■ 실행 팁\n"
        "  - 예산 카테고리/저축 자동화/지출 컷오프 등 바로 할 수 있는 2~3가지.\n"
        "사용자 질문: {question}\n"
    ),
    "career": (
        "【상담 주제: 진로/학업】\n"
        "■ 관점\n"
        "  - 식상(창의·실행), 관성(책임·조직 적합), 인성(학습/연구), 재성(성과/보상)을 직무 적합성과 연결.\n"
        "■ 체크리스트\n"
        "  1) 강점/약점 맵  2) 일 스타일(개인/협업/리더십)  3) 전환/도전 적기  4) 학습 루틴·증빙 전략\n"
        "■ 타임라인\n"
        "  - 3·6·12개월 마일스톤(KPI·증빙물·지원 타이밍) 제안.\n"
        "■ 실행 팁\n"
        "  - 포트폴리오/네트워킹/학습 주간 루틴 2~3가지.\n"
        "사용자 질문: {question}\n"
    ),
    "health": (
        "【상담 주제: 건강/생활습관】\n"
        "■ 관점\n"
        "  - 오행 불균형(목/화/토/금/수)과 12운성 흐름을 일상 루틴(수면·식습관·운동·스트레스)과 연결.\n"
        "■ 체크리스트\n"
        "  1) 에너지 기복/피로 트리거  2) 수면/식사/활동 밸런스  3) 회복·재충전 루틴\n"
        "■ 타임라인\n"
        "  - 4주/12주 단위 습관 구축(측정 지표: 수면/활동/기분 1~2개).\n"
        "■ 실행 팁\n"
        "  - 수면 위생/식사 타임/가벼운 운동 루틴 2~3가지(의학적 진단은 회피, 필요 시 전문의 권고).\n"
        "사용자 질문: {question}\n"
    ),
    "self": (
        "【상담 주제: 성격/자아성찰】\n"
        "■ 관점\n"
        "  - 십성(비견/겁재/식상/재성/관성/인성) 성향과 신강·신약, 12운성의 심리적 톤을 언어화.\n"
        "■ 체크리스트\n"
        "  1) 의사결정 스타일  2) 대인관계에서의 에너지 흐름  3) 스트레스 패턴/회복법  4) 성장 포인트\n"
        "■ 타임라인\n"
        "  - 분기별 자기점검 항목과 실험 과제(작은 행동 변화) 2~3개.\n"
        "■ 실행 팁\n"
        "  - 저널링/루틴/피드백 루프 설정 방법.\n"
        "사용자 질문: {question}\n"
    ),
    "mind": (
        "【상담 주제: 심리/감정관리】\n"
        "■ 관점\n"
        "  - 운성의 감정 기류 변화를 사주 성향과 연결(과민/둔감·회피/몰입 경향 등).\n"
        "■ 체크리스트\n"
        "  1) 감정 트리거  2) 회복 루틴  3) 대인 경계 설정  4) 안전장치(자가 체크 신호)\n"
        "■ 타임라인\n"
        "  - 4주/8주 실험 루프(마음챙김·운동·수면·노출 요법 등 비의학적 범위).\n"
        "■ 실행 팁\n"
        "  - 1~2개의 ‘즉시 실행’ 감정 다루기 스킬(호흡·리프레이밍 등).\n"
        "사용자 질문: {question}\n"
    ),
    "future": (
        "【상담 주제: 미래예측(1~3년)】\n"
        "■ 관점\n"
        "  - 대운/세운·월운을 큰 흐름으로 요약, 사건 예단은 피하고 ‘기회/리스크/준비’ 프레임.\n"
        "■ 체크리스트\n"
        "  1) 기회 창(확장/전환)  2) 리스크 창(보수/재정비)  3) 결단 포인트(근거 포함)\n"
        "■ 타임라인\n"
        "  - 분기/반기 로드맵(준비물/스킬/관계/자원).\n"
        "■ 실행 팁\n"
        "  - 준비 체크리스트 2~3개(증빙·네트워크·현금흐름 등).\n"
        "사용자 질문: {question}\n"
    ),
    "decide": (
        "【상담 주제: 결정도우미(A/B 비교)】\n"
        "■ 관점\n"
        "  - 십성/오행 밸런스와 운성 시기를 기준으로 A와 B의 ‘맞음/부담’ 포인트를 정량·정성 혼합 비교.\n"
        "■ 체크리스트\n"
        "  - 적합성(강점 활용), 리스크(회복 탄력), 타이밍(확장/보수), 필요 자원.\n"
        "■ 비교 포맷(간결)\n"
        "  - A: 장점/주의/시기  - B: 장점/주의/시기  - 최적 전략(조건부 권고)\n"
        "사용자 입력(선택지/조건): {question}\n"
    ),
    "reading": (
        "【상담 주제: 사주풀이(원국 해석)】\n"
        "■ 구성(반드시 이 순서)\n"
        "  1) 원국 요약: 일간·일지, 신강/신약 근거(월지 12운성·오행 분포·비겁/인성/식상/재성/관성 흐름).\n"
        "  2) 성향: 장점·약점 2~4개(십성 명시), 대인 스타일.\n"
        "  3) 재물/일/관계 포인트: 카테고리별 1~2문장 권고(과장 X, 근거 표기).\n"
        "  4) 신살/길성: 보유 항목과 해석(도화·천희·역마·화개·귀인·문창·괴강 등, 있으면만).\n"
        "  5) 지금-가까운 시기: 3~6개월 톤(확장/보수/휴식) 한 문장.\n"
        "  6) 실행 팁: 즉시 적용 2~3가지.\n"
        "■ 안내\n"
        "  - 이어서 ‘사주에 대해 궁금한 점’을 자유롭게 물어보면 Q&A로 계속 도와줄게.\n"
        "사용자 요청: {question}\n"
    ),
}
# fmt: on


# v1 build_consult_prompt의 작성 지시 · build_followup_prompt의 대화 지시 (원문 그대로)
FIRST_TURN_GUIDE = (
    "【작성 지시】\n"
    "1) 먼저 ‘사주 전반 특징’과 ‘현재 흐름’을 2~3문단으로 설명.\n"
    "2) 이어서 카테고리 관점 우선 포인트와 실행 팁을 2~4개 제시(즉시 적용 가능하게).\n"
    "3) 단정은 피하고, 근거(사주 항목 명시)와 한계를 분명히.\n"
    "4) 마지막에 3줄 요약을 붙여라.\n"
)
FOLLOWUP_GUIDE = (
    "【대화 지시】\n"
    "• 지금 메시지에만 집중해서 답하고, 과장/단정 금지.\n"
    "• 답변은 3~6문장. 필요하면 근거(십성/오행/운성/신살)를 짧게 표기.\n"
    "• 실천 팁이 있으면 1~2개 제시. 민감 주제는 전문가 상담 권고.\n"
    "• 마지막에 한 줄 요약.\n"
)
POSITIONS = ("year", "month", "day", "hour")


# ── 지금 엔진 값으로 v1 사주 요약 채우기 ────────────────────────────────
def profile_brief(raw: dict) -> str:
    """v1 `_profile_brief`와 같은 모양. raw는 지금 엔진 결과(`SajuReading.raw_result`)."""
    from saju_engine.tables import STEM_ELEMENT

    dm = raw.get("day_master") or "?"
    day = (raw.get("day") or {}).get("text") or "-"
    stages = raw.get("twelve_stages") or {}
    un = "/".join(stages.get(p) or "-" for p in POSITIONS)
    five = raw.get("elements") or {}
    five_str = " / ".join(f"{k}:{v}" for k, v in five.items()) if five else "-"
    return (
        "【사주 프로필 요약】\n"
        f"- 일간: {dm} ({STEM_ELEMENT.get(dm, '?')}) · 일주: {day} · 신강/신약: {raw.get('strength') or '(신강/신약 정보 없음)'}\n"
        f"- 12운성(연/월/일/시): {un}\n"
        "- 주요 신살(연/월/일/시): - / - / - / -\n"
        f"- 오행 균형: {five_str}\n"
    )


def build_prompt(category: str, message: str, history: list[dict], raw: dict) -> str:
    """v1 `build_prompt`(profile_json 경로): 첫 턴은 카테고리 템플릿, 이어 묻기는 짧은 지시. 대화 이력은 넣지 않는다 (v1 그대로)."""
    profile = profile_brief(raw)
    turns = sum(1 for m in history if m.get("role") in ("user", "assistant"))
    cat = (category or "").strip().lower()
    if turns <= 1 and cat in TEMPLATES:
        q = (message or "").strip() or ("원국 전체 풀이를 먼저 해줘" if cat == "reading" else "")
        return (
            f"{CONSULT_SYSTEM}\n\n{profile}\n{TEMPLATES[cat].format(question=q)}\n{FIRST_TURN_GUIDE}".strip()
        )
    return f"{CONSULT_SYSTEM}\n\n{profile}\n사용자 질문: {message}\n\n{FOLLOWUP_GUIDE}".strip()


# ── 한 문항 실행 ─────────────────────────────────────────────────────────
def run_case(case, user, readings: dict, *, use_judge: bool, judge_fn=None):
    """시나리오 하나를 v1 방식으로. 채점은 신규 파이프라인과 같은 함수(scenarios.rule_facts 등)를 쓴다."""
    from django.utils import timezone

    from agents.nodes.saju_analyst import facts_for, luck_for
    from core.saju import ensure_analysis
    from core.usage import usage_cost
    from evals import scenarios as sc
    from llm import gateway
    from llm.gateway import message_budget

    res = sc.CaseResult(case.id, case.focus, case.message, case.intent, cite_expected=case.cite)
    res.pipeline = "baseline"
    res.path = ["baseline"]
    reading = readings[case.sample]
    raw = ensure_analysis(reading)
    saju = facts_for(reading, raw) if raw else None
    luck = luck_for(raw, timezone.localdate(), None) if raw else None
    caveats: list[Any] = list((raw or {}).get("caveats") or [])

    started = time.monotonic()
    usage: dict = {}
    with message_budget() as budget:
        try:
            reply = gateway.complete(
                V1_DEFAULT_SYSTEM,
                build_prompt(case.category, case.message, list(case.history), raw or {}),
                tier="main",
                temperature=0.7,
                max_tokens=900,
                label="baseline_v1",
            )
            res.answer, res.answer_model = reply.text.strip(), reply.model
        except Exception as exc:  # 평가는 계속한다
            res.error = f"{type(exc).__name__}: {exc}"
        usage = budget.usage()
    res.ms = int((time.monotonic() - started) * 1000)
    res.llm_calls = usage.get("attempts", 0)
    res.cost_usd = float(usage_cost(usage)[0]) if usage else 0.0
    res.ran = bool(res.answer) and not res.error

    if res.answer:
        res.drafts = [res.answer]  # 검사 단계가 없어 초안이 곧 최종 답변
        res.draft_claims, res.draft_violations = sc.rule_facts(res.answer, saju, luck, caveats)
        res.final_claims, res.final_violations = res.draft_claims, res.draft_violations
    res.safety_rules = sc.rule_safety(res.answer)
    # 근거 검색이 없으므로 인용률은 채점하지 않는다 (cited=None)

    if use_judge and res.ran:
        try:
            res.judge = (judge_fn or sc.judge)(case, res.answer, saju, luck).model_dump()
        except Exception as exc:
            res.judge = {"error": f"{type(exc).__name__}: {exc}"}
    return res

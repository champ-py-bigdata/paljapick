# -*- coding: utf-8 -*-
from typing import Dict, Any

# ─────────────────────────────────────────────────────────────────────────────
# 전역 시스템 규칙
# ─────────────────────────────────────────────────────────────────────────────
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
TEMPLATES: Dict[str, str] = {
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

# ─────────────────────────────────────────────────────────────────────────────
# 유틸: 사주 요약 문단(결측 방어)
# ─────────────────────────────────────────────────────────────────────────────
def _get(d: Dict[str, Any], *path, default: Any = "") -> Any:
    cur = d
    for k in path:
        if not isinstance(cur, dict) or k not in cur:
            return default
        cur = cur[k]
    return cur if cur is not None else default

def _fmt_list(v: Any) -> str:
    if isinstance(v, list):
        return ", ".join(map(str, v)) if v else "-"
    return str(v) if v else "-"

def _profile_brief(profile_json: Dict[str, Any]) -> str:
    dm_gan  = _get(profile_json, "day_master", "gan", default="?")
    dm_el   = _get(profile_json, "day_master", "element", default="?")
    day_pil = _get(profile_json, "pretty", "day_pillar_name", default="-")

    yr_un   = _get(profile_json, "pillars", "year",  "unseong12", default="-")
    mo_un   = _get(profile_json, "pillars", "month", "unseong12", default="-")
    dy_un   = _get(profile_json, "pillars", "day",   "unseong12", default="-")
    hr_un   = _get(profile_json, "pillars", "hour",  "unseong12", default="-")

    yr_ss   = _fmt_list(_get(profile_json, "pillars","year","sinsal12",default=[]))
    mo_ss   = _fmt_list(_get(profile_json, "pillars","month","sinsal12",default=[]))
    dy_ss   = _fmt_list(_get(profile_json, "pillars","day","sinsal12",default=[]))
    hr_ss   = _fmt_list(_get(profile_json, "pillars","hour","sinsal12",default=[]))

    weak_strong = _get(profile_json, "strength", default="(신강/신약 정보 없음)")
    five_bal   = _get(profile_json, "five_elements_balance", default={})

    five_str = "-"
    if isinstance(five_bal, dict) and five_bal:
        mapping = {"wood":"목","fire":"화","earth":"토","metal":"금","water":"수"}
        parts = []
        for k,v in five_bal.items():
            label = mapping.get(k, k)
            parts.append(f"{label}:{v}")
        five_str = " / ".join(parts)

    return (
        "【사주 프로필 요약】\n"
        f"- 일간: {dm_gan} ({dm_el}) · 일주: {day_pil} · 신강/신약: {weak_strong}\n"
        f"- 12운성(연/월/일/시): {yr_un}/{mo_un}/{dy_un}/{hr_un}\n"
        f"- 주요 신살(연/월/일/시): {yr_ss} / {mo_ss} / {dy_ss} / {hr_ss}\n"
        f"- 오행 균형: {five_str}\n"
    )

# ─────────────────────────────────────────────────────────────────────────────
# 첫 턴용 프롬프트 빌더
# ─────────────────────────────────────────────────────────────────────────────
def build_consult_prompt(profile_json: Dict[str, Any], category: str, question: str) -> str:
    """
    첫 응답 전용:
      1) 사주 프로필 전반 해설(성향/강점·주의/흐름)
      2) 카테고리 관점의 우선 포인트 + 실행 팁
      3) 사용자의 질문이 있다면 자연스럽게 연결
      4) 끝에 3줄 요약
    이후 턴은 build_followup_prompt() 또는 별도 CHITCHAT 시스템으로 처리.
    """
    cat = (category or "").strip().lower()
    if cat not in TEMPLATES:
        raise ValueError("invalid category")

    # reading은 질문이 비었으면 '원국 전체 풀이'로 기본값
    _q = (question or "").strip()
    if cat == "reading" and not _q:
        _q = "원국 전체 풀이를 먼저 해줘"

    profile_part = _profile_brief(profile_json)
    task_part    = TEMPLATES[cat].format(question=_q)

    guide_part = (
        "【작성 지시】\n"
        "1) 먼저 ‘사주 전반 특징’과 ‘현재 흐름’을 2~3문단으로 설명.\n"
        "2) 이어서 카테고리 관점 우선 포인트와 실행 팁을 2~4개 제시(즉시 적용 가능하게).\n"
        "3) 단정은 피하고, 근거(사주 항목 명시)와 한계를 분명히.\n"
        "4) 마지막에 3줄 요약을 붙여라.\n"
    )

    return f"{CONSULT_SYSTEM}\n\n{profile_part}\n{task_part}\n{guide_part}".strip()

# ─────────────────────────────────────────────────────────────────────────────
# 후속(2턴 이상) Q&A 프롬프트 빌더 — 사주풀이 포함 공통
# ─────────────────────────────────────────────────────────────────────────────
def build_followup_prompt(profile_json: Dict[str, Any], user_message: str) -> str:
    """
    이후 턴에 사용할 간결 프롬프트.
    - 항상 원국 요약을 짧게 제공해 맥락을 잃지 않게 함.
    - 사용자의 질문에만 집중해 3~6문장 답변 + 필요 시 3줄 요약.
    """
    profile_part = _profile_brief(profile_json)
    chitchat_guide = (
        "【대화 지시】\n"
        "• 지금 메시지에만 집중해서 답하고, 과장/단정 금지.\n"
        "• 답변은 3~6문장. 필요하면 근거(십성/오행/운성/신살)를 짧게 표기.\n"
        "• 실천 팁이 있으면 1~2개 제시. 민감 주제는 전문가 상담 권고.\n"
        "• 마지막에 한 줄 요약.\n"
    )
    return f"{CONSULT_SYSTEM}\n\n{profile_part}\n사용자 질문: {user_message}\n\n{chitchat_guide}".strip()
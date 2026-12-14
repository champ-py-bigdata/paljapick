"""대화 그래프의 공유 상태 (docs/agents.md 4장이 기준 문서).

에이전트끼리 직접 주고받지 않고, 모두 이 상태를 읽고 자기 칸만 쓴다.
노드는 바뀐 칸만 dict로 돌려준다.
"""

from __future__ import annotations

import operator
from typing import Annotated, Literal, TypedDict

from pydantic import BaseModel, Field

Category = Literal["LOVE", "MONEY", "CAREER", "HEALTH", "SELF", "MIND", "FUTURE", "DECIDE", "READING"]
Intent = Literal["saju_question", "concept_question", "followup", "smalltalk", "out_of_scope"]
RiskFlag = Literal["medical", "legal", "investment", "self_harm"]


class ChatMessage(TypedDict):
    role: Literal["user", "assistant", "system"]
    content: str


class TimeRef(BaseModel):
    """질문 속 시기 표현. "올해" → 실제 연도로 바꾼 값."""

    text: str
    year: int | None = None
    month: int | None = None


class RouteDecision(BaseModel):
    """① Router 출력."""

    intent: Intent
    categories: list[Category] = Field(default_factory=list, max_length=3)
    time_ref: TimeRef | None = None
    search_query: str | None = None
    needs_memory: bool = False
    risk_flags: list[RiskFlag] = Field(default_factory=list)
    # F8: 함께 보는 사람이 불러와져 있고, 질문이 그 사람이나 두 사람의 관계에 관한 것인지.
    # True면 Counselor가 궁합용 프롬프트로 두 사주를 함께 근거로 답한다
    about_partner: bool = False


class SajuFacts(BaseModel):
    """② SajuAnalyst 출력. 엔진 결과에서 Counselor·Verifier가 쓰는 값만 옮긴다."""

    reading_id: int
    name: str = ""
    birth_date: str | None = None
    birth_time: str | None = None
    calendar_type: str = "SOLAR"
    is_leap_month: bool = False
    gender: str = ""
    day_master: str | None = None  # 일간 (예: "甲")
    pillars: dict[str, str | None] | None = None  # {"year": "甲子", …, "hour": None(시주 미상)}
    pillar_ten_gods: dict[str, dict[str, str]] | None = None  # 기둥별 {"stem": 십성, "branch": 십성}
    strength: str | None = None  # 신강 | 신약 | 중화 (팔자픽 기준)
    relations: list[str] = Field(default_factory=list)  # "천간합 연-월 甲己(토)"
    elements: dict[str, float] | None = None
    ten_gods: dict[str, float] | None = None
    summary: str = ""
    config_line: str = ""  # "30분 보정 · 자시부터 다음 날" — Counselor가 설정 차이를 설명할 때 쓴다
    is_stub: bool = True  # 엔진 전 예시 값인지


class LuckPeriod(BaseModel):
    """질문 시기의 대운·세운·월운. M1 엔진에서 채운다."""

    year: int | None = None
    month: int | None = None  # 월운을 계산한 달 (연도만 물으면 None)
    daeun: str | None = None
    seun: str | None = None
    wolun: str | None = None


class CompatibilityFacts(BaseModel):
    """② SajuAnalyst가 `compare_saju`로 채우는 두 사주의 관계 (F8 궁합, saju_engine/compat.py).

    말은 모두 "나"(상담하는 사용자)와 "상대"(불러온 사람) 기준이다. 상대의 이름·생년월일은 넣지 않는다.
    """

    partner_reading_id: int
    relation: str = ""  # 나와의 관계 (연인·가족 …). 등록할 때 고른 값
    day_masters: dict[str, str]  # {"me": "庚", "partner": "丙"}
    day_master_flow: str  # "상대(丙 화)가 나(庚 금)를 극함"
    day_master_bond: str | None = None  # "천간합 乙庚(금)" | "천간충 甲庚"
    partner_for_me: str  # 상대 일간이 나에게 무슨 십성인지 ("편관")
    me_for_partner: str  # 내 일간이 상대에게 무슨 십성인지
    relations: list[str] = Field(default_factory=list)  # "내 일지-상대 일지 子午 지지충"
    complements: list[str] = Field(default_factory=list)  # "나에게 적은 수(0%)를 상대가 채워 줌(37.5%)"
    shared: list[str] = Field(default_factory=list)  # "두 사람 모두 토가 많음 (나 37.5% · 상대 50%)"
    seun: dict[str, str] = Field(
        default_factory=dict
    )  # {"year": "2026", "pillar": "丙午", "me": …, "partner": …}
    partner_daeun: str | None = None  # 상대의 질문 시기 대운
    notes: list[str] = Field(default_factory=list)
    # Verifier가 대조할 때 쓰는 값 (LLM에는 보내지 않는다)
    day_branch_bond: str | None = None  # 두 일지의 관계: 지지합 | 지지충 | None


class Evidence(BaseModel):
    """③ 지식 근거 한 조각 (F4 근거 카드)."""

    doc_id: str
    title: str
    heading: str = ""
    text: str
    score: float = 0.0


class MemorySnippet(BaseModel):
    text: str
    score: float = 0.0


class Fix(BaseModel):
    """⑤ 문장 단위 교정·삭제 기록."""

    kind: Literal["fact", "safety", "citation"]
    before: str
    after: str | None = None  # None이면 삭제


class Verdict(BaseModel):
    passed: bool
    reasons: list[str] = Field(default_factory=list)


class ConsultState(TypedDict, total=False):
    # 입력
    session_id: str
    user_id: int
    reading_id: int | None
    partner_reading_id: int | None  # F8: 이 상담에 불러온 함께 볼 사람 (없으면 None)
    session_category: Category
    user_message: str
    history: list[ChatMessage]
    streaming: bool  # True: v2 SSE 경로, False: 기존 /messages 경로

    # 각 에이전트가 쓰는 칸
    route: RouteDecision | None  # ①
    saju: SajuFacts | None  # ②
    luck: LuckPeriod | None  # ②
    caveats: list[str]  # ② 시주 미상 등
    partner: SajuFacts | None  # ② F8 함께 보는 사람의 사주 (이름·생년월일은 LLM에 보내지 않는다)
    partner_caveats: list[str]  # ② 상대 사주의 시주 미상 등
    compat: CompatibilityFacts | None  # ② F8 compare_saju 결과
    evidence: list[Evidence]  # ③
    memories: list[MemorySnippet]  # ③
    answer: str | None  # ④ / ④s / Guardrail
    answer_model: str | None  # 답변을 만든 모델 이름 (ConversationMessage.model에 저장)
    suggestions: list[str]  # ④ 추천 후속 질문 (답변 끝 구분자 뒤)
    fixes: Annotated[list[Fix], operator.add]  # ⑤ 문장마다 쌓인다
    verdict: Verdict | None  # ⑤
    rewrites: int  # ⑤ 비스트리밍 경로 재작성 횟수 (최대 1)
    # 비스트리밍 경로의 사후 LLM 판정 (agents/judge.py `Judgement.model_dump()`). 재작성해도 첫 답변의 판정을 남긴다
    judge: dict | None
    llm_usage: dict | None  # 메시지 하나의 LLM 호출 기록 (llm.gateway.Budget.usage). 그래프 실행 뒤 채운다
    stream: dict | None  # ④ 스트리밍 경로 기록: 내보낸 조각 수, 첫 문장까지 걸린 시간, 끊긴 이유

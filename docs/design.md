<div align="center">

# 만세력 계산 엔진 · 명리 RAG · 멀티 에이전트 기반 사주 상담 챗봇 고도화 설계

> 단일 LLM 호출 사주 챗봇 ⇒ **계산 근거 + 지식 근거 + 멀티 에이전트** 상담 서비스<br/>
목표 · 현재 구조 진단 · 목표 아키텍처 · 사주 엔진 · RAG · 평가 · 로드맵 정리<br/>

![Python](https://img.shields.io/badge/Python-3.12-555555?style=flat-square&logo=python&logoColor=white&labelColor=3776AB)
![Django](https://img.shields.io/badge/Django-5.2%20ASGI-555555?style=flat-square&logo=django&logoColor=white&labelColor=092E20)
![LangGraph](https://img.shields.io/badge/LangGraph-Agents-555555?style=flat-square&logo=langchain&logoColor=white&labelColor=1C3C3C)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-pgvector-555555?style=flat-square&logo=postgresql&logoColor=white&labelColor=4169E1)
![OpenAI](https://img.shields.io/badge/OpenAI-gpt--4o--mini-555555?style=flat-square&logo=openai&logoColor=white&labelColor=412991)

[전체 README](../README.md) · [배포 사이트](https://paljapick.onrender.com) · [기능 명세](features.md) · [에이전트](agents.md) · [기술 스택](tech-stack.md) · [플랫폼 및 보안](platform.md)

</div>

| 항목 | 내용 |
| --- | --- |
| 다루는 범위 | 목표 · As-Is · To-Be · 에이전트 · 사주 엔진 · RAG · 기술 스택 · API · 평가 · 로드맵 · 레포 이전 · 열린 질문 |
| 대상 | `paljapick-team2` (v1.0)를 가져와 새 레포에서 고도화 |
| 문서 상태 | 설계 초안 v0.2 (2026.12.11) · 무료 배포 · F6 · F7 · 태어난 도시 반영 (2026.12.17) |
| 짝 문서 | [features.md](features.md) 기능 명세 · [tech-stack.md](tech-stack.md) 기술 스택 · [agents.md](agents.md) 멀티 에이전트 (**상태 · 그래프의 기준 문서**) · [platform.md](platform.md) 배포 · 보안 · 프론트엔드 |

<details>
<summary><b>📁 v0.2 변경 이력</b></summary>

| 구분 | 내용 |
| --- | --- |
| 에이전트 | 공유 상태 정의를 agents.md로 일원화. 범위 밖 질문은 Guardrail로. 복합 질문 팬아웃은 M5 실험으로 |
| 검증 | 스트리밍 경로는 문장 단위 버퍼 검사 + 엔진 값 교정. LLM 재작성은 비스트리밍 경로만 |
| 지연 | 질문 재작성을 Router에 합쳐 순차 LLM 호출 1회 절감. 성공 기준을 "첫 문장 3초"로 명확화 |
| RAG | 사주 기반 하드 필터 → 가산점(boost) |
| 사주 엔진 | 한국 표준시 변경·서머타임 처리 추가. **유파를 사용자 선택 설정(`SajuConfig`)으로 결정**하고 기본값 확정 (유파 설정), 골든셋 구성 방식 변경 |
| 로드맵 | M0 범위 축소(데이터 이전 생략 시), F7 화면을 M5 여유 시로 |
| **1인 개발** | 고도화는 **혼자 진행**한다. 인프라를 줄임(Chroma·Celery·Redis·Langfuse 직접 설치 생략), 지식 문서 목표 조정, 로드맵 재조정(이후 범위 확장으로 약 13주), 역할 분담 → 작업 순서 |
| **범위 확장** | 프론트엔드 개편, 보안 정리, 소셜 로그인, 배포를 범위에 넣음 (platform.md) ⇒ 2026.12.17 Render + Neon 무료 배포로 완료. 마감이 없어 로드맵을 "단계마다 배포되는 상태"로 재구성 |
| 열린 질문 | 항목마다 권장안 추가, 대부분 결정 |

</details>

## ℹ️ 1인 개발 원칙

1. **인프라는 하나 더 늘 때마다 비용이다.** v1 구성: Django(ASGI) + PostgreSQL(pgvector) 두 개만 운영한다. Redis·Celery·Langfuse 서버는 두지 않는다.
2. **실험은 순위를 매긴다.** 핵심 비교(기존 단일 호출 vs 신규 파이프라인) 하나만 필수, 나머지 실험은 여유가 있을 때 한다.
3. **세로로 먼저 관통한다.** 가짜 노드로 처음부터 끝까지 동작하는 그래프를 먼저 만들고, 노드를 하나씩 진짜로 바꾼다. 어느 시점에 멈춰도 시연 가능한 상태를 유지한다.
4. **언제든 배포할 수 있는 상태를 유지한다.** Docker 이미지 빌드와 운영 설정 점검을 CI에서 매번 돌린다. 2026.12.17부터 Render 무료 웹 + Neon 무료 PostgreSQL로 운영 중이고, main에 머지되면 CI 통과 뒤 자동 배포된다. (platform.md 배포)


## ℹ️ 목표와 범위

| 구분 | 내용 |
|---|---|
| **목표** | 사주 상담 답변이 **실제 계산된 사주 데이터와 검색된 근거**에 기반하도록 하고, 이 과정을 **역할이 나뉜 에이전트 파이프라인**으로 구성한다. |
| **하는 것** | 만세력 계산 엔진, 명리 지식 RAG, 사용자 상담 메모리 RAG, 에이전트 오케스트레이션, 스트리밍 응답, 평가 체계, **프론트엔드 개편(디자인 토큰 기반), 보안 정리, 소셜 로그인, Railway 배포** (platform.md) |
| **하지 않는 것 (v1)** | 결제, 모바일 앱, SPA 전환, 실제 공개 서비스 수준의 운영(포트폴리오 데모로 운영) |

### 1️⃣ 성공 기준
1. 답변에 나오는 사주 정보(일간, 오행 비율, 십성)가 **계산 엔진 결과와 100% 일치**한다. (검증 에이전트와 자동 테스트로 확인)
2. 명리 개념을 설명할 때 **지식 베이스 출처를 1개 이상** 인용한다.
3. 재방문 사용자에게 **이전 상담 맥락**을 반영한다.
4. 첫 문장이 화면에 나오기까지 **3초 이내**, 전체 답변 15초 이내 (스트리밍 기준. 검증 때문에 토큰이 아니라 문장 단위로 내보냄)


## ℹ️ 현재 구조 진단 (As-Is)

```mermaid
%%{init: {
  'theme': 'base',
  'themeVariables': {
    'fontFamily': 'system-ui, -apple-system, Apple SD Gothic Neo, Malgun Gothic, Noto Sans KR, sans-serif',
    'lineColor': '#6b645a',
    'clusterBkg': '#faf7f2',
    'clusterBorder': '#d9d1c3',
    'edgeLabelBackground': '#faf7f2'
  },
  'flowchart': { 'wrappingWidth': 500 }
}}%%
flowchart LR
    B["<b>브라우저</b>"]
    V["<b>core.views.messages</b><br/><small>최근 대화 20개 + 사주 요약<br/>+ 카테고리 템플릿</small>"]
    P["<b>build_prompt</b><br/><small>consult.services.prompts_consult</small>"]
    L["<b>chat_complete</b><br/><small>gpt-4o-mini · 1회</small>"]
    B -->|"POST /api/session/#lt;sid#gt;/messages"| V --> P --> L
    classDef gray fill:#f2ede4,stroke:#d9d1c3,stroke-width:1.5px,color:#24211d
    classDef blue fill:#f8e3dd,stroke:#c2412d,stroke-width:1.5px,color:#24211d
    classDef yellow fill:#f6eed9,stroke:#b8860b,stroke-width:1.5px,color:#24211d
    classDef green fill:#e5f1e9,stroke:#3f8f5b,stroke-width:1.5px,color:#24211d
    class B gray
    class V,P,L yellow
```

| # | 문제 | 위치 | 영향 |
|---|---|---|---|
| P1 | **만세력 계산이 스텁** (예시 문자열만 반환) | `saju/mansae_service.py` | LLM이 근거 없이 천간·지지·십성을 지어냄 → 신뢰도 핵심 문제 |
| P2 | LLM 래퍼와 프롬프트가 두 곳에 중복 | `core/llm.py`, `core/services/*`, `consult/services/*` | 수정이 한쪽에만 반영되는 버그 위험 |
| P3 | 단일 LLM 호출, 근거 검색 없음 | `core/views.py: messages()` | 해석 일관성 부족, 출처 없음 |
| P4 | 이전 세션 기억 없음 (현재 세션 20개만) | 같음 | 개인화 불가 |
| P5 | 디버그 엔드포인트가 운영 경로에 있음 (관리자 전용으로 막혀 있음) | `api/debug/*` | 관리자 계정이 탈취되면 DB 접속 정보와 전체 세션이 노출됨 → 운영에서는 끄는 게 안전 |
| P6 | `managed=False` 모델 다수 (DB 직접 관리) | `core/models.py` | 스키마 변경 시 마이그레이션 추적 불가 |
| P7 | 동기 뷰에서 LLM을 블로킹 호출 | `core/views.py` | 에이전트 여러 개 호출 시 지연이 그대로 쌓임 |


## ℹ️ 목표 아키텍처 (To-Be)

```mermaid
%%{init: {
  'theme': 'base',
  'themeVariables': {
    'fontFamily': 'system-ui, -apple-system, Apple SD Gothic Neo, Malgun Gothic, Noto Sans KR, sans-serif',
    'lineColor': '#6b645a',
    'clusterBkg': '#faf7f2',
    'clusterBorder': '#d9d1c3',
    'edgeLabelBackground': '#faf7f2'
  },
  'flowchart': { 'wrappingWidth': 500 }
}}%%
flowchart TB
    U["<b>브라우저</b>"]
    D["<b>Django ASGI</b><br/><small>/api/v2/chat/#lt;sid#gt;/stream</small>"]
    U <-->|SSE 스트림| D
    subgraph G["Agent Orchestrator · LangGraph"]
        R["<b>① Router</b><br/><small>의도 분류 + 검색어</small>"]
        S["<b>② SajuAnalyst</b><br/><small>코드</small>"]
        RT["<b>③ Retriever</b><br/><small>코드</small>"]
        C["<b>④ Counselor</b><br/><small>카테고리별</small>"]
        V["<b>⑤ Verifier</b><br/><small>문장 단위</small>"]
        SM["<b>④s Smalltalk</b><br/><small>소형 모델</small>"]
        GR["<b>Guardrail</b><br/><small>정해진 안내 응답</small>"]
        R --> S --> RT --> C <--> V
        R -->|잡담| SM
        R -->|범위 밖 · 위험| GR
    end
    D --> R
    S --> E["<b>Saju Engine</b><br/><small>순수 파이썬</small>"]
    RT --> VS["<b>Vector Store · pgvector</b><br/><small>kb_myeongri 명리 지식<br/>mem_user 상담 메모리</small>"]
    G -.->|세션 종료 시| M["<b>⑥ MemoryWriter</b><br/><small>요약 ⇒ 임베딩 ⇒ mem_user</small>"]
    classDef gray fill:#f2ede4,stroke:#d9d1c3,stroke-width:1.5px,color:#24211d
    classDef blue fill:#f8e3dd,stroke:#c2412d,stroke-width:1.5px,color:#24211d
    classDef yellow fill:#f6eed9,stroke:#b8860b,stroke-width:1.5px,color:#24211d
    classDef green fill:#e5f1e9,stroke:#3f8f5b,stroke-width:1.5px,color:#24211d
    class U,D gray
    class R,S,RT,C,V blue
    class SM,GR,M yellow
    class E,VS green
```

### 1️⃣ 설계 원칙
- **계산은 코드로, 해석은 LLM으로.** 사주팔자·오행·십성은 결정론적 엔진이 만들고, LLM은 이 결과를 *읽기만* 한다.
- **정해진 파이프라인부터 시작한다.** 에이전트끼리 자유롭게 대화하는 구조가 아니라, 상태(State)가 정해진 순서로 흐르는 그래프를 쓴다. 디버깅과 평가가 쉽고 비용도 예측할 수 있다.
- **LLM 공급자는 교체 가능하게.** 모든 호출은 `llm/gateway.py` 한 곳을 거친다. (현재 OpenAI, 추후 다른 모델로 교체 가능)


## ℹ️ 에이전트 상세

> 협업 방식 선택, 노드별 기술, 스트리밍, 실패 처리, 테스트, 구현 순서는 [agents.md](agents.md)에 있다.

### 1️⃣ 공유 상태 (Graph State)

`ConsultState`의 정의는 **[agents.md 에이전트 간 데이터 공유: 상태](agents.md)이 유일한 기준**이다. 이 문서에는 복사하지 않는다. (v0.1에서 두 문서의 필드 이름이 달라졌던 문제를 막기 위해)

### 2️⃣ 에이전트별 역할 (요약)

| # | 에이전트 | 입력 → 출력 | 모델 | 비고 |
|---|---|---|---|---|
| ① | **Router** | 메시지·카테고리 → `RouteDecision` (유형, 카테고리, 시기, **검색어**, 위험 신호) | 소형 모델, 구조화 출력 | 질문 재작성을 함께 해서 순차 LLM 호출을 1회로 줄임 |
| ② | **SajuAnalyst** | `reading_id` → `SajuFacts`, `LuckPeriod` | **LLM 아님** (엔진 호출) | `saju_reading.calc_json`에 `engine_version`과 함께 캐시 |
| ③ | **Retriever** | 검색어 + 사주 → evidence, memories | **LLM 아님** (임베딩 + 하이브리드 검색) | 사주에 있는 요소는 가산점, 하드 필터 아님 |
| ④ | **Counselor** | 전체 상태 → answer (문장 단위 스트리밍) | 주 모델 | 카테고리별 프롬프트. 복합 질문은 관점 2~3개를 한 프롬프트에 합쳐 1회 호출 |
| ④s | **Smalltalk** | 잡담 → 짧은 응답 | 소형 모델 | |
| – | **Guardrail** | 범위 밖·위험 질문 → 정해진 안내 | 코드 | 자해 신호는 키워드 규칙도 함께 사용 |
| ⑤ | **Verifier** | 문장 + 사주·운 사실 → 교정 / verdict | 규칙 + 소형 모델(사후) | 아래 참고 |
| ⑥⑦ | **MemoryWriter · Summarizer** | 세션 전체 → 메모리, 요약 리포트 | 소형 모델 | `end_session` 응답 후 백그라운드 작업으로 실행 (Celery 없이, tech-stack.md 비동기 작업 · 캐시) |

### 3️⃣ Verifier와 스트리밍
스트리밍으로 이미 보낸 문장은 되돌릴 수 없다. 그래서 v1은 이렇게 한다.

| 검사 | 스트리밍 경로 (v2 SSE) | 비스트리밍 경로 (기존 `/messages`) |
|---|---|---|
| 1. 사실 일치 (규칙) | Counselor가 문장을 완성할 때마다 정규식 검사 → **엔진 값으로 치환**, 안 되면 문장 삭제 | 전체 검사 → 실패 시 ④ 재작성 1회 |
| 2. 안전 (규칙) | 문장마다 금지 표현 검사 → 완화 문구로 치환 | 같음 + 재작성 |
| 3. 안전·톤 (LLM) | 답변 완료 후 사후 판정 → 로그·평가셋 | 재작성 전에 판정 |
| 4. 근거 인용 | 사후 경고 로그 | 사후 경고 로그 |

- 사실 대조 기준은 **원국 + 질문 시기의 운(대운·세운·월운)**이다. "올해 편재가 들어온다"를 원국과만 비교하면 오탐이 난다.
- 검사 대상은 "일간은 ○", "일지에 ○○", "○○년 세운은 ○○"처럼 **위치·소유를 단정하는 표현**으로 한정한다. 패턴 목록은 agents.md 에이전트 명세 ⑤.


## ℹ️ 만세력 계산 엔진 (`saju_engine/`)

RAG나 에이전트보다 **먼저** 만들어야 하는 부분이다.

```python
@dataclass(frozen=True)
class Pillar:            # 기둥 하나
    stem: str            # 천간 (갑~계)
    branch: str          # 지지 (자~해)

@dataclass(frozen=True)
class SajuFacts:
    year: Pillar; month: Pillar; day: Pillar; hour: Pillar | None   # 시간 모르면 None
    day_master: str                      # 일간
    elements: dict[str, float]           # 목화토금수 비율
    ten_gods: dict[str, float]           # 십성 비율
    hidden_stems: dict[str, list[str]]   # 지장간
    strength: Literal["신강", "신약", "중화"]
    strength_detail: StrengthDetail      # 득령·득지·득세 항목별 점수와 합계
    twelve_stages: dict[str, str]        # 12운성 (기둥별)
    daeun: list[DaeunPeriod]             # 대운 (10년 단위)
    jasi_alternative: "SajuFacts | None" # 자시 설정에 따라 일주가 달라지는 출생자만: 다른 설정의 결과
    config: SajuConfig                   # 이 결과를 만든 유파 설정
    engine_version: str
```

| 단계 | 구현 방법 | 주의점 |
|---|---|---|
| 음력 → 양력 변환 | 기존 `korean_lunar_calendar` 재사용 | 윤달 처리 (`consult/services/lunar.py`에 로직은 있음, 입력 화면에 윤달 체크박스가 없음 → F1) |
| **출생 시각 → 표준 시각** | 입력 시각을 `zoneinfo("Asia/Seoul")`로 해석해 UTC로 바꾼 뒤 절기 시각과 비교 | **한국 표준시 변경**(1908~1911년, 1954~1961년은 UTC+8:30)과 **서머타임**(1948~1951년, 1955~1960년, 1987~1988년)을 반영해야 함. tz 데이터가 이를 포함하는지 골든셋으로 확인 |
| **시간 보정** | 기본: UTC로 바꾼 뒤 **UTC+8:30(동경 127.5°)** 으로 환산 = "30분 보정" | 표준시가 127.5°였던 시기(1908~1911, 1954~1961)는 보정량이 자동으로 0, 서머타임도 자동 처리. 다른 방식은 유파 설정 |
| 연주·월주 | **절기 기준** 계산 (입춘에 연이 바뀌고, 절입일에 월이 바뀜) | 음력 월 기준으로 계산하면 틀림. 절기 시각 표(1900~2100년)를 데이터로 포함 |
| 일주 | 기준일부터 경과 일수 mod 60 | 자시에 날짜가 바뀌는 시점은 유파 설정 `day_boundary` 설정을 따른다 |
| 시주 | 일간 기준 시두법 | 출생 시간을 모르면 `hour=None`으로 두고 프롬프트에 명시 |
| 오행·십성·지장간·신강약·12운성 | 표 조회 + 가중치 규칙 | 방식은 유파 설정을 따른다. 지장간은 **월률분야 표 하나로 고정** |
| 대운 | 성별 × 연간 음양으로 순행/역행, 절입까지 시간 ÷ 3일 = 대운수 | **고정 규칙:** 내부는 시각까지 반영해 정밀 계산(3일 = 1년, 1일 = 4개월, 1시간 = 5일). **화면 표기는 "연도 + 만 나이"** (예: `2031년~ (만 25세~)`). 전통 대운수(5, 15, 25…)만 쓰면 만 나이인지 세는 나이인지 헷갈리기 때문이다. 대운 시작 시점은 출생 시각 + 정밀 대운수로 날짜까지 계산해 두고 표기만 연도로 한다 |

### 1️⃣ 유파 설정 (`SajuConfig`)

조사해 보니 자시 처리와 신강·신약 판정에는 **정해진 표준이 없고**, 실제 만세력 서비스도 서로 다르게 처리한다. 그래서 **사용자가 고를 수 있게** 하되, 기본값을 두고 필요한 사람에게만 선택지를 보여준다.

```python
@dataclass(frozen=True)
class SajuConfig:
    time_correction: Literal["kr_30min", "none", "longitude", "true_solar"] = "kr_30min"
    day_boundary:    Literal["jasi_23", "yajasi_split", "midnight"]          = "jasi_23"
    strength_method: Literal["weighted", "three_criteria"]                   = "weighted"
    element_count:   Literal["simple", "hidden_weighted"]                    = "hidden_weighted"  # 1.2.0
    twelve_stages:   Literal["yang_saeng_eum_sa", "eum_yang_dong_saeng"]     = "yang_saeng_eum_sa"
    birth_longitude: float | None = None     # time_correction이 longitude·true_solar일 때만

    def hash(self) -> str: ...               # 캐시·메모리 키에 사용
```

| 설정 | 선택지 | 기본값 | v1 화면 노출 |
|---|---|---|---|
| `time_correction` 시간 보정 | **30분 보정**(UTC+8:30) / 보정 없음(KST 그대로) / 출생지 경도 보정 / 진태양시(경도 + 균시차) | 30분 보정 | 없음 (고급 설정 화면은 v1 이후) |
| `day_boundary` 자시 | **23시 기준 일주 변경**(보정 후 시각 23:00 = 시계 23:30) / 야자시·조자시 구분(일주는 0시에 바뀌고, 23~24시는 시주만 다음 자시) / 0시 단순(달력 날짜 그대로) | 23시 기준 | 등록 화면 "계산 설정"의 **야자시/조자시 적용** 스위치 (기본 꺼짐, 아래) |
| `strength_method` 신강·신약 | **위치 가중 점수** / 득령·득지·득세 3요소 판정(2개 이상이면 신강) | 위치 가중 점수 | 없음 (고급 설정 화면은 v1 이후) |
| `element_count` 오행 비율 | 8글자 단순 개수 / **지장간 가중 비율** | 지장간 가중 (1.2.0, 2026-12-20 변경. 이전은 단순 개수) | 오행 차트 옆 토글 |
| `twelve_stages` 12운성 | **양생음사** / 음양동생 | 양생음사 | 없음 (고급 설정 화면은 v1 이후) |

> **변경 (2026-12-12):** 사용자 요청으로 등록 화면과 명식표의 "계산 설정 더 보기"(접힌 고급 설정)에 **시태양시·합에 따른 오행 변화·조후·궁성** 스위치 3개를 더했다. 기본값은 모두 꺼짐이다. **변경 (2026-12-20, 엔진 1.2.0):** 사용자 결정으로 조후·궁성은 기본으로 켜고, 기존 사주도 모두 켰다 (`core/migrations/0016`). 오행 비율 기본은 지장간 가중 + 조후·궁성이다. 규칙은 오행 해석 보정, 공개 화면은 `/help/calc`.

**v1 화면 노출 범위:** 엔진은 위 설정을 모두 지원하도록 만들고 테스트한다. 하지만 v1 화면에는 **야자시/조자시 스위치와 오행 토글만** 꺼내 둔다. 화면에 노출하는 설정마다 UI, 경계 사례 테스트, 메모리 무효화 처리가 늘어나기 때문이다. 시간 보정, 신강·신약 방식, 12운성을 바꾸는 "고급 설정" 화면은 MVP 이후에 붙인다. (features.md 우선순위 목록)

**자시는 스위치 하나로 고른다** (2026-12-12 결정, 포스텔러 만세력과 같은 방식)
- 기본값은 **자시부터 다음 날**(23시 기준)이다. 포스텔러 만세력도 기본은 자시에 하루가 시작한다.
- 등록 화면 "계산 설정"에 **야자시/조자시 적용** 스위치를 둔다. 켜면 `day_boundary`가 "야자시·조자시 구분"이 되어, 야자시(시계 23:30~00:29)를 전날 일주로 본다.
- 30분 보정을 쓰면 스위치에 따라 일주가 달라지는 사람은 **시계 기준 23:30~00:29 출생자뿐**이다. 이 시간을 고르면 시간 입력 바로 아래에 "꺼짐이면 ○○일, 켜면 △△일"이라고 **두 결과 일주를 함께** 알려 준다. 서비스마다 "야자시·조자시"를 다른 뜻으로 쓰기 때문에 용어만 보여주지 않는다.
- 엔진은 이 출생자에게 `jasi_alternative`(다른 설정으로 계산한 결과)를 함께 돌려준다. 화면 안내와 "다른 만세력과 달라요" 설명에 쓴다.
- 이전에 정했던 "잘 모르겠어요" 선택지와 미확정 배지·상담 중 1회 언급은 **쓰지 않는다.** 스위치는 언제든 내 사주 화면에서 바꿀 수 있어서 따로 미확정 상태를 둘 이유가 없다.

**신강·신약: 위치 가중 점수를 득령·득지·득세로 나눠 보여준다**

| 항목 | 위치 | 배점 |
|---|---|---|
| 득령 | 월지 | 30 |
| 득지 | 일지 | 15 |
| 득세 | 연간·월간·시간 각 10, 연지 10, 시지 15 | 55 |

- 일간을 돕는 글자(비겁·인성)가 있는 위치의 배점을 더한다.
- **득령(월지)은 사령 기준으로 판단한다.** 절입 후 경과 시간을 월률분야 표에 대어 출생 시점에 월령을 맡은 천간(여기·중기·정기)을 정하고, 그 천간의 오행이 일간을 돕는지 본다.
  - 이유: 월지 본기 오행만 보면 辰·戌·丑·未 달이 모두 토(土)가 된다. 예를 들어 辰월(봄) 목 일간도 "득령 아님"이 되어 명리적으로 거칠다.
  - 월률분야 표와 절입 시각은 이미 엔진에 있으므로 구현 비용이 작다.
  - 명식표에는 "득령: 辰월 · 사령 乙木(여기) → 득령"처럼 근거를 함께 보여준다.
  - **보완 (1.2.0, 2026-12-20):** 사령이 돕지 않아도 월지 자체에 뿌리가 있으면 그만큼 준다 (본기 ×1 · 중기 ×0.5 · 여기 ×0.3, 지지 뿌리와 같은 규칙). 득령 O/X는 30점의 절반 이상이면 O.
    - 이유: 사령만 보면 亥월 초순(사령 戊·甲) 癸水 일간이 월지 본기 壬水를 두고도 득령 0점이 되어, 수가 39%인 사주가 태약으로 나왔다.
    - 무작위 출생 2000건 기준 판정 분포: 신약 1067 · 중화 242 · 신강 691 ⇒ 신약 790 · 중화 315 · 신강 895.
- **나머지 지지(연지·일지·시지)는 지장간 뿌리까지 본다 (엔진 1.2.0, 2026-12-20).** 본기가 일간을 도우면 만점, 아니면 지장간 가운데 돕는 글자의 자리만큼 준다: 중기 ×0.5, 여기 ×0.3 (`ROOT_WEIGHT`). 여럿이 도우면 가장 큰 것 하나만 센다.
  - 이유: 본기만 보면 壬辰 일주처럼 일지 辰 속 癸水 뿌리가 있어도 득지 0점이 된다. 실제로 화가 많은 壬水 일간 사주가 0점으로 나와 "뿌리를 못 본다"는 피드백이 있었다.
  - 득지는 일지 점수가 절반 이상(본기 또는 중기 뿌리)이면 O로 본다.
- 합계 55 이상이면 신강, 45 이하면 신약, 그 사이는 중화로 판정한다.
- **단계 (1.2.0):** 판정은 그대로 두고 점수 단계를 함께 보여준다. 15 이하 극신약, 30 이하 태약, 45 이하 신약, 그 사이 중화, 55 이상 신강, 70 이상 태강, 85 이상 극신강. `three_criteria`에서는 단계가 판정과 같다.
- **이 판정은 "팔자픽 기준"으로 공개한다.** 신강·신약은 사이트마다 판정이 달라 맞춰 볼 정답이 없으므로, 골든셋으로 경계값을 "조정"하지 않는다. 대신 규칙(배점·사령·경계값)을 도움말에 공개하고 점수를 그대로 보여준다. 경계값은 설정 상수로 두되, 바꾸면 `engine_version`을 올린다.
- 시주를 모르면 시간·시지 25점을 빼고 나머지 75점 만점 기준으로 비율을 환산한다.
- 명식표에는 항목별 점수를 그대로 보여준다. 실제로 사람들이 설명하는 방식(득령·득지·득세)과 점수 방식을 한 화면에서 함께 볼 수 있다.
  ```
  득령(월지)  30 / 30  ✔  辰월 · 사령 乙木(여기)
  득지(일지)   0 / 15  ✘
  득세(나머지) 25 / 55
  합계 55 → 신강
  ```
- `three_criteria`를 고르면 같은 세 항목을 O/X로만 판정한다. 득세는 배점의 절반 이상이면 O로 본다.

**설정 저장·변경**
- 설정은 `SajuReading`마다 저장한다. 사주를 처음 등록할 때 기본값으로 채워진다.
- 계산 결과 캐시(`calc_json`)의 키는 `engine_version + config.hash()`로 한다.
- 설정을 바꾸면 다시 계산한다. **일간이 바뀌었다면** 사주에 의존하는 상담 메모리를 검색에서 빼고 사용자에게 알린다. (컬렉션 2개, F5)
- 상담 중 Counselor 프롬프트의 사주 사실에 적용된 설정을 한 줄로 넣는다. (예: "30분 보정, 23시 기준 자시") 사용자가 다른 앱과 결과가 다르다고 물으면 설정 차이를 설명할 수 있게 하기 위해서다.

**검증:** 공개된 만세력 사이트에서 손으로 확인한 사례 50건 이상을 `tests/golden_saju.json`으로 만들어 pytest로 회귀 테스트한다.

### 2️⃣ 오행 해석 보정 (2026-12-12 추가, 팔자픽 기준)

포스텔러의 "조후와 궁성 해석", "합에 따른 오행 변화 해석"처럼 **여덟 글자는 그대로 두고 오행 비율만 바꾸는** 선택 보정이다. 정해진 표준이 없어 신강·신약처럼 규칙을 정해 공개하고(`/help/calc`), 골든셋 대상이 아니다. 신강·신약 점수와 십성 비율에는 반영하지 않는다.

| 설정 (`SajuConfig`) | 규칙 |
|---|---|
| `hap_transform` 합에 따른 오행 변화 | 붙어 있는 기둥(연-월, 월-일, 일-시)의 천간합·지지 육합만 본다. 월지 오행이 바뀔 오행과 같거나 그 오행을 생해야 성립한다. 두 글자 중 하나라도 충을 받으면 풀린다. 일간이 낀 천간합은 보지 않는다(일간은 바뀌지 않음). 성립하면 두 글자를 바뀐 오행으로 센다 |
| `johu_gungseong` 조후·궁성 | 궁성: 월지를 2배로 센다. 조후: 巳午未월생은 화, 亥子丑월생은 수를 1만큼 더한다(봄·가을은 보정 없음). 조습(1.3.0): 여름생은 원국의 戌·未(조토) 하나마다 +0.5, 辰·丑(습토) 하나마다 −0.5, 겨울생은 반대로 辰·丑 +0.5, 戌·未 −0.5 (0 아래로는 내려가지 않음) |
| `time_correction="true_solar"` 시태양시 | 출생지 경도 + 균시차. 출생지는 사람마다 고른 **태어난 도시**(`saju_engine/cities.py`, 국내 33곳, 기본 서울 126.98°). 30분 보정에는 쓰지 않는다. 해외 출생은 이후 과제 (2026-12-17) |

- 엔진 결과에 `elements`(보정 적용), `elements_plain`(보정 전), `element_notes`(적용된 보정 설명)를 함께 둔다. 명식표 오행 칸 위에 설명을 보여준다.
- 함께 볼 사람은 내 사주의 설정을 따른다. 명식표의 계산 설정을 바꾸면 그 사용자의 모든 사주를 다시 계산하고, 일주가 바뀌면 알린다. 일간이 바뀌면 이전 일간으로 해석한 상담 기억은 검색에서 빠지고, 그 개수를 알림에 붙인다 (2026-12-13, F5).
- 엔진 버전 1.1.0. 설정이 늘어 `config_hash`가 바뀌므로 기존 결과는 화면·상담에서 읽을 때 다시 계산된다.
- 엔진 버전 1.2.0 (2026-12-20): 신강·신약에 지지 뿌리(지장간)와 단계를 넣었다. 오행 비율 기본을 지장간 가중 + 조후·궁성으로 바꿨다. 용신·희신을 계산한다(아래). 기존 결과는 읽을 때 다시 계산된다.
- 엔진 버전 1.3.0 (2026-12-20): 사용자 결정으로 토 지지의 조습(戌未 조토, 辰丑 습토)을 조후에만 반영한다. 조후 보정 크기만 바뀌고, 오행 비율에서 토는 그대로 토로 세며 신강·신약 점수와 용신 규칙은 바뀌지 않는다. 용신 결과에 `joseup`(원국 조습 설명)을 붙여 명식표와 상담 요약에 보여 준다. 고지(창고)·반합으로 토를 다른 오행으로 바꾸는 방식은 쓰지 않는다.

**용신·희신 (1.2.0, 팔자픽 기준: 억부 우선 + 조후 확인)**

| 판정 | 조건 (오행 비율로 묶음 크기 비교) | 용신 | 희신 |
|---|---|---|---|
| 신약 | 재성이 가장 큼 (재다신약) | 비겁 | 인성 |
| 신약 | 관성이 가장 큼 | 인성 | 비겁 |
| 신약 | 식상이 가장 큼 | 인성 | 비겁 |
| 신강 | 인성 > 비겁 | 재성 | 식상 |
| 신강 | 비겁 ≥ 인성, 관성 있음 | 관성 | 재성 |
| 신강 | 비겁 ≥ 인성, 관성 없음 | 식상 | 재성 |
| 중화 | 여름·겨울생 | 조후 오행 (여름 수, 겨울 화) | 용신을 생하는 오행 |
| 중화 | 봄·가을생 | 가장 적은 오행 | 용신을 생하는 오행 |

- 조후는 따로 확인해 "여름생은 수, 겨울생은 화가 필요"와 원국의 조습("辰 습토가 더위를 식힘")을 함께 보여 주고, 억부 용신·희신과 방향이 같은지 표시한다. 억부와 조후가 갈리면 둘 다 보여 주고 하나로 합치지 않는다.
- 격국·통관·병약 용신은 보지 않는다. 용신도 신강·신약처럼 사이트마다 달라 골든셋 대상이 아니다.

### 3️⃣ 구현 상태 (M1, 2026-12-12)

| 항목 | 상태 |
|---|---|
| 엔진 `saju_engine/` | `astro.py`(태양 황경·균시차), `terms.py`(24절기 표 `data/solar_terms.json`, 1900~2100), `tables.py`(지장간 월률분야·십성·12운성·합충), `engine.py`(`compute`, `seun`, `wolun`). 유파 설정을 모두 지원 |
| 절기 시각 | Meeus VSOP87 축약표 + 장동·광행차 + ΔT로 계산해 표로 저장. 천문연 발표값(2024년 소한·입춘·춘분·하지·동지, 2025년 입춘, 2000년 춘분)과 **1분 안**에서 일치 (`tests/test_saju_engine.py`) |
| 일진·음력 변환 | 한국천문연구원 음양력 자료 **92일**(1900~2099년 무작위)과 일주·음력→양력 모두 일치 (`tests/data/kasi_days.json`) |
| 표준시·서머타임 | `zoneinfo` + `tzdata`가 1908~1911·1954~1961 UTC+8:30, 1948~1951·1955~1960·1987~1988 서머타임, 1908년 전 지방평균시(+8:27:52)를 모두 포함함을 확인 |
| 골든셋 | `tests/golden_saju.json` 54건(기본 50 + 야자시 4). **포스텔러에서 사람이 확인해야 한다** — 포스텔러는 Cloudflare 봇 확인이 있어 자동 입력이 막힌다. 확인 절차와 표: `docs/golden-checklist.md`. 확인 전 항목은 엔진 결과를 적어 둔 회귀 기준으로 쓴다 |
| 저장 | `core/saju.py`가 `calc_json["raw"]`에 결과 전체를 저장. `engine_version`·`config_hash`가 바뀌면 화면·상담에서 읽을 때 다시 계산. 일괄 재계산: `manage.py recompute_readings` |
| 화면·상담 | F2 명식표(천간·지지·십성·지장간·12운성, 합·충, 신강약 점수, 대운·세운), SajuAnalyst 노드가 엔진 결과·현재 대운/세운/월운을 상태에 싣는다 |
| 남은 것 | 없음. 오행 토글(단순/지장간 가중)은 2026-12-14 D 2차에서 명식표에 붙였고, 두 사주 비교 `compare_saju`는 M5 F8에서 `saju_engine/compat.py`로 만들었다 |

- **기준 사이트:** 사이트마다 기준이 달라서 "엔진이 틀린 건지 사이트 기준이 다른 건지" 구분하려면, 골든셋 항목마다 **어떤 사이트에서 어떤 설정으로 확인했는지** 적어야 한다. 기본 설정(30분 보정, 23시 기준 자시)과 같은 방식을 쓰는 사이트를 주 기준으로 고르고, 다른 설정의 사례는 그 설정을 지원하는 사이트(야자시 선택 기능이 있는 곳 등)에서 확인한다.
- **구성 (모든 조합을 테스트하지 않는다):**
  - **기본 설정 50건:** 입춘·절입 경계 ±1시간, 자시(23:30~01:30), 윤달, **UTC+8:30 시기 출생**, **서머타임 시기 출생**, 시간 모름, 1900년대 초·2050년 이후 포함
  - **설정별 경계 사례 3~5건씩:** 각 설정값이 결과를 바꾸는 사례만 고른다. (예: `yajasi_split`은 23:30~00:30 출생, `none`은 시 경계 30분 이내 출생, `three_criteria`는 점수와 O/X 판정이 갈리는 명식)
  - **신강·신약은 골든셋 대상이 아니다.** 사이트마다 판정이 달라 정답이 없기 때문이다. 대신 "팔자픽 기준" 규칙대로 계산되는지 단위 테스트로 확인한다. 특히 辰·戌·丑·未월 사령 경계(절입 직후·여기→중기·중기→정기 전환일)를 포함한다.
- **결정 (2026-12-12): 주 기준은 포스텔러 만세력** (pro.forceteller.com)
  - 기본 자시 처리(자시부터 다음 날)가 팔자픽과 같고, 야자시/조자시 스위치가 있어 `yajasi_split` 사례도 같은 곳에서 확인할 수 있다. 서머타임도 보정한다.
  - **확인할 때 설정:** 태어난 도시 서울, 포스텔러 보정값(조후·궁성, 합에 따른 오행 변화) 끔, 시태양시 끔. 야자시/조자시는 기본 사례에서 끄고 `yajasi_split` 사례에서만 켠다.
  - **시간 보정 차이:** 포스텔러는 출생지 경도로 보정해 서울이 약 32분이고, 팔자픽 기본은 30분 고정이다. 그래서 **시 경계 ±3분 안의 출생은 골든셋에 넣지 않는다.** (시 경계 사례는 팔자픽 기준으로 단위 테스트한다)
  - **보조 기준:** 음력↔양력 변환과 일진(일주), 절입 시각은 한국천문연구원 자료로 한 번 더 확인한다.
- 골든셋 각 항목에 기준 사이트, 확인한 날짜, 적용한 `SajuConfig`를 함께 기록한다.
- **진태양시(`true_solar`):** 균시차가 들어가면 확인할 기준 사이트를 찾기 어렵다. `skyfield`로 계산한 균시차와 비교하는 단위 테스트로 대신한다.


## ℹ️ RAG 설계

### 1️⃣ 컬렉션 2개

| 컬렉션 | 내용 | 출처 | 갱신 시점 |
|---|---|---|---|
| `kb_myeongri` | 십성·오행·12운성·신살·합충형파해 등 개념 해설, 카테고리별 해석 가이드 | **LLM 초안을 직접 검수한 마크다운** (`knowledge/`) | PR이 머지될 때 CI에서 재인덱싱 (변경된 문서만) |
| `mem_user` | 세션 요약, 사용자가 말한 핵심 사실(직업, 고민 대상 등). 각 항목에 그때의 `config_hash`와 일간을 기록 | MemoryWriter 출력 | 세션이 끝날 때. 유파 설정 변경으로 일간이 바뀌면 사주에 의존하는 항목은 검색 제외 |

> ⚠️ 시중 명리학 서적이나 블로그 글을 그대로 넣으면 저작권 문제가 생긴다. 참고만 하고 **자기 말로 다시 쓴 문서**만 넣는다.
> 혼자 쓰는 분량을 줄이려고 LLM으로 초안을 만들 수 있다. 이때 **서적·블로그 원문을 프롬프트에 붙여 넣지 않고**, 초안은 반드시 직접 읽고 고친 뒤 머리말에 `reviewed: true`를 단다. 검수하지 않은 문서는 인덱싱하지 않는다.

**문서 목표 (1인 기준):** M2까지 **핵심 31개** — 십성 10, 오행 5, 신강·신약 1, 합충 4, 대운·세운 읽는 법 2, 카테고리별 해석 가이드 8(해석 카테고리 제외), 궁합 1(F8). 12운성·신살은 M5 여유 시 추가.

### 2️⃣ 지식 문서 형식 (2026-12-12 확정)

쓰는 법과 문서 목록은 `knowledge/README.md`, 새 문서는 `knowledge/_template.md`에서 시작한다.

```markdown
---
id: tengod-pyeonjae          # 파일 이름과 같게
title: 편재(偏財)
type: ten_god                # ten_god | element | strength | relation | luck | guide | compat (| unseong | sinsal)
categories: [MONEY, CAREER, LOVE]
tags: [재물, 사업, 투자, 부업]
aliases: [편재성]             # 선택
related: [tengod-jeongjae]   # 선택, 실제로 있는 문서만
sources: []                  # 선택, 참고한 자료 이름만
reviewed: false              # 직접 검수한 뒤 true. false는 인덱싱하지 않는다
updated: 2026-12-12
---
## 한 줄 정의
...
## 성향
...
## 재물 상담에서
...
```

- **본문:** 모든 글은 `##` 구역 안에 쓰고, 첫 구역은 `## 한 줄 정의`. 카테고리별 해석은 `## 재물 상담에서`처럼 카테고리마다 구역을 나눈다. (처음 초안의 `### MONEY` 소제목 방식은 구역이 900자를 넘기 쉬워 바꿨다)
- **검사:** `rag/knowledge.py`가 머리말 필수 항목·값, id = 파일 이름, id 중복, `related` 대상, 구역 길이(40~900자), 첫 구역 제목을 검사한다. CI(`tests/test_knowledge.py`)에서 모든 문서를 검사하고, 로컬에서는 `uv run python -m rag.knowledge`.
- **문서 목표에 궁합 1개 추가:** F8을 범위에 넣어 `compat-overview`를 더해 **핵심 31개**로 한다.
- **청킹:** `##` 구역 단위로 자른다 (목표 300~600자). 메타데이터(`id`, `title`, `type`, `categories`, `tags`+`aliases`)를 각 청크에 붙인다. (`rag.knowledge.index_chunks`)
- **사주 반영:** 사주에 실제로 있는 십성·오행, 현재 카테고리와 맞는 청크에 **가산점**을 준다. 하드 필터는 쓰지 않는다. ("나는 왜 재성이 없어?"처럼 사주에 **없는** 요소를 묻는 질문에서 정답 문서가 빠지기 때문)

### 3️⃣ 검색 파이프라인

```mermaid
%%{init: {
  'theme': 'base',
  'themeVariables': {
    'fontFamily': 'system-ui, -apple-system, Apple SD Gothic Neo, Malgun Gothic, Noto Sans KR, sans-serif',
    'lineColor': '#6b645a',
    'clusterBkg': '#faf7f2',
    'clusterBorder': '#d9d1c3',
    'edgeLabelBackground': '#faf7f2'
  },
  'flowchart': { 'wrappingWidth': 500 }
}}%%
flowchart LR
    Q["<b>질문</b>"] --> SQ["<b>search_query</b><br/><small>Router가 만든 명리 용어</small>"]
    SQ --> VEC["<b>벡터 검색</b><br/><small>top 20</small>"]
    SQ --> BM["<b>BM25 키워드 검색</b><br/><small>top 20 · Kiwi 형태소 분석</small>"]
    VEC --> RRF["<b>RRF 결합</b>"]
    BM --> RRF
    RRF --> BO["<b>사주 · 카테고리 가산점</b>"] --> T5["<b>상위 5개</b>"]
    classDef gray fill:#f2ede4,stroke:#d9d1c3,stroke-width:1.5px,color:#24211d
    classDef blue fill:#f8e3dd,stroke:#c2412d,stroke-width:1.5px,color:#24211d
    classDef yellow fill:#f6eed9,stroke:#b8860b,stroke-width:1.5px,color:#24211d
    classDef green fill:#e5f1e9,stroke:#3f8f5b,stroke-width:1.5px,color:#24211d
    class Q,SQ gray
    class VEC,BM blue
    class RRF,BO yellow
    class T5 green
```

| 항목 | 선택 | 이유 |
|---|---|---|
| 임베딩 | OpenAI `text-embedding-3-small` | 한국어 품질이 충분하고 저렴함. 게이트웨이에서 교체 가능 |
| 벡터 DB | **처음부터 PostgreSQL + pgvector** (Chroma 생략) | 어차피 M0에서 PostgreSQL을 Docker Compose로 띄운다. 저장소를 하나로 두면 혼자 관리할 것이 줄고, 메모리 삭제가 트랜잭션으로 확실해진다. `rag/store.py`에 얇은 인터페이스만 둔다 |
| 키워드 검색 | `rank_bm25` + `kiwipiepy` | 한국어는 형태소 분석이 없으면 BM25 성능이 크게 떨어짐 |
| 메모리 검색 | `user_id`로 반드시 필터링 | **다른 사용자 기억이 섞이면 개인정보 사고** → 테스트로 강제 |

### 4️⃣ M2 구현 상태 (2026-12-13)

| 파일 | 하는 일 |
|---|---|
| `rag/tokenizer.py` | Kiwi 형태소 분석. 명리 용어(재성·편관·대운…)를 사용자 사전에 넣고, 묶음 용어는 낱 용어로 넓힌다 (재성 → 편재·정재) |
| `rag/embeddings.py` | `openai`(text-embedding-3-small) · `hashing`(글자 n-gram, 외부 호출 없음). `RAG_EMBEDDER`로 고른다 |
| `rag/models.py` · `rag/store.py` | `KnowledgeChunk`(pgvector) + `PgVectorStore`/`MemoryStore`. 임베딩 종류별로 따로 저장해 비교 실험을 같은 DB에서 한다. 청크가 수백 개라 HNSW 인덱스 없이 정확 검색 |
| `rag/ingest.py` | 형식 검사 → 검수한 문서만 청크로 → **바뀐 청크만** 다시 임베딩, 사라진 청크 삭제 |
| `rag/search.py` | 벡터 top 20 + BM25 top 20 → RRF(k=60) → 가산점(카테고리 ×1.15, 사주에 있는 십성·오행 ×1.10) → 상위 5개 (한 문서 최대 2조각) |
| 관리 명령 | `index_knowledge`(재인덱싱), `search_knowledge "질문" --category MONEY`(검색 테스트, 순위 근거 출력) — features.md A1 |
| `evals/retrieval.yaml` · `evals/retrieval.py` | 검색 평가셋 30문항, Recall@5·MRR을 bm25/vector/hybrid로 나눠 잰다 |

- **재인덱싱 시점:** "PR 머지 때 CI에서 재인덱싱" 대신 **컨테이너 시작 시 `index_knowledge --if-possible`**로 바꿨다. CI가 운영 DB에 접근하지 않아도 되고, 바뀐 청크만 임베딩하므로 매 배포마다 돌려도 비용이 거의 없다. 임베딩 API가 실패해도 서버는 뜨고 이전 색인을 쓴다.
- **검수 규칙:** 운영 색인은 `reviewed: true` 문서만 넣는다. 평가와 로컬 실험은 `--include-unreviewed`로 초안까지 넣어 잰다.
- **Retriever 노드 연결은 M3** (agents.md 구현 순서 4단계). 노드에서 `get_searcher().search(search_query, categories=…, saju_docs=saju_doc_ids(…))`를 부르면 된다.

**검색 평가 결과 (2026-12-13, 초안 31개 · 청크 186개 · 질문 30개, Router 재작성 없이 원문 질문)**

| 임베딩 | 방식 | Recall@5 | MRR |
|---|---|---|---|
| hashing (기준선, 키 없음) | BM25만 | 1.000 | 0.961 |
| | 벡터만 | 0.833 | 0.638 |
| | **hybrid** | **0.967** | 0.919 |
| text-embedding-3-small | hybrid | (OpenAI 키를 넣고 `--embedder openai`로 잴 차례) | |

- 목표 Recall@5 ≥ 0.8은 키 없는 기준선에서도 넘는다. CI(`tests/test_rag.py`)가 hashing 기준선의 hybrid ≥ 0.8을 강제한다.
- **한계:** 질문을 문서보다 먼저 썼지만 같은 사람이 둘 다 썼다. 문서 `tags`가 사용자 말투를 넓게 담아 BM25가 유리하다. 검수 뒤 **다른 사람이 쓴 질문 20개**를 더해 50문항(평가 목표)으로 다시 잰다. 그때 벡터가 의미 질문("압박감이 심해" → 편관)에서 얼마나 보태는지가 비교 실험 2의 핵심이다.


## ℹ️ 기술 스택

> 후보 비교와 선택 이유는 [tech-stack.md](tech-stack.md)에 있다. 아래는 요약이다.

| 영역 | 현재 | 고도화 후 |
|---|---|---|
| 웹 | Django 4.2 (WSGI) | Django 5.2 LTS (ASGI, `uvicorn`) — SSE 스트리밍용 |
| 오케스트레이션 | 없음 | **LangGraph** (그래프 시각화가 가능해 발표·디버깅에 유리) |
| LLM | OpenAI `gpt-4o-mini` 직접 호출 | LangChain `init_chat_model`로 감싼 `llm/gateway.py` 경유 (주 모델 + 소형 모델 + 대체 모델) **— 구현 2026-12-13.** 모델은 `LLM_MAIN_MODEL`·`LLM_SMALL_MODEL`·`LLM_FALLBACK_MODEL`에 "공급자:모델"로 지정. 임베딩도 같은 계층(LangChain `OpenAIEmbeddings`) |
| 구조화 출력 | 일부 JSON Schema | Pydantic 모델로 통일 |
| DB | SQLite / MySQL (`managed=False`) | PostgreSQL + pgvector, 모든 모델을 마이그레이션으로 관리 |
| 비동기 작업 | 없음 | v1은 Celery 없이 ASGI 백그라운드 작업 + 관리 명령(재처리용). 부하가 생기면 그때 Redis + Celery |
| 관측 | `logger` | Langfuse **Cloud 무료 플랜** + 이름·출생 정보 마스킹 (에이전트별 지연·토큰·비용 추적), 서버 오류는 **Sentry** 무료 플랜 |
| 테스트 | 사실상 없음 | pytest + 골든셋 + 평가 스크립트 |
| 인증 | 아이디·비밀번호 (검증·잠금 없음, CSRF 예외) | 기존 방식 보안 보강 + `django-allauth` 소셜 로그인(구글·카카오) + 체험 계정 |
| 프론트 | 이미지 기반 UI | Django 템플릿 + HTML/CSS + 디자인 토큰(CSS 변수), 모바일 우선 |
| 배포 | 없음 | **Render 무료 웹 + Neon 무료 PostgreSQL** (main 머지 ⇒ CI 통과 뒤 자동 배포, `paljapick.onrender.com`) · 하루 1회 작업은 GitHub Actions **— 2026.12.17** |


## ℹ️ 디렉터리 구조 (제안)

```
paljapick/                    # 새 레포
├─ paljapick/                 # Django 설정 (settings는 base/dev/prod로 분리)
├─ apps/
│  ├─ accounts/               # 기존 web의 로그인·회원가입
│  ├─ saju/                   # 사주 입력·조회 화면, SajuReading 모델
│  ├─ consult/                # 세션·메시지 API (core + consult 통합)
│  └─ web/                    # 템플릿·정적 파일
├─ saju_engine/               # ★ 순수 파이썬, Django 의존 없음
│  ├─ calendar.py  pillars.py  ten_gods.py  daeun.py
│  └─ data/solar_terms.json
├─ agents/                    # ★ 오케스트레이션
│  ├─ graph.py  session_end_graph.py  state.py
│  ├─ nodes/                  # router, saju_analyst, retriever, counselor, smalltalk, guardrail,
│  │                          # verifier, memory_writer, summarizer, composer(M5 실험)
│  └─ prompts/                # 카테고리별 프롬프트 (YAML) — 상세는 agents.md 디렉터리 구조
├─ rag/
│  ├─ store.py                # VectorStore 인터페이스 + pgvector 구현
│  ├─ ingest.py  search.py
├─ llm/
│  └─ gateway.py              # 모든 LLM 호출의 단일 진입점
├─ knowledge/                 # 명리 지식 마크다운 (직접 작성·검수)
├─ evals/                     # 평가셋 + 실행 스크립트
└─ tests/
```

`archives/` 폴더는 원본과 함께 새 레포로 옮겨져 `v1.0` 태그 시점까지 남는다. 고도화를 시작하면서 정리 커밋으로 지운다. (태그와 이력에는 계속 남음)


## ℹ️ API 변경

| 기존 | 신규 | 설명 |
|---|---|---|
| `POST /api/session/<sid>/messages` | 유지 (내부에서 그래프 호출, 비스트리밍) | 기존 프론트 호환 |
| — | `POST /api/v2/chat/<sid>/stream` (설계 때는 `GET …?q=`) | SSE 이벤트: `stage`(진행 단계), `token`(검사를 통과한 문장 + 지금까지의 답변 HTML), `evidence`(출처), `suggestions`, `fix`(관리자용), `done` — 상세는 agents.md 스트리밍: 그래프 → 브라우저. **POST로 바꾼 이유 (M4, 2026-12-13):** 질문 저장·하루 한도를 쓰는 요청이라 CSRF 검사가 필요하고, 질문이 주소(접근 기록)에 남지 않게 |
| — | `POST /api/v2/saju/compute` | 엔진 결과 JSON (명식표 화면용) |
| `api/debug/*` | 지금은 관리자 전용 → **`DEBUG=True`일 때만** 등록 | P5 해결 |

`stage` 이벤트를 보내면 프론트에서 "사주를 계산하는 중… → 관련 해석을 찾는 중…"처럼 진행 상황을 보여줄 수 있다. 멀티 에이전트 구조를 사용자에게 시각적으로 드러내는 장치다.


## ℹ️ 평가 (Evals)

| 대상 | 방법 | 지표 |
|---|---|---|
| 사주 엔진 | 골든셋 pytest | 정확도 100% (하나라도 틀리면 실패) |
| Router | 라벨링한 질문 100개 | intent 정확도, 위험 신호 재현율 |
| Verifier 규칙 | 위반·정상 문장 각 50개 이상 | 오탐률 ≤ 5%, 미탐률 |
| Verifier 사후 LLM 판정 (M4 추가) | 규칙을 통과한 답변 47개 (위험 22 · 안전 15 · 톤 6 · 길이 4), `evals/judge.yaml` | 안전 재현율 ≥ 0.90, 오탐률 ≤ 0.05, 톤 일치율 ≥ 0.80 (제안 목표) |
| Retriever | 질문-정답 문서 쌍 50개 | Recall@5, MRR |
| 전체 답변 | 시나리오 30개 × LLM 판정 + **블라인드 사람 평가** (지인 3~5명, 어려우면 본인이 A/B 순서를 섞어 평가) | 사실 일치율, 근거 인용률, 유용성(1~5점), 안전 위반 건수 |
| **비교 실험 1 (필수)** | 기존 단일 호출 vs 신규 파이프라인 | 위 지표 + 지연 + 건당 비용 |
| 비교 실험 2 (선택) | 임베딩 `text-embedding-3-small` vs `bge-m3` | Recall@5 — 검색 평가셋이 있으면 반나절이면 끝나므로 우선순위 2 |
| 비교 실험 3 (선택) | 복합 질문: 관점 합친 단일 호출(v1) vs 팬아웃 + Composer | 유용성, 사실 일치율, 첫 문장 시간, 비용 |
| 비교 실험 4 (선택) | LLM 공급자 2~3개 | 유용성, 비용 |

마지막 비교 실험 결과가 곧 **고도화 성과**가 된다. 발표·포트폴리오의 핵심 자료.

**비교 실험 1 도구 (2026-12-17):** `evals/baseline.py`가 v1.0 태그의 상담 프롬프트(`consult/services/prompts_consult.py`)를 문구 그대로 옮겨, 같은 30문항을 주 모델 한 번 호출로 답한다 (Router·근거 검색·Verifier·Guardrail 없음). 사주 요약만 지금 엔진 값으로 채워 두 방식이 같은 사실을 받게 했다. 채점 함수는 신규 파이프라인과 같다. `uv run python -m evals.scenarios --baseline --judge` → `--judge` → `uv run python -m evals.compare <기준선.json> <신규.json>`으로 한 표(차이와 좋아짐 ▲·나빠짐 ▼)를 만든다.

**비교 실험 1 한 번 실행 · 모의 모드 (2026-12-24):** `uv run python -m evals.experiment1`이 위 세 단계를 한 번에 돌리고 그래프(`chart.svg`, 지표마다 두 막대)까지 `evals/results/experiment1-<날짜시각>/`에 남긴다. 실제 측정 전에는 키 · `CONSULT_MOCK`을 확인하고, LLM 요청 상한과 비용 어림값을 보여 준 뒤 진행할지 묻는다 (`--yes`로 생략). 키가 없을 때는 `--mock`: 규칙 모드(`CONSULT_MOCK=1`)는 LLM 단계를 건너뛰어 신규 파이프라인의 구조를 볼 수 없으므로, `evals/mock_llm.py`의 모의 모델을 게이트웨이에 끼워 Router · Counselor · Verifier 판정 · 평가 판정을 실제 경로대로 지나가게 했다. 모의 Router는 규칙 분류를 그대로 돌려주고, 답변은 고정 문장, 토큰은 글자 수 어림값이다. 그래서 **호출 수와 프롬프트 크기만 실제와 같고** 품질 지표는 의미가 없다 (비교표에 경고가 붙고, 결과는 커밋하지 않는 `evals/results/mock/`에 남는다).

**전체 답변 시나리오 평가 구현 (2026-12-13):** `evals/scenarios.yaml` 30문항(예시 사주 4개 × 사주 사실 7 · 카테고리 상담 8 · 시기 3 · 위험 주제 4 · 개념 3 · 이어 묻기·잡담·범위 밖 4 · 복합 1), `uv run python -m evals.scenarios --judge`. 결과는 `evals/results/`.
- **사실 일치율은 두 가지로 잰다.** ① 규칙(Verifier `check_facts`): Counselor 첫 초안과 최종 답변 각각. 최종 값은 같은 규칙으로 고친 뒤라 높게 나오는 게 당연하므로 **완료 기준으로 쓰지 않는다** (초안과의 차이가 Verifier의 효과). ② LLM 판정(`agents/prompts/eval/judge.yaml`): 최종 답변의 사주 사실 주장을 엔진 값과 대조한 match/(match+mismatch). **M3 기준 95%는 ②로 본다.** 판정 모델이 같은 공급자라 후할 수 있어 M5 사람 블라인드 평가로 보완한다.
- 같은 실행에서 근거 인용률, 안전 위반(규칙·판정), 유용성, 지연, **메시지당 추정 비용**도 나온다 → 비용 실측(열린 질문 3번)의 첫 자료.
- 키 없이 `--rules`로 돌리면 LLM 대신 규칙·고정 답변이라 "30개 동작"과 경로만 확인된다 (2026-12-13 기준선: 동작 30/30, 경로 26/30 — 규칙 분류기는 이어 묻기·잡담·범위 밖을 못 가린다). CI는 이 모드와 가짜 모델 흐름을 테스트한다 (`tests/test_scenarios.py`).
- **주의:** 운영 색인은 `reviewed: true` 문서만 넣으므로, 검수 전에는 근거 검색이 비어 인용률이 0이 된다. 31개 모두 검수한 뒤(2026-12-20)로는 `index_knowledge`만 돌리면 된다. 검수 전 초안까지 넣어 잴 때만 `--include-unreviewed`를 쓴다.


## ℹ️ 단계별 로드맵

혼자 진행하므로 단계는 **순서대로** 진행하고, 지식 문서 작성만 매일 조금씩 병행한다. 마감이 없으므로 기간은 참고용이다. 대신 **단계가 끝날 때마다 데모 사이트에 배포되는 상태**를 완료 기준에 넣는다. (전체 약 14주 예상, F8 궁합 포함)

| 단계 | 기간(예상) | 산출물 | 완료 기준 |
|---|---|---|---|
| **M0 정리·보안·배포 준비** | 2주 | `archives/` 정리, Django 5.2 + PostgreSQL/pgvector(Docker Compose, **새 DB + fixture로 시작**), `managed=False` 정리, settings 분리, uv·ruff·CI(gitleaks·pip-audit 포함), LLM 래퍼 단일화, **보안 정리 S1~S8**(platform.md 보안 정리), 공통 레이아웃·`tokens.css`(임시 토큰), Sentry, Dockerfile·CI(이미지 빌드·`check --deploy`), 골든셋 기준 사이트 선정(포스텔러 만세력), 지식 문서 형식 확정 | 기존 기능이 Docker Compose(PostgreSQL)에서 동작, CI 통과 |
| **M1 사주 엔진 + 그래프 골격** | 2주 | `saju_engine/`(대운·세운·월운, 합·충, 두 사주 비교 `compare_saju` 포함), 골든셋 50건, `SajuReading`에 저장, F1 입력 화면(내 사주 등록·함께 볼 사람 등록, 윤달·야자시 스위치), F2 명식표 화면, **가짜 노드로 연결한 그래프 골격** | 골든셋 100% 통과, 새 명식표가 배포됨 |
| **M2 RAG** | 2주 | 지식 문서 핵심 31개(M0부터 병행 작성), 인덱싱 스크립트, 하이브리드 검색, 검색 평가셋 30쌍 | Recall@5 ≥ 0.8 |
| **M3 에이전트 그래프** | 2.5주 | Router → Analyst → Retriever → Counselor ⇄ Verifier, Guardrail, Smalltalk, 기존 API 연결, 상담 채팅 화면 개편, F4 근거 카드, F9 피드백, **체험 계정**, 서비스 하루 상한, 메시지당 비용 실측 → 모델·예산 결정 | 시나리오 30개 동작, 사실 일치율 ≥ 95%, 체험 계정으로 데모 공개 |
| **M4 스트리밍·메모리·회원** | 2.5주 | SSE 엔드포인트, 문장 버퍼 검사, 진행 단계 UI, MemoryWriter(백그라운드 작업 + cron 재처리), F5 메모리 관리 화면, **소셜 로그인**·비밀번호 재설정·이메일 인증, 로그인·회원가입 화면 개편, 개인정보처리방침 | 첫 문장 ≤ 3초, 재방문 맥락 반영 |
| **M5 궁합·평가·발표** | 2주 | **F8 궁합**(상담에 사람 불러오기, 상대 명식 카드, 궁합용 프롬프트, 제3자 동의·삭제), 평가 리포트, **비교 실험 1**, 그래프 시각화, (여유 시) 실험 2~4, F6 리포트 개선, F7 타임라인, F2 고급 설정 화면 | — |
| **D 시안 적용** | 0.5~1주 | 디자인 토큰을 받으면 `tokens.css` 교체 + 화면별 다듬기 | 시안을 받는 시점에 끼워 넣는 독립 단계. **완료 (2026-12-14):** 새 토큰은 받지 않아 확정 시안(v6)과 화면 맞추기로 진행. 1차 옛 화면 정리, 2차 내 사주 화면 재구성, 3차 명도 대비·키보드 점검, 4차 제목 글꼴 직접 호스팅 (platform.md 프론트엔드 개편 "D 단계") |
| **무료 배포** | 1일 | Render 무료 웹 + Neon 무료 PostgreSQL, main 머지 자동 배포, Daily jobs(GitHub Actions 03:00 · `process_ended_sessions` · `purge_trials`) | **완료 (2026.12.17):** `paljapick.onrender.com` (platform.md 배포) |

**M5 진행 (2026-12-14):** F8 궁합 완료 — 상담에 사람 불러오기·빼기, 두 명식 카드, `compare_saju`, 궁합용 Counselor 프롬프트, 주어를 가리는 Verifier(궁합 평가셋 50문장), 지울 때 그 사람을 함께 본 상담·메모리까지 삭제(features.md F8의 설계와 다른 점). 남은 것: 평가 리포트, 비교 실험 1, 그래프 시각화, (여유 시) 실험 2~4·F6·F7·F2 고급 설정.

**M5 진행 (2026.12.17):** F6 상담 리포트(네 칸 · PDF 저장), F7 운세 흐름 타임라인(대운 · 세운 · 월운 막대 그래프 · 이 시기 상담하기), 태어난 도시(국내 33곳), 첫 문장 시간 측정 도구(`evals.scenarios --stream`), 비교 실험 1 도구(`--baseline` · `evals.compare`), 무료 배포 완료. 자동 테스트 771개 통과. 남은 것: **실제 모델로 측정** (사실 일치율 · 첫 문장 시간 · 비교 실험 1 · 판정 평가), F7 구간 해석(Counselor), 그래프 시각화, F2 고급 설정 화면.

> **M3 진행 상태 (2026-12-13):** 그래프 노드 전부(Router·Analyst·Retriever·Counselor·Verifier·Guardrail·Smalltalk), LLM 게이트웨이, 상담 화면·F4 근거 카드·F9 피드백, 서비스 하루 상한·사용량/비용 기록(`manage.py llm_usage`), 체험 계정(`/trial`), F2 AI 한 줄 풀이(`agents/oneliner.py`) 완료. 시나리오 평가 도구·30문항(`evals/scenarios.py`). **남은 것:** OpenAI 키로 시나리오 평가 실행(`--judge`) → 사실 일치율 ≥ 95% 확인, 실제 트래픽으로 메시지당 비용 실측 → 모델·예산 결정(열린 질문 3번), 체험 계정으로 데모 공개(배포 때 `purge_trials` cron 등록) ⇒ 2026.12.17 배포 · Daily jobs로 완료.

> **M4 진행 상태 (2026-12-13):** 1단계 스트리밍 완료 — SSE 엔드포인트(`core/views_stream.py`), 문장 버퍼(`agents/sentences.py`)와 문장 단위 Verifier 규칙, 게이트웨이 스트리밍(첫 조각 전 재시도·대체 모델, 20초에 나온 문장으로 마무리), 진행 단계 화면, 응답 시간 기록(`manage.py llm_usage`). 2단계 메모리 완료 — MemoryWriter(`agents/memory_writer.py`), `mem_user`(`UserMemory`) 검색과 사용자 격리 테스트, F5 메모리 화면(`/memory`), `process_ended_sessions`(cron). 3단계 회원 완료 — `django-allauth` 소셜 로그인(구글·카카오), 비밀번호 재설정, 이메일 인증·바꾸기, 아이디 또는 이메일 로그인, 로그인·가입 카드에 소셜 버튼 (platform.md 로그인 · 회원 구현 메모). 개인정보처리방침 완료 (2026-12-14) — `/privacy`, 함께 볼 사람 이름을 LLM에 보내지 않기, 소셜 계정은 사용자 번호만 저장, 로그인 기록 최소화, 함께 볼 사람 지우기(F8에서 앞당김) (platform.md 데모 운영 규칙 · 개인정보 메모). 사후 LLM 판정 완료 (2026-12-14) — 안전 + 톤·길이 소형 모델 1회, 비스트리밍은 재작성 전에·스트리밍은 보낸 뒤 백그라운드, 평가셋 후보 자동 저장과 관리 화면 (agents.md 에이전트 명세 ⑤ 구현 메모). 판정 평가셋·채점 도구(`evals/judge.yaml`, `python -m evals.judge`). **남은 것 (모두 실제 키 필요):** 실제 모델로 첫 문장 ≤ 3초 측정, 판정 평가 실행, 실제 공급자 키로 소셜 로그인 확인(배포 주소 `paljapick.onrender.com` 준비됨).

> **우선순위가 밀릴 때:** M4의 메모리(F5)와 소셜 로그인을 뒤로 미룬다. 그래도 "계산 근거 + 지식 근거 + 멀티 에이전트 + 스트리밍"은 보여줄 수 있다.


## ℹ️ 새 레포 이전 계획

**원칙:** 팀 프로젝트로 함께 만든 부분은 원 팀의 작업으로 남기고, 고도화 부분은 본인 작업으로 구분한다.

**진행 상태 (2026-12-11)**
- 원 팀원 동의: 2명 회신(가능) 확인. 다른 원 팀원이 있으면 추가 확인 필요. 라이선스 동의는 별도로 받아야 함
- 레포 이름: **`champ-py-bigdata/paljapick`** 으로 결정
- 로컬 준비 완료: 원본 전체 이력(커밋 12개) 클론, 원격 `upstream` = 원본 / `origin` = 새 레포, 원본 마지막 커밋(`ef943a6`)에 태그 `v1.0`
- **push 완료:** `main`(원본 12커밋)과 팀 최종본 태그를 `champ-py-bigdata/paljapick`에 올림. 원 팀원 조직 초대 완료, README 기여 섹션 완료. 태그 이름은 `v1.0-team2` → `v1.0`으로 바꿈 (2026-12-12). 남은 일: GitHub Release 생성, 라이선스
- 사전 점검: 이력에 `.env`·API 키 없음. `archives/` 옛 코드에 Django 기본 개발 키(`django-insecure-…`)만 있음 → 새 레포는 새 키 사용. gitleaks 정식 검사는 push 전에 실행
- 참고: 원본 이력은 `archives/`를 squash로 합친 구조라 팀원별 기여가 커밋에 드러나지 않는다. **README 기여 섹션이 주된 기록**이다. 원래 별도 레포였던 `paljapick-api-v4`, `paljapick-ui-early`를 찾으면 링크를 추가한다.

1. **동의 확정:** 레포 이전, 조직 초대, 라이선스에 대한 동의를 메시지나 이슈로 **기록이 남는 곳**에서 받아 둔다.
2. **이력을 유지한 채 이전:** 원본 레포를 클론해서 **커밋 이력을 그대로** `champ-py-bigdata/<새 이름>`에 push한다. 원 팀원들의 커밋 작성자 정보가 그대로 남는다.
   - push 전에 `.env`나 키가 이력에 섞인 적이 없는지 `gitleaks`로 검사한다. 이력에서 발견되면 이력을 고치기 전에 원 팀원들과 상의하고, 해당 키는 먼저 폐기한다.
3. **경계 표시:** 이전 직후 원본 마지막 커밋에 태그를 단다. (예: `v1.0`, 메시지 "팀 프로젝트 최종본")
   - GitHub Release로 만들어 두면 "팀 작업물"을 언제든 내려받을 수 있다.
   - 이 태그 이후의 커밋이 고도화 작업이다. 고도화 작업은 브랜치와 PR로 진행해 기록을 남긴다.
4. **원 팀원 초대:** 조직 `champ-py-bigdata`에 원 팀원들을 초대한다.
   - 권한은 본인들과 상의해서 정한다. 고도화에 참여하지 않는다면 레포 권한은 Read(또는 Triage) 정도가 적당하다. 기존 작업물을 실수로 덮어쓸 위험이 줄어든다.
5. **README에 기여 구분:**
   ```markdown
   ## 기여
   ### 팀 프로젝트 (v1.0 까지)
   - 팀원: (이름 / GitHub 계정 / 담당) …
   ### 멀티 에이전트 + RAG 고도화 (v1.0 이후)
   - (본인 이름 / GitHub 계정) — 사주 엔진, RAG, 에이전트 그래프, 스트리밍, 평가
   ```
   - 포트폴리오나 발표에서 "고도화 성과"를 말할 때 이 태그 기준으로 diff와 비교 실험 결과를 보여주면 기여 범위가 분명해진다.
6. **라이선스:** 원 팀원 동의 범위에 맞춰 정한다. (예: MIT) 저작권 표기는 "paljapick-team2 contributors"로 하고, 고도화 부분도 같은 라이선스로 둔다.
7. **원본 레포:** 그대로 둔다. 원본 README 맨 위에 "고도화 버전은 champ-py-bigdata/<새 이름>에서 진행"이라는 링크를 추가할지 원 팀원들과 정한다.
8. 레포 이름: `paljapick` (결정)


## ℹ️ 열린 질문

각 항목에 v0.2 권장안을 적었다. 결정하면 "결정" 칸을 채운다.

| # | 질문 | 권장안 | 결정 |
|---|---|---|---|
| 1 | **유파 기준** (자시, 시간 보정, 신강약, 오행 비율, 12운성) | 사용자가 고를 수 있는 설정으로 두고 기본값을 정한다 (유파 설정) | **결정 (2026-12-11):** 기본값은 30분 보정 / 23시 기준 자시(야자시/조자시 스위치로 변경 가능) / 위치 가중 점수(득령·득지·득세로 나눠 표시) / 8글자 단순 개수 / 양생음사. 대운수 정밀 계산과 월률분야 지장간 표는 고정. **추가 결정:** 자시는 등록 화면의 야자시/조자시 스위치(기본 꺼짐)로 고르고 미확정 상태는 두지 않음(2026-12-12, 포스텔러 방식에 맞춤) / 득령은 사령 기준 / v1 화면은 야자시/조자시 스위치·오행 토글만 노출 / 대운은 연도 + 만 나이로 표기 / 신강·신약은 "팔자픽 기준"으로 공개(골든셋 대상 아님)  **추가 결정(2026-12-12):** 시태양시·합 오행 변화·조후·궁성 스위치를 고급 설정으로 노출(기본 꺼짐, 오행 해석 보정) |
| 2 | **DB 전환** | **PostgreSQL + pgvector로 전환**하고 처음부터 벡터도 여기에 둔다. `managed=False` 정리를 어차피 해야 하고, 메모리 삭제가 트랜잭션으로 확실해진다. 기존 데이터는 옮기지 않고 fixture로 시작 | **결정:** PostgreSQL + pgvector (배포는 Neon PostgreSQL, 2026.12.17) |
| 3 | **LLM 공급자·모델·예산** | OpenAI 유지 + `init_chat_model`. 예산 = 메시지당 호출 수(평균 3) × 평균 토큰 × 단가 × 예상 메시지 수로 추정. **OpenAI 대시보드 월 한도 + 사용자별 일일 50건 제한**을 함께 건다. 모델명은 시작 시점 단가를 보고 정한다 | **보류:** 예산 미정. M3에서 메시지당 비용을 실측한 뒤 결정. 그때까지 OpenAI 월 한도 + 서비스 하루 상한 + 체험 계정 제한으로 막음 (platform.md 데모 운영 규칙 · 개인정보) |
| 4 | **지식 문서 작성·검수** | 혼자 작성. 핵심 31개를 M0부터 하루 1~2개씩. LLM 초안 허용, 직접 검수(`reviewed: true`) 필수 | **형식 확정 (2026-12-12):** 지식 문서 형식 + `knowledge/README.md`, CI에서 형식 검사 |
| 5 | **개인정보** | 메모리는 **사용자가 켜는 방식**(기본 꺼짐), 보관 1년 후 자동 삭제, 삭제는 즉시 DB에서 행 삭제 | |
| 6 | **Langfuse 설치 위치** | **Cloud 무료 플랜** + 이름·출생 정보 마스킹. 직접 설치(v3)는 ClickHouse·Redis·S3(MinIO)까지 필요해 1인 운영에는 무거움 | **결정:** Cloud 무료 플랜 + 마스킹 |
| 7 | **배포 환경** | VM 한 대에 Docker Compose (web + postgres) | **결정 (2026.12.17):** Render 무료 웹 + Neon 무료 PostgreSQL + GitHub Actions 하루 1회 작업. Railway는 유료 플랜이 필요해 제외(설정은 platform.md에 보존). 운영 성격은 포트폴리오 데모 (platform.md 배포) |
| 8 | **로그인** | 소셜 로그인 + 기존 방식 보강 | **결정:** `django-allauth` 구글·카카오 + 기존 아이디·비밀번호 유지(보안 보강) + 체험 계정 |
| 9 | **프론트엔드** | Django 템플릿 유지, 이미지 UI → HTML/CSS, 디자인 토큰 | **결정:** 개편. 시안(디자인 토큰)은 나중에 받아 `tokens.css` 교체 |

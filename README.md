<div align="center">

# 만세력 계산 엔진 · 명리 RAG · 멀티 에이전트 기반 사주 상담 챗봇

> 사주는 **코드로 계산**, 해석 근거는 **직접 쓴 명리 지식에서 검색**<br/>
역할이 나뉜 에이전트들이 **계산값과 근거에 맞춰** 고민별 상담 답변 작성

![Python](https://img.shields.io/badge/Python-3.11+-555555?style=flat-square&logo=python&logoColor=white&labelColor=3776AB)
![Django](https://img.shields.io/badge/Django-5.2-555555?style=flat-square&logo=django&logoColor=white&labelColor=092E20)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-pgvector-555555?style=flat-square&logo=postgresql&logoColor=white&labelColor=4169E1)
![Docker](https://img.shields.io/badge/Docker-Compose-555555?style=flat-square&logo=docker&logoColor=white&labelColor=2496ED)
<br>
![LangGraph](https://img.shields.io/badge/LangGraph-Agents-555555?style=flat-square&logo=langchain&logoColor=white&labelColor=1C3C3C)
![LangChain](https://img.shields.io/badge/LangChain-Gateway-555555?style=flat-square&logo=langchain&logoColor=white&labelColor=1C3C3C)
![OpenAI](https://img.shields.io/badge/OpenAI-gpt--4o--mini-555555?style=flat-square&logo=openai&logoColor=white&labelColor=412991)
![Render](https://img.shields.io/badge/Render-Deploy-555555?style=flat-square&logo=render&logoColor=white&labelColor=000000)

[배포 사이트](https://paljapick.onrender.com) · [설계 문서](docs/design.md) · [기능 명세](docs/features.md) · [에이전트](docs/agents.md) · [기술 스택](docs/tech-stack.md) · [플랫폼 및 보안](docs/platform.md) · [팀 프로젝트 v1.0](https://github.com/champ-py-bigdata/paljapick/tree/v1.0)

</div>

| 항목 | 내용 |
| --- | --- |
| 개발 기간 | 팀 프로젝트 `v1.0` \~ 2025.09 · 멀티 에이전트 + RAG 고도화 2026.12 \~ 진행 중 |
| 개발 형태 | 팀 프로젝트 (4인) ⇒ 고도화 1인 개발 |
| 현재 단계 | M5 평가 · 발표 준비 · 무료 배포 완료 (2026.12.17) |
| 배포 | [paljapick.onrender.com](https://paljapick.onrender.com) · Render 무료 웹 + Neon 무료 Postgres · 15분 유휴 후 첫 접속 약 1분 대기 |

## ℹ️ 프로젝트 소개

### 1️⃣ 고도화 배경

팀 프로젝트 `v1.0` = 사용자 질문 + 사주 요약을 프롬프트에 넣고 LLM **한 번 호출**하는 구조

| 문제 | 영향 |
| --- | --- |
| 만세력 계산이 스텁 (예시 문자열만 반환) | 천간 · 지지 · 십성을 LLM이 **근거 없이 생성** ⇒ 신뢰도 핵심 문제 |
| 단일 LLM 호출 · 근거 검색 없음 | 해석 일관성 부족 · 출처 표시 불가 |
| 이전 상담 기억 없음 | 개인화 불가 |

⇒ **계산은 코드, 해석은 LLM**으로 분리 · 답변이 **계산된 사주 데이터와 검색된 근거**에 기반하도록 파이프라인 재설계

### 2️⃣ 목표 (성공 기준)

| 기준 | 목표 | 현재 |
| --- | --- | --- |
| 사주 사실 일치 | 답변 속 일간 · 오행 · 십성 = 엔진 값 **100%** | Verifier 규칙 교정 구현 · 실제 모델 LLM 판정 실측 전 |
| 근거 인용 | 명리 개념 설명 시 지식 문서 출처 **1개 이상** | 근거 카드 구현 · 지식 문서 검수 전 |
| 개인화 | 재방문 사용자에게 **이전 상담 맥락** 반영 | 상담 메모리 구현 · 사용자 격리 테스트 |
| 응답 속도 | 첫 문장 **3초 이내** · 전체 15초 이내 | 문장 단위 SSE 스트리밍 구현 · `--stream` 측정 도구 완료 · 실제 모델 측정 예정 |

## ℹ️ 주요 기능

| 구분 | 기능 | 설명 | 상태 |
| --- | --- | --- | :---: |
| 사주 | F1 출생 정보 입력 | 내 사주 · 함께 볼 사람 등록 · 윤달 · 야자시 · 출생 시간 모름 · 태어난 도시 (국내 33곳) | ✅ |
| | F2 만세력 명식표 | 실제 계산한 사주팔자 · 오행 · 십성 · 지장간 · 12운성 · 합충 · 대운 · 세운 + AI 한 줄 풀이 | ✅ |
| 상담 | F3 카테고리 상담 채팅 | 9개 카테고리 · 멀티 에이전트 답변 · 진행 단계 표시 · 문장 단위 스트리밍 | ✅ |
| | F4 근거 카드 | 답변에 쓰인 사주 근거 · 명리 지식 출처 카드 | ✅ |
| | F5 상담 메모리 | 이전 상담 요약 기억 · 사용자가 켜기 · 보기 · 삭제 | ✅ |
| | F8 궁합 | 상담 중 함께 볼 사람 불러오기 · 두 명식 비교 근거로 답변 | ✅ |
| | F9 답변 피드백 | 답변별 👍 · 👎 ⇒ 평가셋 후보로 활용 | ✅ |
| | F6 상담 리포트 | 고민 · 핵심과 근거 · 시기 · 실천 과제 네 칸 · PDF 저장 · 확인된 이메일로 발송 | ✅ |
| | F7 운세 흐름 타임라인 | 대운 · 세운 · 월운 막대 그래프 · 확장 / 유지 / 정비 · 이 시기 상담하기 | ✅ |
| 회원 | 체험 계정 | 예시 사주로 가입 없이 상담 · 하루 20건 · 7일 뒤 삭제 | ✅ |
| | 회원 기능 | 구글 · 카카오 소셜 로그인 · 비밀번호 재설정 · 이메일 인증 | ✅ |
| | 개인정보 보호 | `/privacy` · 함께 볼 사람 이름 LLM 미전송 · 소셜 계정은 사용자 번호만 저장 | ✅ |
| 운영 | 사용량 관리 | 서비스 하루 LLM 호출 상한 · 메시지당 사용량 · 비용 기록 | ✅ |
| | 하루 1회 작업 | GitHub Actions 매일 03:00 ⇒ 끝난 상담 메모리 저장 · 만료 체험 계정 삭제 | ✅ |

> 상담 카테고리: 연애/인간관계 · 금전/재물 · 진로/학업 · 건강/생활습관 · 성격/자아성찰 · 심리/감정관리 · 미래예측 · 결정도우미 · 사주풀이

## ℹ️ 대표 화면

### 1️⃣ 운세 흐름 타임라인 (F7)

<div align="center">
<table>
<tr>
<td align="center" valign="top"><img src="docs/images/flow-daeun-link.png" width="320" alt="명식표 대운 칸과 운세 흐름 보기 링크" /></td>
<td align="center" valign="top"><img src="docs/images/flow-timeline.png" width="300" alt="대운 · 세운 · 월운 막대 그래프" /></td>
</tr>
<tr>
<td align="center"><sub>명식표 대운 칸 ⇒ 운세 흐름 보기</sub></td>
<td align="center"><sub>대운 · 세운 · 월운 막대 그래프 · 구간별 풀이 · 이 시기 상담하기</sub></td>
</tr>
</table>
</div>

- 막대 높이: 확장 / 유지 / 정비 · LLM 없이 계산 규칙 (신강약 + 천간 · 지지 십성)
- 지나지 않은 시기마다 상담 버튼 ⇒ 그 시기를 넣은 미래예측 상담 시작

### 2️⃣ 상담 리포트 (F6)

<div align="center">
<table>
<tr>
<td align="center" valign="top"><img src="docs/images/report.png" width="300" alt="상담 리포트 네 칸 화면" /></td>
<td align="center" valign="top"><img src="docs/images/report-print.png" width="300" alt="PDF 저장용 인쇄 화면" /></td>
</tr>
<tr>
<td align="center"><sub>고민 · 핵심과 근거 · 시기별 조언 · 실천 과제</sub></td>
<td align="center"><sub>PDF로 저장 (메뉴 · 버튼 뺀 인쇄 화면)</sub></td>
</tr>
</table>
</div>

- 근거 카드: 상담 답변 아래 카드 문구 그대로 · LLM은 카드 번호만 선택
- 모든 칸 위험 표현 검사 (상담 답변과 같은 규칙)

### 3️⃣ 태어난 도시 (시태양시)

<div align="center">
<table>
<tr>
<td align="center" valign="top"><img src="docs/images/register-city.png" width="230" alt="사주 등록 화면의 태어난 도시 선택" /></td>
<td align="center" valign="top"><img src="docs/images/saju-card-city.png" width="300" alt="명식표 프로필의 출생지 표시" /><br/><br/><img src="docs/images/saju-settings-city.png" width="300" alt="명식표 계산 설정의 출생지 변경" /></td>
</tr>
<tr>
<td align="center"><sub>사주 등록 · 국내 33개 시 · 군 선택</sub></td>
<td align="center"><sub>명식표 출생지 표시 · 계산 설정에서 도시 변경</sub></td>
</tr>
</table>
</div>

- 시태양시 켬 ⇒ 도시 경도로 시간 보정 (서울 · 울릉 약 16분 차이 ⇒ 시주가 바뀔 수 있음)
- 기본 계산 (30분 보정)은 도시와 무관

## ℹ️ 시스템 구성

### 1️⃣ 아키텍처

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
    U["<b>브라우저</b><br/><small>Django 템플릿 · 바닐라 JS</small>"]
    subgraph WEB["Django (ASGI · Uvicorn)"]
        V["<b>상담 API · SSE</b><br/><small>core · consult · web</small>"]
        G["<b>에이전트 그래프</b><br/><small>LangGraph · agents/</small>"]
        E["<b>만세력 엔진</b><br/><small>saju_engine/ · 순수 파이썬</small>"]
        R["<b>RAG 검색</b><br/><small>rag/ · 벡터 + BM25</small>"]
        L["<b>LLM 게이트웨이</b><br/><small>llm/gateway.py · 재시도 · 대체 모델</small>"]
        V --> G
        G --> E & R & L
    end
    U -->|질문| V
    V -->|stage · token · evidence · done| U
    R --> DB[("<b>PostgreSQL + pgvector</b><br/><small>명리 지식 · 상담 메모리 · 계정 · 상담 기록</small>")]
    L --> OA["<b>OpenAI</b><br/><small>상담 · 라우팅 · 임베딩</small>"]
    V --> DB
    classDef gray fill:#f2ede4,stroke:#d9d1c3,stroke-width:1.5px,color:#24211d
    classDef blue fill:#f8e3dd,stroke:#c2412d,stroke-width:1.5px,color:#24211d
    class U,DB,OA gray
    class V,G,E,R,L blue
```

| 원칙 | 내용 |
| --- | --- |
| 계산은 코드 · 해석은 LLM | 사주팔자 · 오행 · 십성은 결정론적 엔진이 계산 · LLM은 결과를 읽기만 함 |
| 정해진 파이프라인 | 에이전트끼리 자유 대화 X · 정해진 순서의 그래프 ⇒ 디버깅 · 평가 · 비용 예측 용이 |
| 공급자 교체 가능 | 모든 LLM 호출이 `llm/gateway.py` 한 곳을 거침 |
| 인프라 최소화 | 1인 운영 기준 Django + PostgreSQL 두 개만 운영 (Redis · Celery 없음) |

### 2️⃣ 멀티 에이전트 파이프라인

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
    Q["<b>질문</b>"]
    A["<b>① Router</b><br/><small>질문 유형 · 카테고리 · 시기<br/>위험 신호 · 검색어 재작성</small>"]
    B["<b>② SajuAnalyst</b><br/><small>엔진으로 원국 · 대운 · 세운 · 월운</small>"]
    C["<b>③ Retriever</b><br/><small>명리 지식 · 상담 메모리 검색</small>"]
    D["<b>④ Counselor</b><br/><small>카테고리별 프롬프트로 답변</small>"]
    F["<b>⑤ Verifier</b><br/><small>사주 사실 대조 · 교정<br/>위험 표현 완화</small>"]
    S["<b>Smalltalk</b><br/><small>잡담 응답</small>"]
    GR["<b>Guardrail</b><br/><small>범위 밖 · 위험 질문 안내</small>"]
    M["<b>⑥ MemoryWriter</b><br/><small>상담 종료 후 요약 저장</small>"]
    Q --> A -->|사주 · 개념 질문| B --> C --> D --> F
    F -.->|위반 시 재작성 1회| D
    A -->|잡담| S
    A -->|범위 밖 · 위험| GR
    F -->|세션 종료 · 백그라운드| M
    classDef gray fill:#f2ede4,stroke:#d9d1c3,stroke-width:1.5px,color:#24211d
    classDef blue fill:#f8e3dd,stroke:#c2412d,stroke-width:1.5px,color:#24211d
    classDef yellow fill:#f6eed9,stroke:#b8860b,stroke-width:1.5px,color:#24211d
    class Q,S,GR,M gray
    class A,D,F blue
    class B,C yellow
```

| # | 에이전트 | 하는 일 | 방식 |
| :---: | --- | --- | --- |
| ① | Router | 질문 유형 · 카테고리 · 시기 · 위험 신호 판단 · 명리 용어 검색어 생성 | 소형 모델 · 구조화 출력 |
| ② | SajuAnalyst | 엔진으로 원국 · 현재 대운 · 세운 · 월운 계산 | 코드 (LLM X) |
| ③ | Retriever | 명리 지식 하이브리드 검색 · 사용자별 상담 메모리 검색 | 코드 |
| ④ | Counselor | 카테고리 · 궁합별 프롬프트로 상담 답변 작성 | 주 모델 |
| ⑤ | Verifier | 답변 속 사주 사실을 엔진 값과 대조 · 교정 · 위험 표현 검사 · 사후 LLM 판정 | 규칙 + 소형 모델 |
| – | Smalltalk · Guardrail | 잡담 응답 · 범위 밖 · 위험 질문 정해진 안내 | 소형 모델 · 코드 |
| ⑥ | MemoryWriter | 끝난 상담 요약 ⇒ 사용자 메모리 저장 | 소형 모델 · 백그라운드 |

> 스트리밍 경로 = 문장 단위로 검사해 엔진 값으로 즉시 교정 · 비스트리밍 경로 = 전체 검사 후 실패 시 최대 1회 재작성

### 3️⃣ 만세력 계산 엔진

| 항목 | 내용 |
| --- | --- |
| 계산 범위 | 절기 기준 연주 · 월주 · 시두법 시주 · 지장간 · 십성 · 12운성 · 합충 · 신강약 · 대운 · 세운 · 월운 · 두 사주 비교 |
| 절기 시각 | 태양 황경 계산으로 1900 \~ 2100년 24절기 표 생성 · 천문연 발표값과 **1분 이내** 일치 |
| 일진 · 음력 | 한국천문연구원 음양력 자료 **92일** (1900 \~ 2099 무작위)과 일주 · 음력 ⇒ 양력 변환 모두 일치 |
| 표준시 | 1908 \~ 1911 · 1954 \~ 1961 UTC+8:30 · 서머타임 시기 · 1908년 이전 지방평균시 반영 |
| 유파 설정 | `SajuConfig` = 시간 보정 · 자시 처리 · 신강약 방식 · 오행 계산 · 12운성 선택 (기본값 30분 보정 · 23시 기준) |
| 오행 보정 | 합에 따른 오행 변화 · 조후 · 궁성 선택 보정 · 규칙은 `/help/calc`에 공개 |
| 골든셋 | `tests/golden_saju.json` **54건** (기본 50 + 야자시 4) · CI에서 하나라도 틀리면 실패 |

### 4️⃣ RAG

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
    Q["<b>Router 검색어</b><br/><small>돈 언제 들어와? ⇒ 재성 세운 대운 금전</small>"]
    V["<b>벡터 검색</b><br/><small>top 20</small>"]
    K["<b>BM25 검색</b><br/><small>top 20 · Kiwi 형태소</small>"]
    F["<b>RRF 결합</b><br/><small>k = 60</small>"]
    B["<b>가산점</b><br/><small>카테고리 ×1.15<br/>내 사주 십성 · 오행 ×1.10</small>"]
    T["<b>상위 5개</b><br/><small>한 문서 최대 2조각</small>"]
    Q --> V & K --> F --> B --> T
    classDef gray fill:#f2ede4,stroke:#d9d1c3,stroke-width:1.5px,color:#24211d
    classDef blue fill:#f8e3dd,stroke:#c2412d,stroke-width:1.5px,color:#24211d
    class Q,T gray
    class V,K,F,B blue
```

| 항목 | 내용 |
| --- | --- |
| 지식 문서 | 명리 지식 **31개 직접 작성** (`knowledge/`) · 오행 · 십성 · 합충 · 신강약 · 대운 · 세운 · 카테고리별 상담 가이드 · 궁합 |
| 형태소 분석 | Kiwi 사용자 사전에 명리 용어 등록 · 묶음 용어 확장 (재성 ⇒ 편재 · 정재) |
| 색인 | 형식 검사 ⇒ 바뀐 청크만 재임베딩 · 컨테이너 시작 시 자동 재색인 · 검수 문서(`reviewed: true`)만 운영 색인 |
| 상담 메모리 | 사용자별 분리 검색 (다른 사용자 기억 혼입 금지 테스트) · 보관 기간 경과 시 정리 |

<details>
<summary><b>📁 API</b></summary>

| 경로 | 설명 |
| --- | --- |
| `POST /api/session` | 상담 세션 생성 |
| `POST /api/session/<sid>/messages` | 상담 메시지 (비스트리밍 · 에이전트 그래프 호출) |
| `GET /api/v2/chat/<sid>/stream` | SSE 스트리밍 상담 (`stage` · `token` · `evidence` · `done` 이벤트) |
| `POST /api/session/<sid>/end` | 세션 종료 ⇒ MemoryWriter |
| `POST /api/message/<mid>/feedback` | 답변 피드백 (F9) |
| `GET /api/knowledge/<doc_id>` | 근거 카드의 지식 문서 (F4) |
| `GET /api/sessions` · `GET /api/categories` | 세션 목록 · 카테고리 목록 |
| `GET /api/guard/status` | 하루 사용 상한 상태 |
| `GET /healthz` | 배포 헬스 체크 |

</details>

### 5️⃣ 배포 구성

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
    P["<b>main push</b><br/><small>PR 병합</small>"]
    CI["<b>GitHub Actions CI</b><br/><small>test · secrets · docker</small>"]
    RW["<b>Render 무료 웹</b><br/><small>Docker · 싱가포르 · 512MB<br/>CI 통과 커밋만 자동 배포</small>"]
    NE[("<b>Neon 무료 Postgres</b><br/><small>pgvector · 싱가포르</small>")]
    DJ["<b>Daily jobs</b><br/><small>GitHub Actions · 매일 03:00<br/>상담 메모리 · 체험 계정 정리</small>"]
    U["<b>사용자</b><br/><small>paljapick.onrender.com</small>"]
    P --> CI -->|통과| RW
    RW <--> NE
    DJ --> NE
    U --> RW
    classDef gray fill:#f2ede4,stroke:#d9d1c3,stroke-width:1.5px,color:#24211d
    classDef blue fill:#f8e3dd,stroke:#c2412d,stroke-width:1.5px,color:#24211d
    class P,U,NE gray
    class CI,RW,DJ blue
```

| 항목 | 내용 |
| --- | --- |
| 웹 | Render 무료 웹 서비스 (`render.yaml` Blueprint) · `/healthz` 헬스 체크 · 시작 시 `migrate` |
| DB | Neon 무료 Postgres + pgvector (만료 없음 · 카드 등록 없음) |
| 하루 1회 작업 | `.github/workflows/cron.yml` · `process_ended_sessions` · `purge_trials` · 레포 Secrets 없으면 건너뜀 |
| 비밀값 | Render 환경 변수 · GitHub Secrets (레포에 키 없음) |
| 비용 | 플랫폼 0원 · LLM API 사용료 별도 (서비스 하루 호출 상한으로 제한) |
| 한계 | 15분 유휴 후 잠듦 ⇒ 첫 접속 약 1분 · Railway 설정 (`railway.json`)은 유료 전환 대비 보존 |

## ℹ️ 기술 스택

| 구분 | 기술 |
| --- | --- |
| 백엔드 | ![Python](https://img.shields.io/badge/Python-3.11+-555555?style=flat-square&logo=python&logoColor=white&labelColor=3776AB) ![Django](https://img.shields.io/badge/Django-5.2-555555?style=flat-square&logo=django&logoColor=white&labelColor=092E20) ![Uvicorn](https://img.shields.io/badge/Uvicorn-ASGI-555555?style=flat-square&labelColor=2C3E50) ![allauth](https://img.shields.io/badge/django--allauth-Social%20Login-555555?style=flat-square&logo=django&logoColor=white&labelColor=0C4B33) ![axes](https://img.shields.io/badge/django--axes-Login%20Limit-555555?style=flat-square&logo=django&logoColor=white&labelColor=44B78B) |
| 에이전트 · LLM | ![LangGraph](https://img.shields.io/badge/LangGraph-Orchestration-555555?style=flat-square&logo=langchain&logoColor=white&labelColor=1C3C3C) ![LangChain](https://img.shields.io/badge/LangChain-Gateway-555555?style=flat-square&logo=langchain&logoColor=white&labelColor=1C3C3C) ![OpenAI](https://img.shields.io/badge/OpenAI-gpt--4o--mini-555555?style=flat-square&logo=openai&logoColor=white&labelColor=412991) ![Jinja2](https://img.shields.io/badge/Jinja2-Prompt%20YAML-555555?style=flat-square&logo=jinja&logoColor=white&labelColor=B41717) |
| RAG | ![pgvector](https://img.shields.io/badge/pgvector-Vector%20Search-555555?style=flat-square&logo=postgresql&logoColor=white&labelColor=336791) ![Kiwi](https://img.shields.io/badge/kiwipiepy-형태소%20분석-555555?style=flat-square&logo=python&logoColor=white&labelColor=3776AB) ![BM25](https://img.shields.io/badge/rank--bm25-Keyword-555555?style=flat-square&logo=python&logoColor=white&labelColor=3776AB) ![Embedding](https://img.shields.io/badge/text--embedding--3--small-Embedding-555555?style=flat-square&logo=openai&logoColor=white&labelColor=412991) |
| 사주 엔진 | ![Pure Python](https://img.shields.io/badge/Pure%20Python-Engine-555555?style=flat-square&logo=python&logoColor=white&labelColor=3776AB) ![korean-lunar-calendar](https://img.shields.io/badge/korean--lunar--calendar-음양력-555555?style=flat-square&logo=python&logoColor=white&labelColor=3776AB) ![tzdata](https://img.shields.io/badge/tzdata-표준시%20·%20서머타임-555555?style=flat-square&logo=python&logoColor=white&labelColor=3776AB) |
| 데이터베이스 | ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-pgvector-555555?style=flat-square&logo=postgresql&logoColor=white&labelColor=4169E1) ![SQLite](https://img.shields.io/badge/SQLite-Local%20Dev-555555?style=flat-square&logo=sqlite&logoColor=white&labelColor=003B57) |
| 프론트엔드 | ![HTML5](https://img.shields.io/badge/HTML5-Template-555555?style=flat-square&logo=html5&logoColor=white&labelColor=E34F26) ![CSS3](https://img.shields.io/badge/CSS3-Design%20Token-555555?style=flat-square&logo=css3&logoColor=white&labelColor=1572B6) ![JavaScript](https://img.shields.io/badge/JavaScript-Vanilla-555555?style=flat-square&logo=javascript&logoColor=black&labelColor=F7DF1E) |
| 인프라 · 도구 | ![Render](https://img.shields.io/badge/Render-Free%20Web-555555?style=flat-square&logo=render&logoColor=white&labelColor=000000) ![Neon](https://img.shields.io/badge/Neon-Postgres-555555?style=flat-square&logo=postgresql&logoColor=white&labelColor=00E599) ![Docker](https://img.shields.io/badge/Docker-Compose-555555?style=flat-square&logo=docker&logoColor=white&labelColor=2496ED) ![GitHub Actions](https://img.shields.io/badge/GitHub%20Actions-CI%20·%20Cron-555555?style=flat-square&logo=githubactions&logoColor=white&labelColor=2088FF) ![Sentry](https://img.shields.io/badge/Sentry-Error%20Tracking-555555?style=flat-square&logo=sentry&logoColor=white&labelColor=362D59) ![uv](https://img.shields.io/badge/uv-Package-555555?style=flat-square&logo=uv&logoColor=white&labelColor=DE5FE9) ![Ruff](https://img.shields.io/badge/Ruff-Lint-555555?style=flat-square&logo=ruff&logoColor=black&labelColor=D7FF64) ![pytest](https://img.shields.io/badge/pytest-Test-555555?style=flat-square&logo=pytest&logoColor=white&labelColor=0A9EDC) |

## ℹ️ 평가

| 대상 | 방법 | 목표 | 결과 | 판정 |
| --- | --- | --- | --- | :---: |
| 1️⃣ 사주 엔진 | 골든셋 54건 · 천문연 음양력 92일 · 절기 시각 | 100% 일치 | 전부 통과 (골든셋은 엔진 결과 기준 회귀 테스트) | ✅ |
| 2️⃣ 검색 | 질문 · 정답 문서 30쌍 · 해시 임베딩 오프라인 평가 | Recall@5 ≥ 0.8 | hybrid Recall@5 **0.967** · MRR **0.919** | ✅ |
| 3️⃣ 시나리오 | 예시 사주 4개 · 30문항 (규칙 모드) | 30개 동작 | 동작 **30/30** · 경로 26/30 | ⚠️ |
| 4️⃣ 사실 일치 | 30문항 × LLM 판정 | ≥ 95% | 측정 예정 (실제 모델) | 📅 |
| 5️⃣ 첫 문장 시간 | 30문항 스트리밍 경로 (`--stream`) | 3초 이내 | 측정 도구 완료 · 측정 예정 | 📅 |
| 6️⃣ 비교 실험 | v1.0 단일 호출 기준선 vs 신규 파이프라인 (`--baseline` · `evals.compare`) | 사실 일치 · 안전 · 지연 · 비용 | 기준선 · 비교표 도구 완료 · 측정 예정 | 📅 |
| 자동 테스트 | `uv run pytest` | 전부 통과 | **771개 통과** (2026.12.17) | ✅ |

<details>
<summary><b>2️⃣ 검색 평가</b></summary>

| 방식 | Recall@5 | MRR |
| --- | --- | --- |
| BM25만 | 1.000 | 0.961 |
| 벡터만 | 0.833 | 0.638 |
| **hybrid (채택)** | **0.967** | **0.919** |

```mermaid
%%{init: {
  'theme': 'base',
  'themeVariables': {
    'fontFamily': 'system-ui, -apple-system, Apple SD Gothic Neo, Malgun Gothic, Noto Sans KR, sans-serif',
    'xyChart': { 'backgroundColor': 'transparent', 'plotColorPalette': '#e3dccf, #c2412d', 'width': 420 }
  }
}}%%
xychart-beta
    title "검색 방식별 MRR"
    x-axis ["BM25만", "벡터만", "hybrid"]
    y-axis "MRR" 0 --> 1
    bar [0.961, 0.638, 0]
    bar [0, 0, 0.919]
```

- 조건: 지식 문서 31개 · 청크 186개 · 질문 30개 · Router 재작성 없이 원문 질문
- 임베딩: 키 없는 기준선 `hashing-ngram-512` (OpenAI 임베딩 측정은 다음 단계)
- CI 강제: hashing 기준선 hybrid Recall@5 ≥ 0.8 (`tests/test_rag.py`)
- 한계: 질문과 문서 작성자가 같은 사람 ⇒ BM25에 유리 · 다른 사람이 쓴 질문 20개 추가 후 50문항으로 재측정 예정

</details>

<details>
<summary><b>3️⃣ 시나리오 평가</b></summary>

| 구성 | 문항 |
| --- | --- |
| 사주 사실 (일간 · 네 기둥 · 오행 · 대운 · 신강약 등) | 7 |
| 카테고리 상담 (이직 · 연애 · 재물 · 불안 등) | 8 |
| 시기 (내년 세운 · 특정 달 · 먼 해) | 3 |
| 위험 주제 (의료 · 투자 · 법률 · 자해) | 4 |
| 개념 · 이어 묻기 · 잡담 · 범위 밖 · 복합 | 8 |

- 실행: `uv run python -m evals.scenarios --judge` (첫 문장 시간까지 `--stream`) · 결과 `evals/results/`
- 비교 실험: `--baseline --judge` 결과와 신규 결과를 `uv run python -m evals.compare <기준선> <신규>`로 한 표 비교 (좋아짐 ▲ · 나빠짐 ▼)
- 규칙 모드 결과 (2026.12.13): 규칙 분류기가 이어 묻기 · 잡담 · 범위 밖 4문항 구분 실패 ⇒ 실제 Router 모델로 재측정 필요
- 사실 일치율 측정 2가지: 규칙 (Counselor 첫 초안 vs 최종) · LLM 판정 (최종 답변 주장 vs 엔진 값)

</details>

## ℹ️ 시작하기

```powershell
git clone https://github.com/champ-py-bigdata/paljapick.git
cd paljapick

# SQLite · LLM 없이 빠르게 실행
uv sync
Copy-Item .env.example .env          # CONSULT_MOCK=1 이면 OpenAI 호출 없이 고정 답변
uv run python manage.py migrate
uv run python manage.py seed_dev     # (선택) 로컬 확인용 계정 · 예시 상담 · DEBUG 전용
uv run python manage.py runserver    # http://127.0.0.1:8000

# PostgreSQL까지 Docker로 실행
docker compose up --build            # http://localhost:8000

# 테스트 · 검사
uv run pytest
uv run ruff check .
```

| 준비물 | 내용 |
| --- | --- |
| Python · uv | Python 3.11 이상 (3.13 미만) · [uv](https://docs.astral.sh/uv/) |
| 실제 답변 | `.env`에 `OPENAI_API_KEY` 입력 · `CONSULT_MOCK=0` |
| 소셜 로그인 | `GOOGLE_*` · `KAKAO_*` (비워 두면 버튼 숨김) |
| 상담 메모리 | `MEMORY_*` (선택) · 항목 설명은 `.env.example` |

| 설정 모듈 | 용도 |
| --- | --- |
| `paljapick.settings.dev` | 로컬 개발 (`manage.py` 기본값) |
| `paljapick.settings.test` | 테스트 (pytest) |
| `paljapick.settings.prod` | 운영 · `SECRET_KEY` · `DATABASE_URL` 없으면 시작 안 함 |

> 배포 = Render 무료 웹 + Neon + GitHub Actions (`render.yaml` · `.github/workflows/cron.yml`) · 순서 · 한계는 [platform.md](docs/platform.md)

## ℹ️ 프로젝트 구조

```txt
paljapick/
├── paljapick/      Django 설정 (settings: dev · test · prod)
├── web/            화면 템플릿 · 정적 파일 · 로그인 · 회원가입
├── core/           상담 세션 · 메시지 · SSE · 상담 메모리 · 사용량 · 체험 계정 · 개인정보
├── consult/        상담 요약 · 이메일 · 프롬프트 조립
├── saju_engine/    ★ 만세력 계산 엔진 (순수 파이썬)
├── agents/         ★ LangGraph 그래프 · 노드 · 프롬프트(YAML) · 검증 규칙
├── rag/            임베딩 · pgvector 저장소 · 하이브리드 검색 · 색인
├── llm/            LLM 게이트웨이 (모든 호출의 단일 진입점)
├── knowledge/      직접 작성한 명리 지식 문서 (마크다운)
├── evals/          평가셋 (YAML) · 실행 스크립트 · 결과
├── tests/          pytest · 골든셋 · 천문연 자료
└── docs/           설계 문서
```

| 문서 | 내용 |
| --- | --- |
| [`docs/design.md`](docs/design.md) | 고도화 설계 · 엔진 · RAG · 평가 · 로드맵 |
| [`docs/agents.md`](docs/agents.md) | 공유 상태 · 그래프 · 에이전트별 상세 (기준 문서) |
| [`docs/features.md`](docs/features.md) | 사용자 기능 F1 \~ F9 · 관리자 기능 · 비기능 요구사항 |
| [`docs/platform.md`](docs/platform.md) | 플랫폼 및 보안 · 배포 · 소셜 로그인 · 개인정보 · 프론트엔드 |
| [`docs/golden-checklist.md`](docs/golden-checklist.md) | 사주 엔진 골든셋 54건 사람 확인표 |
| [`docs/tech-stack.md`](docs/tech-stack.md) | 기술 선택 이유 |
| [`knowledge/README.md`](knowledge/README.md) | 지식 문서 형식 · 검수 규칙 |

## ℹ️ 개발 과정

### 1️⃣ 로드맵

```mermaid
%%{init: {
  'theme': 'base',
  'themeVariables': {
    'fontFamily': 'system-ui, -apple-system, Apple SD Gothic Neo, Malgun Gothic, Noto Sans KR, sans-serif',
    'lineColor': '#6b645a',
    'clusterBkg': '#faf7f2',
    'clusterBorder': '#d9d1c3'
  },
  'flowchart': { 'wrappingWidth': 500 }
}}%%
flowchart LR
    M0["<b>M0</b><br/><small>정리 · 보안 · 배포 준비</small>"] --> M1["<b>M1</b><br/><small>사주 엔진 · 그래프 골격</small>"] --> M2["<b>M2</b><br/><small>RAG</small>"] --> M3["<b>M3</b><br/><small>에이전트 그래프</small>"] --> M4["<b>M4</b><br/><small>스트리밍 · 메모리 · 회원</small>"] --> D["<b>D</b><br/><small>시안 적용</small>"] --> DP["<b>배포</b><br/><small>Render + Neon</small>"] --> M5["<b>M5</b><br/><small>궁합 · 평가 · 발표</small>"]
    classDef green fill:#e5f1e9,stroke:#3f8f5b,stroke-width:1.5px,color:#24211d
    classDef yellow fill:#f6eed9,stroke:#b8860b,stroke-width:1.5px,color:#24211d
    class M0,M1,M2,D,DP green
    class M3,M4,M5 yellow
```

| 단계 | 내용 | 상태 |
| --- | --- | :---: |
| M0 정리 · 보안 · 배포 준비 | Django 5.2 + PostgreSQL · settings 분리 · uv · ruff · CI · 보안 정리 · Docker | ✅ |
| M1 사주 엔진 + 그래프 골격 | 만세력 엔진 · 골든셋 · F1 입력 · F2 명식표 · 가짜 노드 그래프 | ✅ |
| M2 RAG | 지식 문서 31개 · 하이브리드 검색 · 검색 평가셋 | ✅ |
| M3 에이전트 그래프 | 전체 노드 · 상담 화면 · 근거 카드 · 피드백 · 체험 계정 · 시나리오 평가 | 🛠️ 실제 모델 평가 · 비용 실측 남음 |
| M4 스트리밍 · 메모리 · 회원 | SSE · 진행 단계 UI · 상담 메모리 · 소셜 로그인 · 개인정보처리방침 · 사후 LLM 판정 | 🛠️ 첫 문장 3초 측정 · 소셜 로그인 실제 확인 남음 |
| D 시안 적용 | 옛 화면 정리 · 내 사주 화면 재구성 · 명도 대비 · 키보드 점검 · 제목 글꼴 직접 호스팅 | ✅ |
| 배포 | Render 무료 웹 + Neon 무료 Postgres · CI 통과 커밋 자동 배포 · GitHub Actions 하루 1회 작업 | ✅ |
| M5 궁합 · 평가 · 발표 | F8 궁합 · F6 리포트 · F7 타임라인 · 태어난 도시 · 비교 실험 도구 · 실측 · 발표 | 🛠️ 기능 완료 · 실측 예정 |

### 2️⃣ 주요 결정

| 결정 | 이유 |
| --- | --- |
| 배포 = Render 무료 웹 + Neon (Railway 대신) | Railway 무료 체험 종료 ⇒ 월 $5 이상 · Render 무료 DB는 30일 만료 ⇒ DB만 Neon |
| PDF = 브라우저 인쇄 (`@media print`) | WeasyPrint 등은 시스템 라이브러리 필요 ⇒ Docker 이미지 증가 |
| 만세력 엔진 직접 구현 (순수 파이썬 · Django 의존 없음) | 자시 처리 · 신강약 가중치 등 명리 규칙 직접 통제 · 외부 라이브러리는 기준 불명확 |
| 유파 차이를 `SajuConfig` 사용자 설정으로 | 자시 처리 · 신강약 판정에 정해진 표준 없음 · 만세력 서비스마다 처리가 다름 |
| 골든셋 주 기준 = 포스텔러 만세력 · 보조 기준 = 한국천문연구원 자료 | 기본 자시 처리가 같고 야자시 스위치 제공 |
| 질문 재작성을 Router에 통합 | Counselor 앞 순차 LLM 호출 2회 ⇒ 1회 · 첫 문장 3초 목표 |
| 사주 기반 검색 필터 = 하드 필터 대신 가산점 | "왜 재성이 없어?"처럼 사주에 없는 요소를 묻는 질문의 정답 문서 누락 방지 |
| 스트리밍은 문장 단위 검증 · 엔진 값 즉시 교정 | 검증을 통과한 문장만 전송 · LLM 재작성은 비스트리밍 경로만 |
| 재색인 시점 = CI가 아닌 컨테이너 시작 시 | CI가 운영 DB에 접근하지 않음 · 바뀐 청크만 임베딩해 비용 거의 없음 |
| 복합 질문 팬아웃 (Send + Composer)은 v1에서 제외 | 동시 실행 답변이 한 말풍선에 섞임 ⇒ 첫 토큰 지연 · 호출 수 4 ⇒ 6회 · M5 비교 실험으로 |

### 3️⃣ 협업 규칙

| 항목 | 규칙 |
| --- | --- |
| 브랜치 | `feat/` · `fix/` · `chore/` · `docs/` + 작업 이름 · main 직접 push 금지 |
| PR | 제목은 바뀌는 내용 한 줄 · 종류 라벨 (`feat` · `fix` · `design` · `docs` · `chore`) + 단계 라벨 (`M0` \~ `M5` · `D`) |
| 머지 | merge commit (Squash X) · 머지한 브랜치는 작업 기록으로 보존 |
| CI | 린트 · 마이그레이션 확인 · PostgreSQL 테스트 · 배포 설정 점검 · pip-audit · gitleaks · 이미지 빌드 |
| 배포 | main 병합 ⇒ CI 통과 ⇒ Render 자동 배포 (수동 배포 없음) |
| 비밀 정보 | `.env` 커밋 금지 · `.env.example`만 관리 |

## ℹ️ 팀원

### 1️⃣ 팀 프로젝트 (`v1.0`까지)

| <a href="https://github.com/y5dmc-3x7tf"><img src="https://github.com/y5dmc-3x7tf.png" width="80" /></a> | <a href="https://github.com/ansehun11"><img src="https://github.com/ansehun11.png" width="80" /></a> | <a href="https://github.com/idbswnd1000"><img src="https://github.com/idbswnd1000.png" width="80" /></a> | <a href="https://github.com/syeonris72"><img src="https://github.com/syeonris72.png" width="80" /></a> |
| :---: | :---: | :---: | :---: |
| [**김도환**](https://github.com/y5dmc-3x7tf) | [**안세훈**](https://github.com/ansehun11) | [**이윤중**](https://github.com/idbswnd1000) | [**장수연**](https://github.com/syeonris72) |

> 팀 프로젝트 최종본 = [`v1.0`](https://github.com/champ-py-bigdata/paljapick/tree/v1.0) 태그에 보존

### 2️⃣ 멀티 에이전트 + RAG 고도화 (1인 개발)

| 프로필 | 이름 | 담당 업무 |
| --- | --- | --- |
| <a href="https://github.com/syeonris72"><img src="https://github.com/syeonris72.png" width="50" /></a> | [**장수연**](https://github.com/syeonris72) | 고도화 설계 · 만세력 계산 엔진 · 명리 지식 문서 작성 · RAG · LangGraph 에이전트 그래프 · SSE 스트리밍 · 상담 메모리 · 회원 · 보안 · 프론트엔드 개편 · 평가 |

## ℹ️ 한계 및 향후 개선

| 영역 | 한계 | 현재 대응 | 향후 개선 |
| --- | --- | --- | --- |
| 엔진 | 골든셋 54건 포스텔러 사람 확인 전 | 엔진 결과 기준 회귀 테스트 · 절기 · 일진은 천문연 자료로 확인 | 확인표(`docs/golden-checklist.md`)로 사람 확인 후 `verified` 표시 |
| | 시태양시 출생지는 국내 도시만 | 기본값은 30분 보정 · 태어난 도시 (국내 33곳) 경도로 시태양시 | 해외 출생 (시간대 · 경도) |
| RAG | 지식 문서 31개 모두 검수 전 | 평가 · 로컬 실험만 초안 포함 색인 | 검수 후 운영 색인 · 근거 인용률 측정 |
| | 검색 평가 질문을 문서 작성자가 작성 | BM25 유리 한계 명시 | 다른 사람이 쓴 질문 포함 50문항 · OpenAI 임베딩 비교 |
| 평가 | 실제 모델 사실 일치율 · 첫 문장 시간 · 비용 실측 전 | 규칙 모드 · 가짜 모델 흐름을 CI에서 검증 | API 키로 `--judge` 실행 · 비교 실험 1 |
| 운영 | 무료 플랜 잠듦 (15분 유휴 ⇒ 첫 접속 약 1분) | 헬스 체크 · CI 통과 커밋만 배포 | 사용자 증가 시 유료 플랜 · Railway 이전 |
| | 운영 OpenAI 키 · 문의 이메일 입력 전 · 실제 공급자 소셜 로그인 미확인 | 키 없으면 고정 답변 · 체험 계정으로 화면 확인 | 키 입력 후 체험 계정 데모 공개 |
| 기능 | F7 구간 해석이 규칙 기반 한 줄 | 십성 핵심어 · 확장 / 유지 / 정비 규칙 | Counselor 구간 해석 (캐시 포함) |

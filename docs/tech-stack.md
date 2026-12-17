<div align="center">

# 사주 상담 챗봇의 기술 스택 선택과 근거

> 영역마다 **후보 비교 ⇒ 추천 ⇒ 이유 ⇒ 결정** 정리<br/>
운영 구성 요소 = **Django + PostgreSQL 두 개** · 배포 = Render + Neon 무료<br/>

![Python](https://img.shields.io/badge/Python-3.12%20·%20uv-555555?style=flat-square&logo=python&logoColor=white&labelColor=3776AB)
![Django](https://img.shields.io/badge/Django-5.2%20ASGI-555555?style=flat-square&logo=django&logoColor=white&labelColor=092E20)
![LangGraph](https://img.shields.io/badge/LangGraph-Agents-555555?style=flat-square&logo=langchain&logoColor=white&labelColor=1C3C3C)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-pgvector-555555?style=flat-square&logo=postgresql&logoColor=white&labelColor=4169E1)
![Render](https://img.shields.io/badge/Render-Free-555555?style=flat-square&logo=render&logoColor=white&labelColor=000000)
![Neon](https://img.shields.io/badge/Neon-Free-555555?style=flat-square&logo=postgresql&logoColor=black&labelColor=00E599)

[전체 README](../README.md) · [배포 사이트](https://paljapick.onrender.com) · [설계 문서](design.md) · [기능 명세](features.md) · [에이전트](agents.md) · [플랫폼 및 보안](platform.md)

</div>

| 항목 | 내용 |
| --- | --- |
| 다루는 범위 | 에이전트 프레임워크 · LLM · RAG 구성 요소 · 웹 · 백엔드 · 사주 엔진 · 관측 · 평가 · 프론트엔드 · 개발 환경 · 운영 · 의존성 |
| 정리 방식 | 영역마다 후보 비교 ⇒ 추천 ⇒ 이유 · 결정되면 "결정" 칸 채움 |
| 문서 상태 | 초안 v0.2 (2026.12.11) · 실제 채택 결과 반영 (2026.12.17) |
| 짝 문서 | [design.md](design.md) 아키텍처 · [features.md](features.md) 기능 명세 · [agents.md](agents.md) 멀티 에이전트 |

<details>
<summary><b>📁 v0.2 변경 (1인 개발 반영)</b></summary>

- 운영할 구성 요소를 **Django + PostgreSQL 두 개**로 줄였다. Chroma 생략(처음부터 pgvector), Redis·Celery는 필요해질 때까지 보류, Langfuse는 Cloud 무료 플랜. 그래프 예시 코드를 agents.md 구조에 맞춤.

</details>

## ℹ️ 한눈에 보기 (추천안 · 결정)

| 영역 | 추천 | 대안 | 결정 (2026.12.17 기준) |
| --- | --- | --- | --- |
| 에이전트 오케스트레이션 | **LangGraph** | LangChain `create_agent`, OpenAI Agents SDK, 직접 구현 | ✅ 채택 |
| LLM 연동 · RAG 부품 | **LangChain (부품만 사용)** | LlamaIndex | ✅ 채택 · `init_chat_model` · `OpenAIEmbeddings` |
| LLM | **OpenAI 유지** (주 모델 + 소형 모델) | Claude, Gemini — 평가로 비교 | ✅ OpenAI · 모델 · 예산은 실측 후 확정 |
| 구조화 출력 | **Pydantic v2** | — | ✅ 채택 |
| 임베딩 | **OpenAI `text-embedding-3-small`** | `bge-m3` (로컬, 한국어 강함) | ✅ 채택 · 키 없으면 해시 임베딩 (`RAG_EMBEDDER`) |
| 벡터 DB | **PostgreSQL + pgvector (개발부터)** | Chroma, Qdrant | ✅ 채택 |
| 한국어 키워드 검색 | **`kiwipiepy` + `rank_bm25`** | — | ✅ 채택 |
| 재정렬 (Reranker) | v1 미사용 ⇒ 평가 후 `bge-reranker-v2-m3` | Cohere Rerank | ⏸️ 미사용 |
| 웹 프레임워크 | **Django 5.2 LTS (ASGI)** | FastAPI 별도 서비스 | ✅ 채택 |
| 스트리밍 | **SSE** (`StreamingHttpResponse`) | WebSocket (Django Channels) | ✅ 채택 · 브라우저는 `EventSource` 대신 `fetch` 본문 스트림 (POST · CSRF 헤더) |
| DB | **PostgreSQL** | MySQL 유지 + 벡터 DB 별도 | ✅ 개발 Docker Compose · 운영 Neon |
| 비동기 작업 · 캐시 | **v1: ASGI 백그라운드 작업 + 관리 명령** (Redis · Celery 없음) | Redis + Celery, Django-Q2, Huey | ✅ 채택 · 하루 1회 작업은 GitHub Actions |
| 관측 · 추적 | **Langfuse Cloud (무료 플랜) + 마스킹**, 서버 오류는 **Sentry** | Langfuse 직접 설치, LangSmith | ✅ Sentry · 📅 Langfuse 미연결 (호출 기록은 `manage.py llm_usage`) |
| 인증 | **기존 Django 인증 보강 + `django-allauth` (구글 · 카카오)** + `django-axes` | 소셜 로그인만 | ✅ M4 적용 (2026.12.13) · 로그인 · 가입 화면은 우리 뷰, allauth는 소셜 · 재설정 · 이메일 인증 |
| 배포 | **Render 무료 웹 + Neon 무료 PostgreSQL** | Railway (유료), AWS Lightsail VM, Fly.io | ✅ 2026.12.17 · main 머지 자동 배포 |
| 평가 | **pytest + 직접 만든 LLM 판정** | RAGAS, DeepEval | ✅ 채택 · RAGAS 미사용 |
| 절기 데이터 | **천문 계산 (Meeus VSOP87 축약표)** + 천문연 발표값 대조 | KASI 공공데이터, `skyfield` | ✅ `saju_engine/astro.py`로 1900 \~ 2100 표 생성 |
| 프론트엔드 | **Django 템플릿 유지 + 화면 개편** (HTML/CSS, 디자인 토큰 CSS 변수), 바닐라 JS | HTMX, React | ✅ 채택 · 차트는 ECharts 대신 CSS 막대 · 서버 SVG |
| 패키지 · 개발 도구 | **uv, ruff, pytest, gitleaks, pip-audit** | pip + requirements.txt | ✅ 채택 · gitleaks는 CI · pre-commit 미도입 |
| 로컬 실행 · CI | **Docker Compose (로컬) + GitHub Actions (CI)** | — | ✅ 채택 |


## ℹ️ 랭체인? 랭그래프? — 에이전트 프레임워크

### 1️⃣ 먼저 용어 정리
- **LangChain:** LLM 앱을 만드는 **부품 모음**. 모델 연결, 프롬프트, 문서 로더, 텍스트 분할, 검색기 등. 1.0부터는 `create_agent`라는 간단한 에이전트 생성 함수도 제공한다. (내부적으로 LangGraph 위에서 동작)
- **LangGraph:** 같은 회사(LangChain Inc.)가 만든 **에이전트 흐름 제어 도구**. 여러 단계를 그래프(노드와 화살표)로 연결하고, 단계 사이에 상태를 공유한다.
- 둘은 경쟁 관계가 아니라 **같이 쓰는 관계**다. LangGraph로 흐름을 짜고, 각 단계 안에서 LangChain 부품을 쓴다.

### 2️⃣ 후보 비교

| 후보 | 장점 | 단점 | 팔자픽에 맞는가 |
|---|---|---|---|
| **LangGraph** | 정해진 순서 + 조건 분기 + 재시도 루프를 명확하게 표현. 상태 관리, 스트리밍, 체크포인트 내장. **그래프를 그림으로 출력** 가능 | 처음 배울 개념(State, Node, Edge)이 있음 | ✅ 우리 구조(Router → … → Verifier → 재작성 루프)와 정확히 맞음 |
| LangChain `create_agent` | 몇 줄로 도구를 쓰는 에이전트 완성 | LLM이 도구 호출 순서를 스스로 정함 → 흐름을 통제하기 어려움 | △ Router 이후 "자유 상담" 노드 안에서는 쓸 수 있음 |
| OpenAI Agents SDK | 가볍고, 에이전트 간 넘겨주기(handoff)가 간단 | OpenAI 중심. 정해진 파이프라인보다 대화형 위임에 맞춰져 있음 | △ |
| CrewAI / AutoGen | 역할극처럼 에이전트끼리 대화 | 결과가 매번 달라지고 비용·지연 예측이 어려움 | ❌ 상담 서비스에는 과함 |
| LlamaIndex Workflows | RAG 기능이 강력 | 에이전트 흐름 제어는 LangGraph보다 덜 성숙. LangChain과 같이 쓰면 프레임워크가 두 개가 됨 | △ |
| 직접 구현 (함수 + if문) | 의존성 없음, 가장 단순 | 스트리밍·재시도·상태 추적·시각화를 다 직접 만들어야 함 | △ 규모가 작으면 가능하지만 "멀티 에이전트" 프로젝트로 보여주기 약함 |

### 3️⃣ 추천: LangGraph로 흐름, LangChain은 부품만
- **LangGraph를 쓰는 이유**
  1. 우리 파이프라인은 "정해진 순서 + 조건 분기(잡담이면 건너뛰기) + 검증 실패 시 재작성 루프"다. LangGraph로 표현하기 가장 좋은 형태다.
  2. 단계별 진행 이벤트(`stage`)를 스트리밍하는 기능이 기본으로 들어 있다. features.md F3의 "사주를 살펴보는 중…" 표시에 그대로 쓸 수 있다.
  3. 그래프를 그림으로 뽑을 수 있어서 발표 자료에 바로 쓸 수 있다.
- **LangChain은 이만큼만 쓴다**
  - `init_chat_model`: 모델 공급자 교체 (OpenAI ↔ Claude ↔ Gemini)
  - `with_structured_output`: Pydantic 구조화 출력
  - 텍스트 분할기, 벡터 스토어 연결
- **쓰지 않는 것:** LangChain의 오래된 체인 클래스(`LLMChain`, `RetrievalQA` 등). 버전이 바뀌면서 자주 폐기되고, 안에서 무슨 일이 일어나는지 보기 어렵다.

```python
# agents/graph.py — 모양만 미리 보기 (구조의 기준은 agents.md LLM)
from langgraph.graph import StateGraph, START, END

g = StateGraph(ConsultState)
g.add_node("router", router)
g.add_node("saju_analyst", saju_analyst)
g.add_node("retriever", retriever)
g.add_node("counselor", counselor)        # 내부에서 문장 버퍼 + 규칙 검사
g.add_node("smalltalk", smalltalk)
g.add_node("guardrail", guardrail)
g.add_node("verifier", verifier)          # 전체 검사 (비스트리밍 재작성 판단 + 사후 판정)

g.add_edge(START, "router")
g.add_conditional_edges("router", route_by_intent, {
    "full": "saju_analyst",       # saju_question, followup
    "concept": "retriever",       # concept_question
    "light": "smalltalk",         # smalltalk
    "guard": "guardrail",         # out_of_scope, risk_flags
})
g.add_edge("saju_analyst", "retriever")
g.add_edge("retriever", "counselor")
g.add_edge("counselor", "verifier")
g.add_conditional_edges("verifier", needs_rewrite,        # 스트리밍 경로는 항상 "ok"
                        {"rewrite": "counselor", "ok": END})
g.add_edge("smalltalk", END)
g.add_edge("guardrail", END)

graph = g.compile()
```


## ℹ️ LLM

| 후보 | 장점 | 단점 |
|---|---|---|
| **OpenAI (현재 사용 중)** | 기존 코드 그대로 사용, 이미 익숙함, 임베딩까지 한 곳에서 해결 | 공급자 하나에 묶임 |
| Anthropic Claude | 긴 지시문을 잘 따르고 한국어 상담 톤이 자연스러움 | 임베딩 API가 없어 다른 곳 것을 써야 함 |
| Google Gemini | `.env.example`에 키 자리가 이미 있음, 무료 사용량 | 구조화 출력 동작이 공급자마다 조금씩 다름 |

**추천:** OpenAI를 유지하되 `init_chat_model`로 감싸 **설정값만 바꾸면 공급자를 교체**할 수 있게 한다. M5 평가에서 2~3개 공급자를 같은 시나리오로 비교하면 그 자체가 좋은 실험 결과가 된다.

**모델 2단 구성**

| 용도 | 등급 | 사용 에이전트 |
|---|---|---|
| 주 모델 | 중상급 모델 (상담 품질 담당) | Counselor |
| 소형 모델 | 저렴하고 빠른 모델 | Router, Smalltalk, Verifier(사후 판정), MemoryWriter, Summarizer |

> 구체적인 모델명은 예산을 정한 뒤 확정한다. (design.md 열린 질문 3번)
> 예산 추정식: 월 비용 ≈ 예상 메시지 수 × (소형 모델 2회 × 평균 토큰 × 소형 단가 + 주 모델 1회 × 평균 토큰 × 주 단가) + 임베딩. Counselor 입력은 사주 JSON + 근거 5개 + 이력 때문에 4~6천 토큰 수준이 될 것으로 보고, M3에서 Langfuse 실측값으로 고친다.


## ℹ️ RAG 구성 요소

### 1️⃣ 임베딩 모델

| 후보 | 한국어 | 비용 | 운영 |
|---|---|---|---|
| **OpenAI `text-embedding-3-small`** | 양호 | 매우 저렴 | API 호출만 하면 됨 |
| `BAAI/bge-m3` | 우수 (다국어 특화) | 무료 | 로컬 실행. GPU가 없으면 느림. 일반 벡터와 키워드성 벡터를 함께 만들 수 있음 |
| Upstage Solar Embedding | 우수 (한국어 특화) | 유료 | API |

**추천:** `text-embedding-3-small`로 시작한다. M2에서 `bge-m3`와 Recall@5를 비교한다. 빅데이터 프로젝트답게 **비교 실험 결과를 근거로 최종 선택**하는 흐름이 좋다.

### 2️⃣ 벡터 DB

| 후보 | 장점 | 단점 |
|---|---|---|
| **Chroma** | `pip install`만 하면 로컬 파일로 바로 동작 | 대규모 운영용은 아님 |
| **PostgreSQL + pgvector** | 사용자 데이터와 벡터가 한 DB에 → 메모리 삭제 등이 트랜잭션으로 깔끔 | PostgreSQL로 DB 전환 필요 |
| Qdrant | 하이브리드 검색과 필터 성능이 좋음 | 서버를 하나 더 운영해야 함 |
| FAISS | 빠름 | DB가 아닌 라이브러리라 메타데이터 필터·삭제가 불편 |
| Pinecone | 관리형 서비스 | 유료, 데이터가 외부로 나감 |

**추천:** **개발부터 pgvector 하나로 간다.** M0에서 PostgreSQL을 Docker Compose로 띄우므로 Chroma를 따로 둘 이유가 없다. 혼자 관리할 저장소가 하나 줄고, 개발과 배포의 검색 결과가 같아진다. 코드에서는 `rag/store.py`의 얇은 `VectorStore` 인터페이스만 보게 한다.

지식 문서는 수백 개 규모라 어떤 DB든 성능 차이가 거의 없다. 선택 기준은 **운영 편의**와 **사용자 메모리 삭제의 확실성**이다.

### 3️⃣ 한국어 키워드 검색
- **`kiwipiepy`**: 순수 파이썬으로 설치되는 한국어 형태소 분석기. 별도로 Java를 설치할 필요가 없다. (KoNLPy 계열은 Java 필요)
- **`rank_bm25`**: 지식 문서가 수백 개 수준이라 메모리에 올려서 검색해도 충분하다.
- 명리 용어 사전(십성, 신살 이름 등)을 Kiwi 사용자 사전에 등록한다. "편재", "정관" 같은 단어가 잘못 쪼개지는 것을 막는다.

### 4️⃣ 재정렬(Reranker)
- v1에서는 쓰지 않는다. M2 평가에서 Recall@5가 목표(0.8)에 못 미치면 `bge-reranker-v2-m3`를 추가한다.

### 5️⃣ 문서 처리
- 지식 문서는 마크다운 + YAML 머리말 → `python-frontmatter`로 읽는다.
- 분할은 LangChain `MarkdownHeaderTextSplitter`로 `##` 제목 단위.


## ℹ️ 웹·백엔드

### 1️⃣ Django를 유지할까, FastAPI로 바꿀까

| 방안 | 장점 | 단점 |
|---|---|---|
| **Django 유지 (ASGI로 전환)** | 기존 코드·로그인·관리자 화면 그대로. 이미 익숙함 | 비동기 지원이 FastAPI보다 덜 자연스러움 |
| Django + 에이전트용 FastAPI 분리 | 에이전트 서비스를 독립적으로 확장 가능 | 서버 2개, 인증 연동, 배포 복잡도 증가 |
| FastAPI로 전면 교체 | 비동기·스트리밍이 자연스러움 | 사실상 다시 만드는 것 |

**추천:** **Django 5.2 LTS + ASGI(`uvicorn`)**. 스트리밍 엔드포인트만 `async def` 뷰로 작성한다. 지금 규모에서 서비스를 나눌 이유가 없다.

- Django 4.2 → 5.2 업그레이드는 M0에서 진행. LTS라 장기 지원된다.
- 기존 `djangorestframework`는 유지한다. 단, 스트리밍 엔드포인트는 DRF 없이 Django 기본 `StreamingHttpResponse`로 만든다.

### 2️⃣ 스트리밍: SSE vs WebSocket

| | SSE | WebSocket |
|---|---|---|
| 방향 | 서버 → 브라우저 한 방향 | 양방향 |
| 구현 | Django 기본 기능 + 브라우저 `EventSource` | Django Channels + Redis 필요 |
| 우리 용도 | 답변 토큰과 진행 단계를 내려보내면 끝 | 과함 |

**추천:** **SSE**

### 3️⃣ DB
- **PostgreSQL 16 이상** + `pgvector` 확장
- `managed=False` 모델을 정리해서 **모든 테이블을 Django 마이그레이션으로 관리**한다. (design.md P6)
- 기존 데이터는 옮기지 않고 **새 DB + fixture(테스트 사용자·사주 몇 건)로 시작**한다. 운영 데이터를 꼭 옮겨야 할 때만 `pgloader`를 쓴다. (M0 +0.5주)

### 4️⃣ 비동기 작업·캐시 (Redis·Celery 없이)
| 작업 | v1 방법 |
|---|---|
| 세션 종료 후 MemoryWriter·Summarizer | ~~ASGI 뷰에서 응답 후 `asyncio.create_task`~~ → **작업 스레드 풀(2개)에 `transaction.on_commit`으로 넘김** (2026-12-13: 세션 종료·생성 뷰가 동기 뷰라 이벤트 루프가 없음) + 세션에 `memory_status` 기록. 빠진 건은 `process_ended_sessions` 관리 명령(cron 하루 1회) |
| 지식 재인덱싱 | `kb_reindex` 관리 명령 (CI나 수동) |
| 리포트 이메일 | 기존 방식 유지 (동기 발송) |
| 사용자별 메시지 수 제한 | 오늘 보낸 메시지 수를 DB에서 센다 (인덱스 `user_id, created_at`) |
| 캐시 | Django 기본 DB 캐시 또는 로컬 메모리 캐시 |

> 서버 여러 대로 늘리거나 백그라운드 작업이 밀리기 시작하면 Redis + Celery로 옮긴다. 세션 종료 그래프는 함수 하나로 감싸 두어 호출하는 쪽만 바꾸면 되게 한다.


## ℹ️ 사주 엔진

| 항목 | 선택 | 이유 |
|---|---|---|
| 구현 | **직접 구현 (순수 파이썬)** | 명리 규칙(자시 처리, 신강약 가중치)을 직접 통제해야 함. 외부 라이브러리는 기준을 알기 어렵고 관리가 끊긴 경우가 많음 |
| 표준시·서머타임 | 파이썬 `zoneinfo("Asia/Seoul")` + `tzdata` 패키지 | 출생 시각을 UTC로 바꿀 때 1954~1961년 UTC+8:30, 서머타임 시기를 tz 데이터로 처리. 골든셋으로 확인 |
| 유파 설정 | `SajuConfig` (frozen dataclass) | 시간 보정(기본 30분 = UTC+8:30 환산), 자시, 신강약, 오행 비율, 12운성을 사용자가 선택. 상세는 design.md 유파 설정 |
| 경도·진태양시 보정 (선택 설정) | 시·도 경도 표(JSON) + `skyfield` 균시차 | 고급 설정에서만 사용 |
| 음력·양력 변환 | `korean_lunar_calendar` (기존 사용 중) | 한국천문연구원 데이터 기반 |
| 절기 시각 | ~~한국천문연구원 공공데이터 API~~ → **천문 계산(Meeus VSOP87 축약표)으로 1900~2100년 표를 만들어 JSON으로 저장** (2026-12-12 변경) | API 키 없이 재현할 수 있고, 2024년 등 천문연 발표값과 1분 안에서 맞는다. 런타임에 외부 API를 호출하지 않음 |
| 교차 검증 | `skyfield` (천문 계산 라이브러리) | 절기 표 오류를 자동으로 검사 |
| 데이터 구조 | `dataclass(frozen=True)` + Pydantic 변환 | 엔진은 Django·LLM에 의존하지 않게 |


## ℹ️ 관측·평가

### 1️⃣ Langfuse vs LangSmith

| | Langfuse | LangSmith |
|---|---|---|
| 형태 | 오픈소스, 직접 설치(Docker) 또는 클라우드 | LangChain 사의 클라우드 서비스 |
| LangGraph 연동 | 콜백으로 연동 | 가장 매끄러움 |
| 비용 | 직접 설치하면 무료 | 무료 사용량 이후 유료 |
| 데이터 | 우리 서버에 남음 → 상담 내용 보호에 유리 | 외부 서버로 전송 |

**추천 (1인 개발):** **Langfuse Cloud 무료 플랜 + 마스킹.**
- 직접 설치하면 데이터가 우리 서버에 남는 장점이 있지만, Langfuse v3는 PostgreSQL 외에 **ClickHouse, Redis, S3 호환 저장소(MinIO)**까지 필요하다. 혼자 운영하기에는 부담이 크다.
- 대신 trace를 보내기 전에 **이름·생년월일시·출생지를 마스킹**하는 함수를 콜백에 건다. 상담 본문은 이미 OpenAI로 나가므로 위험이 크게 늘지는 않지만, 개인 식별 정보는 보내지 않는다.
- 무료 플랜 사용량 한도를 넘으면 표본 추출(sampling)로 일부만 보낸다.
- 나중에 서버가 생기면 직접 설치로 옮긴다. 콜백 설정만 바꾸면 된다.

### 2️⃣ 평가 도구
- **pytest:** 사주 엔진 골든셋, `user_id` 메모리 격리 테스트, 규칙 기반 검증기
- **RAGAS (미사용):** 검색은 `evals.retrieval`(Recall@5 · MRR), 근거 충실도는 직접 만든 판정으로 대신함
- **직접 만든 LLM 판정 스크립트:** 상담 유용성, 톤 준수 (평가 기준을 우리 서비스에 맞춰 직접 정의)
- 결과는 `evals/results/*.csv`로 저장 → 발표 자료의 비교표로 사용


## ℹ️ 프론트엔드
- **Django 템플릿은 유지하고 화면을 개편한다.** 이미지로 만든 UI를 HTML/CSS로 바꾸고, 색·글꼴·간격은 디자인 토큰(`static/css/tokens.css`의 CSS 변수)으로만 쓴다. SPA·빌드 도구는 쓰지 않는다. 상세는 [platform.md](platform.md) 프론트엔드 개편
- 스트리밍: `fetch` 본문 스트림으로 SSE 형식 읽기 (`EventSource`는 POST · CSRF 헤더를 못 보냄)
- 차트(F2 오행·십성 분포, F7 타임라인): 계획은 **ECharts** ⇒ 실제는 **CSS 막대 + 서버에서 그린 SVG** (외부 스크립트 없이 충분해 제외)
- 답변 마크다운 표시: 계획은 `marked` + `DOMPurify` ⇒ 실제는 **서버에서 `markdown-it-py`로 변환** (원시 HTML · 링크 · 이미지 끔, XSS 방지)


## ℹ️ 개발 환경·운영

| 항목 | 선택 | 비고 |
|---|---|---|
| Python | **3.12** | 현재 README는 3.11 이상 |
| 패키지 관리 | **uv** + `pyproject.toml` + `uv.lock` | 현재 requirements.txt는 버전 범위만 있어 설치할 때마다(로컬·CI·서버) 결과가 다를 수 있음 |
| 코드 품질 | **ruff** (린트 + 포맷) | |
| 커밋 전 검사 | **pre-commit** + **gitleaks** | 기존 `scripts/setup-hooks.*`를 대체 |
| 로컬 실행 | **Docker Compose**: web, postgres(pgvector) | 배포와 같은 `Dockerfile` 사용 |
| CI | **GitHub Actions**: ruff → pytest → 엔진 골든셋 → gitleaks·pip-audit → (PR 라벨이 있을 때만) 평가 일부 실행 | LLM 평가는 비용이 들어서 매번 돌리지 않음 |
| 비밀 정보 | `.env` (로컬), GitHub Secrets (CI · Daily jobs), Render 환경 변수 (배포) | |
| 배포 | **Render 무료 웹 + Neon 무료 PostgreSQL**: main 머지 ⇒ CI 통과 뒤 자동 배포, 하루 1회 작업은 GitHub Actions (03:00), `paljapick.onrender.com` HTTPS 주소 | 상세는 [platform.md](platform.md) 배포 · 2026.12.17 |
| 정적 파일 | `whitenoise` | 별도 CDN 없음 |


## ℹ️ 의존성 초안

```toml
[project]
name = "paljapick"
requires-python = ">=3.12"
dependencies = [
  # 웹
  "django>=5.2,<5.3",
  "djangorestframework",
  "django-cors-headers",
  "uvicorn[standard]",
  "psycopg[binary]",
  "pgvector",
  "python-dotenv",
  "whitenoise",
  "django-allauth",              # 소셜 로그인(구글·카카오), 비밀번호 재설정, 이메일 인증
  "django-axes",                 # 로그인 실패 횟수 제한

  # 에이전트·LLM
  "langgraph",
  "langchain",
  "langchain-openai",
  "pydantic>=2",

  # RAG
  "kiwipiepy",
  "rank-bm25",
  "python-frontmatter",
  "langchain-text-splitters",

  # 사주 엔진
  "korean-lunar-calendar",
  "tzdata",                      # Windows 등 시스템 tz 데이터가 없는 환경 대비
  "skyfield",                    # 진태양시 설정의 균시차 계산 + 절기 표 교차 검증

  # 관측
  "langfuse",
  "sentry-sdk[django]",
]

[dependency-groups]
dev = ["pytest", "pytest-django", "ruff", "pre-commit", "ragas"]
# worker = ["celery", "redis"]   # 필요해질 때 추가 (비동기 작업 · 캐시)
```

> 버전은 M0에서 설치해 보고 `uv.lock`으로 고정한다.


## ℹ️ 쓰지 않기로 한 것과 이유

| 기술 | 이유 |
|---|---|
| CrewAI, AutoGen | 에이전트끼리 자유롭게 대화하는 방식 → 결과·비용 예측이 어려움 |
| LlamaIndex | LangChain과 기능이 겹침. 프레임워크를 두 개 배울 필요 없음 |
| LangChain 레거시 체인 (`LLMChain`, `RetrievalQA`) | 폐기 예정이 잦고 내부 동작을 보기 어려움 |
| Pinecone 등 유료 관리형 벡터 DB | 규모에 비해 과함, 데이터가 외부로 나감 |
| 파인튜닝 | 학습 데이터가 없음. RAG와 프롬프트로 충분 |
| React 등 SPA 전환 | 이번 고도화 범위 밖 |
| WebSocket (Django Channels) | SSE로 충분 |
| Chroma | 처음부터 pgvector를 쓰므로 저장소를 따로 둘 이유가 없음 |
| Redis + Celery (v1) | 1인 운영에서 구성 요소를 늘리지 않음. 부하가 생기면 도입 |
| Langfuse 직접 설치 (v1) | v3는 ClickHouse·Redis·MinIO까지 필요. 서버가 생기면 재검토 |


## ℹ️ 정해야 할 것

| # | 항목 | 권장안 (v0.2) | 결정 |
|---|---|---|---|
| 1 | 에이전트 프레임워크 | LangGraph. 학습은 M0 중 공식 튜토리얼 + 가짜 노드 그래프로 대신함 | |
| 2 | DB | PostgreSQL + pgvector, 새 DB + fixture로 시작 | 결정 |
| 3 | LLM 공급자·모델·예산 | OpenAI 유지, 모델명은 시작 시점 단가로 결정, LLM 추정식으로 월 한도 설정 | 보류 — M3에서 비용 실측 후 결정 |
| 4 | Langfuse 설치 위치 | Cloud 무료 플랜 + 마스킹 | 결정 |
| 5 | 배포 환경 | 1순위 후보 Railway | **결정 (2026.12.17):** Render + Neon 무료 (Railway는 유료라 제외) |
| 6 | 오류 추적 | Sentry 무료 플랜, 개인정보 전송 끔 | 결정 |

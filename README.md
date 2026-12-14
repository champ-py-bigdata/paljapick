# 🔮 팔자픽 (PaljaPick) — 멀티 에이전트 + RAG 사주 상담 챗봇

<!-- TODO(마무리): 메인 비주얼 이미지 (docs/images/main-visual.png) -->

> **내 사주를 실제로 계산하고, 직접 쓴 명리 지식에서 근거를 찾아, 역할이 나뉜 에이전트들이 함께 답하는 사주 상담 서비스**

카테고리(연애·금전·진로·건강·자아·마음·미래·결정·해석)를 고르면 내 사주를 바탕으로 상담해 주는 챗봇입니다.
팀 프로젝트 결과물([`v1.0`](https://github.com/champ-py-bigdata/paljapick/tree/v1.0))을 **멀티 에이전트 + RAG** 구조로 고도화하고 있습니다.

* **데모**: 🚧 배포 후 추가 (체험 계정 `/trial`로 가입 없이 상담 가능)
* **설계 문서**: [docs/design.md](docs/design.md) · [기능 명세](docs/features.md) · [기술 스택](docs/tech-stack.md) · [에이전트](docs/agents.md) · [플랫폼](docs/platform.md)

> 🚧 **개발 중 (M5)** — 진행 상황은 [로드맵](#-로드맵)을 참고하세요.

### 목차
- [프로젝트 개요](#프로젝트-개요)
- [아키텍처](#아키텍처)
- [평가](#평가)
- [화면 구현](#화면-구현)
- [실행 방법](#실행-방법)
- [프로젝트 구조](#프로젝트-구조)
- [로드맵](#-로드맵)
- [기여](#기여)

---
# 프로젝트 개요

## 1️⃣ 고도화 배경

### 기존 구조의 문제
팀 프로젝트(`v1.0`)는 사용자 질문과 사주 요약을 프롬프트에 넣고 LLM을 **한 번** 호출하는 구조였습니다.

| 문제 | 영향 |
|---|---|
| 만세력 계산이 스텁 (예시 문자열만 반환) | LLM이 천간·지지·십성을 **근거 없이 지어냄** → 신뢰도 핵심 문제 |
| 단일 LLM 호출, 근거 검색 없음 | 해석 일관성 부족, 출처를 보여줄 수 없음 |
| 이전 상담 기억 없음 | 개인화 불가 |

⇒ **계산은 코드로, 해석은 LLM으로** 나누고, 답변이 **계산된 사주 데이터와 검색된 근거**에 기반하도록 파이프라인을 다시 설계

### 목표 (성공 기준)
1. 답변 속 사주 정보(일간, 오행 비율, 십성)가 **계산 엔진 결과와 100% 일치**
2. 명리 개념을 설명할 때 **지식 베이스 출처를 1개 이상** 인용
3. 재방문 사용자에게 **이전 상담 맥락** 반영
4. 첫 문장까지 **3초 이내**, 전체 답변 15초 이내 (스트리밍)

<!-- TODO(마무리): 목표별 달성 결과를 평가 섹션과 연결 -->

## 2️⃣ 주요 기능

| | 기능 | 설명 | 상태 |
|:---:|---|---|:---:|
| F1 | 출생 정보 입력 | 내 사주·함께 볼 사람 등록, 윤달·야자시·출생 시간 모름 처리 | ✅ |
| F2 | 만세력 명식표 | 실제 계산한 사주팔자·오행·십성·대운 + **AI 한 줄 풀이** | ✅ |
| F3 | 카테고리 상담 채팅 | 멀티 에이전트 파이프라인으로 답변, 진행 단계 표시와 문장 단위 스트리밍(SSE) | ✅ |
| F4 | 근거 카드 | 답변에 쓰인 사주 근거와 명리 지식 출처를 카드로 표시 | ✅ |
| F5 | 상담 메모리 | 이전 상담을 기억해 다음 상담에 반영 (사용자가 켜고, 보고, 삭제) | ✅ |
| F6 | 상담 요약 리포트 | 근거와 실천 과제를 담은 요약, 이메일 발송 | 📅 M5 |
| F7 | 운세 흐름 타임라인 | 대운·세운·월운을 그래프와 해석으로 | 📅 M5 |
| F8 | 궁합 | 상담 중 다른 사람 명식을 불러와 함께 근거로 답변 | ✅ |
| F9 | 답변 피드백 | 답변마다 👍/👎 → 평가셋과 개선에 활용 | ✅ |
| — | 체험 계정 | 예시 사주로 가입 없이 상담 (하루 20건, 7일 뒤 삭제) | ✅ |
| — | 회원 기능 | 소셜 로그인(구글·카카오), 비밀번호 재설정, 이메일 인증 | ✅ |
| — | 개인정보처리방침 | `/privacy`, 함께 볼 사람 이름은 LLM에 보내지 않음, 소셜 계정은 사용자 번호만 저장 | ✅ |

<!-- TODO(마무리): 기능별 짧은 설명과 대표 스크린샷/GIF 1장씩 (seoul_bike '주요 기능'처럼 역할·화면별 묶음) -->

## 3️⃣ 팀원 및 역할

### 팀 프로젝트 (`v1.0` 까지)
원본 레포: [y5dmc-3x7tf/paljapick-team2](https://github.com/y5dmc-3x7tf/paljapick-team2)

| 이름 | GitHub |
|:---|:---|
| 김도환 | [@y5dmc-3x7tf](https://github.com/y5dmc-3x7tf) |
| 안세훈 | [@ansehun11](https://github.com/ansehun11) |
| 이윤중 | [@idbswnd1000](https://github.com/idbswnd1000) |
| 장수연 | [@syeonris72](https://github.com/syeonris72) |

<!-- TODO(마무리): 팀 프로젝트 당시 역할·담당 업무 -->

### 멀티 에이전트 + RAG 고도화 (`v1.0` 이후, 1인 개발)

| 이름 | 담당 업무 | GitHub |
|:---|:---|:---|
| **장수연** | <ul><li>고도화 설계</li><li>만세력 계산 엔진</li><li>명리 지식 문서 작성·RAG</li><li>에이전트 그래프(LangGraph)</li><li>스트리밍</li><li>프론트엔드 개편</li><li>보안·배포</li><li>평가</li></ul> | [@syeonris72](https://github.com/syeonris72) |

## 4️⃣ 기술 스택

### **백엔드(Backend)**
- ![Python](https://img.shields.io/badge/Python_3.11-3776AB?style=flat-square&logo=python&logoColor=white) ![Django](https://img.shields.io/badge/Django_5.2-092E20?style=flat-square&logo=django&logoColor=white) ![Uvicorn](https://img.shields.io/badge/Uvicorn-2C3E50?style=flat-square) — 웹 서버 (ASGI)
- ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=flat-square&logo=postgresql&logoColor=white) ![pgvector](https://img.shields.io/badge/pgvector-336791?style=flat-square) — 관계형 DB + 벡터 검색
- django-allauth — 소셜 로그인(구글·카카오), 비밀번호 재설정, 이메일 인증
- django-axes — 로그인 시도 제한

### **AI · 에이전트 · RAG**
- ![LangGraph](https://img.shields.io/badge/LangGraph-1C3C3C?style=flat-square&logo=langchain&logoColor=white) — 에이전트 오케스트레이션
- ![LangChain](https://img.shields.io/badge/LangChain-1C3C3C?style=flat-square&logo=langchain&logoColor=white) — LLM 게이트웨이 (재시도·대체 모델)
- ![OpenAI](https://img.shields.io/badge/OpenAI-412991?style=flat-square&logo=openai&logoColor=white) — 상담·라우팅 모델, 임베딩(`text-embedding-3-small`)
- kiwipiepy + rank-bm25 — 한국어 형태소 분석 + 키워드 검색 (하이브리드 검색)
- Jinja2 + YAML — 에이전트 프롬프트 템플릿

### **사주 엔진**
- 순수 파이썬 (Django 의존 없음), korean-lunar-calendar, tzdata — 절기 기준 사주팔자·오행·십성·대운 계산

### **프론트엔드(Frontend)**
- ![HTML5](https://img.shields.io/badge/HTML5-E34F26?style=flat-square&logo=html5&logoColor=white) ![CSS3](https://img.shields.io/badge/CSS3-1572B6?style=flat-square&logo=css3&logoColor=white) ![JavaScript](https://img.shields.io/badge/JavaScript-F7DF1E?style=flat-square&logo=javascript&logoColor=black) — Django 템플릿 + 디자인 토큰(CSS 변수) + 바닐라 JS

### **인프라 · 개발 도구**
- ![Docker](https://img.shields.io/badge/Docker-2496ED?style=flat-square&logo=docker&logoColor=white) — 로컬 실행(Docker Compose)·배포 이미지
- ![GitHub Actions](https://img.shields.io/badge/GitHub_Actions-2088FF?style=flat-square&logo=githubactions&logoColor=white) — CI (테스트, 린트, gitleaks, pip-audit, 이미지 빌드)
- ![Sentry](https://img.shields.io/badge/Sentry-362D59?style=flat-square&logo=sentry&logoColor=white) — 서버 오류 추적
- ![uv](https://img.shields.io/badge/uv-DE5FE9?style=flat-square&logo=uv&logoColor=white) ![Ruff](https://img.shields.io/badge/Ruff-D7FF64?style=flat-square&logo=ruff&logoColor=black) ![pytest](https://img.shields.io/badge/pytest-0A9EDC?style=flat-square&logo=pytest&logoColor=white) — 패키지·린트·테스트

<!-- TODO(마무리): 배포 플랫폼(Railway 예정), 차트(ECharts) 등 실제로 들어간 것만 추가 -->

---
# 아키텍처

## 1️⃣ 시스템 아키텍처

<!-- TODO(마무리): 아키텍처 다이어그램 이미지로 교체 (docs/images/architecture.png) -->

```
 브라우저 ◀── SSE 스트림 ── Django (ASGI)
                                │
                ┌──────── Agent Orchestrator (LangGraph) ────────┐
                │                                                │
                │  ① Router ─▶ ② SajuAnalyst ─▶ ③ Retriever ─▶ ④ Counselor ⇄ ⑤ Verifier
                │     │           (코드)           (코드)
                │     │             ▼                 ▼
                │     │      Saju Engine        PostgreSQL + pgvector
                │     │     (순수 파이썬)       ├ 명리 지식
                │     │                         └ 상담 메모리
                │     ├── 잡담 ──────▶ Smalltalk (소형 모델)
                │     └── 범위 밖·위험 ─▶ Guardrail (정해진 안내)
                └────────────────────────────────────────────────┘
                                │ 세션 종료 시 (백그라운드)
                                ▼
                  ⑥ MemoryWriter ─▶ 상담 메모리 저장
```

### 설계 원칙
- **계산은 코드로, 해석은 LLM으로** — 사주팔자·오행·십성은 결정론적 엔진이 만들고, LLM은 결과를 읽기만 합니다.
- **정해진 파이프라인** — 에이전트끼리 자유 대화하지 않고, 상태가 정해진 순서로 흐르는 그래프라 디버깅·평가·비용 예측이 쉽습니다.
- **LLM 공급자 교체 가능** — 모든 호출은 `llm/gateway.py` 한 곳을 거칩니다.

## 2️⃣ 멀티 에이전트 파이프라인

| # | 에이전트 | 하는 일 | 방식 |
|:---:|---|---|---|
| ① | **Router** | 질문 유형·카테고리·시기·위험 신호 판단, 검색어 생성 | 소형 모델, 구조화 출력 |
| ② | **SajuAnalyst** | 사주 엔진으로 원국·운 계산 | 코드 (LLM 아님) |
| ③ | **Retriever** | 명리 지식 하이브리드 검색 | 코드 (임베딩 + BM25) |
| ④ | **Counselor** | 카테고리별 프롬프트로 상담 답변 작성 | 주 모델 |
| ⑤ | **Verifier** | 답변 속 사주 사실을 엔진 값과 대조·교정, 안전 표현 검사 | 규칙 + 소형 모델 |
| – | **Smalltalk** · **Guardrail** | 잡담 응답 · 범위 밖·위험 질문 안내 | 소형 모델 · 코드 |
| ⑥ | **MemoryWriter** | 끝난 상담을 요약해 사용자 메모리로 저장 | 소형 모델 (세션 종료 후 백그라운드) |

자세한 상태·그래프 정의는 [docs/agents.md](docs/agents.md)를 참고하세요.

<!-- TODO(마무리): 그래프 시각화 이미지 (M5), 진행 단계 UI 스크린샷 -->

## 3️⃣ 만세력 계산 엔진

- **절기 기준** 연주·월주 (입춘·절입 시각 기준), 시두법 시주, 대운·세운·월운, 합·충
- 한국 표준시 변경(1908~1911, 1954~1961)과 서머타임 반영, 기본 30분 보정
- 유파 차이(자시 처리 등)는 사용자 선택 설정 `SajuConfig`로
- **골든셋 테스트로 정확도 100%** 유지 (하나라도 틀리면 CI 실패)

<!-- TODO(마무리): 골든셋 기준·건수, 명식표 화면 캡처 -->

## 4️⃣ RAG

```
질문 ─▶ Router 검색어 ─▶ ┬ 벡터 검색 (top 20)
                         └ BM25 키워드 검색 (top 20, Kiwi 형태소 분석)
                                   ▼
                RRF 결합 → 사주·카테고리 가산점 → 상위 5개
```

- 명리 지식 문서 **31개를 직접 작성** (`knowledge/`), 검수한 문서(`reviewed: true`)만 색인
- 바뀐 청크만 다시 임베딩, 컨테이너 시작 시 자동 재색인
- **상담 메모리**는 사용자별로 따로 검색 (다른 사용자 기억이 섞이지 않도록 테스트로 강제), 보관 기간이 지나면 정리

<!-- TODO(마무리): 지식 문서 예시 1개, 근거 카드 화면 캡처 -->

## 5️⃣ API

| 경로 | 설명 |
|---|---|
| `POST /api/session` | 상담 세션 생성 |
| `POST /api/session/<sid>/messages` | 상담 메시지 (내부에서 에이전트 그래프 호출) |
| `POST /api/session/<sid>/end` | 세션 종료 |
| `GET /api/session/<sid>/export.<fmt>` | 상담 내보내기 |
| `POST /api/message/<mid>/feedback` | 답변 피드백 (F9) |
| `GET /api/knowledge/<doc_id>` | 근거 카드의 지식 문서 (F4) |
| `GET /api/sessions` · `GET /api/categories` | 세션 목록 · 카테고리 목록 |
| `GET /api/guard/status` | 하루 사용 상한 상태 |
| `GET /api/v2/chat/<sid>/stream` | SSE 스트리밍 상담 (`stage`·`token`·`evidence`·`done` 이벤트) |

<!-- TODO(마무리): 최종 엔드포인트 확인 -->

---
# 평가

| 대상 | 방법 | 지표 | 결과 |
|---|---|---|---|
| 사주 엔진 | 골든셋 pytest | 정확도 | 100% |
| Retriever | 질문-정답 문서 30쌍 | Recall@5, MRR | 0.967 / 0.919 (hybrid, 키 없는 기준선) |
| Router | 라벨링한 질문 | intent 정확도 | 🚧 |
| Verifier | 위반·정상 문장 | 오탐률·미탐률 | 🚧 |
| 전체 답변 | 시나리오 30개 × LLM 판정 | 사실 일치율 ≥ 95%, 근거 인용률, 유용성 | 🚧 |
| **비교 실험** | 기존 단일 호출 vs 신규 파이프라인 | 위 지표 + 지연 + 비용 | 📅 M5 |

평가 도구와 실행 방법은 [evals/](evals/)와 [docs/design.md 9장](docs/design.md#9-평가-evals)을 참고하세요.

<!-- TODO(마무리): 최종 수치, 비교 실험 그래프, 사람 블라인드 평가 결과 -->

---
# 화면 구현

> 🚧 디자인 시안 적용(D 단계) 후 캡처 예정

<!-- TODO(마무리):
### 🔰 로그인·회원가입 / 체험 계정
### 📝 출생 정보 입력 (F1)
### 📜 만세력 명식표 (F2)
### 💬 상담 채팅 · 근거 카드 · 피드백 (F3·F4·F9)
### 🧠 상담 메모리 (F5)
### 💞 궁합 (F8)
-->

---
# 실행 방법

### 요구 사항
- Python 3.11 이상, [uv](https://docs.astral.sh/uv/)
- (선택) Docker — PostgreSQL까지 로컬에서 띄울 때

### 빠르게 실행 (SQLite, LLM 없이)
```powershell
uv sync
Copy-Item .env.example .env
uv run python manage.py migrate
uv run python manage.py runserver
```
로컬 확인용 계정과 예시 상담 기록이 필요하면 `uv run python manage.py seed_dev`를 실행하세요. (계정 정보는 `web/management/commands/seed_dev.py`에 있고, DEBUG일 때만 동작합니다)

`.env`의 `CONSULT_MOCK=1`이면 OpenAI를 호출하지 않고 고정 답변을 돌려줍니다. 실제 답변을 보려면 `OPENAI_API_KEY`를 넣고 `CONSULT_MOCK=0`으로 바꾸세요.

소셜 로그인(`GOOGLE_*`, `KAKAO_*`)과 상담 메모리(`MEMORY_*`) 설정은 선택입니다. 소셜 로그인 키를 비워 두면 해당 버튼이 숨겨집니다. 각 항목 설명은 `.env.example`에 있습니다.

### PostgreSQL로 실행 (Docker)
```powershell
docker compose up --build
```
http://localhost:8000 에서 확인합니다.

### 테스트·검사
```powershell
uv run pytest
uv run ruff check .
```

### 설정 파일
| 모듈 | 용도 |
|---|---|
| `paljapick.settings.dev` | 로컬 개발 (`manage.py` 기본값) |
| `paljapick.settings.test` | 테스트 (pytest) |
| `paljapick.settings.prod` | 운영 (Railway). `SECRET_KEY`, `DATABASE_URL`이 없으면 시작하지 않음 |

배포 구성은 [docs/platform.md](docs/platform.md)를 참고하세요.

---
# 프로젝트 구조

```
paljapick/
├─ paljapick/      # Django 설정 (settings: dev / test / prod)
├─ web/            # 화면: 템플릿·정적 파일, 로그인·회원가입
├─ core/           # 상담 세션·메시지, SSE 스트리밍, 상담 메모리, 사용량·하루 상한, 체험 계정, 개인정보
├─ consult/        # 상담 결과 화면, 요약 이메일, 프롬프트 조립
├─ saju_engine/    # ★ 만세력 계산 엔진 (순수 파이썬)
├─ agents/         # ★ LangGraph 그래프, 노드, 프롬프트(YAML), 검증 규칙
├─ rag/            # 임베딩, pgvector 저장소, 하이브리드 검색, 색인
├─ llm/            # LLM 게이트웨이 (모든 호출의 단일 진입점)
├─ knowledge/      # 직접 작성한 명리 지식 문서 (마크다운)
├─ evals/          # 평가셋(YAML)과 실행 스크립트, 결과
├─ tests/
└─ docs/           # 설계 문서
```

---
# 📍 로드맵

| 단계 | 내용 | 상태 |
|---|---|:---:|
| **M0** 정리·보안·배포 준비 | Django 5.2 + PostgreSQL, settings 분리, uv·ruff·CI, 보안 정리, Docker | ✅ |
| **M1** 사주 엔진 + 그래프 골격 | 만세력 엔진·골든셋, F1 입력, F2 명식표, 가짜 노드 그래프 | ✅ |
| **M2** RAG | 지식 문서 31개+, 하이브리드 검색, 검색 평가셋 | ✅ |
| **M3** 에이전트 그래프 | 전체 노드, 상담 화면·근거 카드·피드백, 체험 계정, 시나리오 평가 | 🛠️ 실제 모델 평가·비용 실측 남음 |
| **M4** 스트리밍·메모리·회원 | SSE, 진행 단계 UI, 상담 메모리, 소셜 로그인, 개인정보처리방침 | 🛠️ 첫 문장 3초 측정·소셜 로그인 실제 확인 남음 |
| **M5** 궁합·평가·발표 | F8 궁합, 비교 실험, 평가 리포트 | 🛠️ F8 궁합 완료 |
| **D** 시안 적용 | 디자인 토큰 교체, 화면 다듬기 | 🛠️ 옛 화면 정리·내 사주 화면 재구성·명도 대비·키보드 점검 완료, 제목 글꼴 직접 호스팅 남음 |

세부 일정과 완료 기준은 [docs/design.md 10장](docs/design.md#10-단계별-로드맵)을 참고하세요.

---
# 기여

- 브랜치·커밋·PR 규칙은 [CONTRIBUTING.md](CONTRIBUTING.md)를 참고하세요.
- 팀 프로젝트 최종본은 [`v1.0`](https://github.com/champ-py-bigdata/paljapick/tree/v1.0) 태그에 그대로 보존되어 있습니다.

<!-- TODO(마무리): 트러블슈팅·회고 섹션 (docs/readme-notes.md에 모아 둔 내용) -->

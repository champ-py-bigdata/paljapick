# 팔자픽 (PaljaPick)

카테고리(연애·금전·진로·건강·자아·마음·미래·결정·해석)를 고르면 내 사주를 바탕으로 상담해 주는 사주 상담 챗봇입니다.

현재 팀 프로젝트 결과물을 **멀티 에이전트 + RAG** 구조로 고도화하고 있습니다.

## 고도화 계획

- **계산은 코드로, 해석은 LLM으로:** 만세력(사주팔자·오행·십성·대운)을 순수 파이썬 엔진으로 계산하고, LLM은 그 결과를 읽어 해석만 합니다.
- **멀티 에이전트:** Router → SajuAnalyst → Retriever → Counselor → Verifier로 이어지는 파이프라인 (LangGraph)
- **RAG:** 직접 작성한 명리 지식 문서 검색 + 사용자별 상담 메모리
- **근거 표시:** 답변에 쓰인 사주 근거와 지식 출처를 카드로 보여줌
- **스트리밍:** 진행 단계와 답변을 실시간으로 표시 (SSE)
- **화면·회원·배포:** 디자인 토큰 기반 화면 개편, 보안 정리, 소셜 로그인, 데모 배포(시점 미정)

자세한 내용은 설계 문서를 참고하세요.

| 문서 | 내용 |
|---|---|
| [docs/design.md](docs/design.md) | 전체 아키텍처, 사주 엔진, RAG, 로드맵 |
| [docs/features.md](docs/features.md) | 기능 명세 |
| [docs/tech-stack.md](docs/tech-stack.md) | 기술 스택 결정 |
| [docs/agents.md](docs/agents.md) | 멀티 에이전트 설계 (상태·그래프의 기준 문서) |
| [docs/platform.md](docs/platform.md) | 배포·운영·보안·로그인·프론트엔드 |

## 실행 방법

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

## 기여

### 팀 프로젝트 (`v1.0-team2` 까지)
- 원본 레포: [y5dmc-3x7tf/paljapick-team2](https://github.com/y5dmc-3x7tf/paljapick-team2)
- 팀 프로젝트 최종본은 [`v1.0-team2`](https://github.com/champ-py-bigdata/paljapick/tree/v1.0-team2) 태그에 그대로 보존되어 있습니다.

| 이름 | GitHub |
|---|---|
| 김도환 | [@y5dmc-3x7tf](https://github.com/y5dmc-3x7tf) |
| 안세훈 | [@ansehun11](https://github.com/ansehun11) |
| 이윤중 | [@idbswnd1000](https://github.com/idbswnd1000) |
| 장수연 | [@syeonris72](https://github.com/syeonris72) |

### 멀티 에이전트 + RAG 고도화 (`v1.0-team2` 이후)
- 장수연 ([@syeonris72](https://github.com/syeonris72)) — 설계, 사주 엔진, RAG, 에이전트 그래프, 스트리밍, 프론트엔드 개편, 평가

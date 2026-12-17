<div align="center">

# 사주 상담 챗봇의 배포 · 보안 · 로그인 · 프론트엔드 운영 설계

> Render 무료 웹 + Neon 무료 Postgres로 **비용 0원 배포**<br/>
원본 보안 문제 정리 · 소셜 로그인 · 개인정보 최소 수집 · 한지와 인주 디자인으로 **포트폴리오 데모 운영**<br/>

![Render](https://img.shields.io/badge/Render-Free%20Web-555555?style=flat-square&logo=render&logoColor=white&labelColor=000000)
![Neon](https://img.shields.io/badge/Neon-Postgres-555555?style=flat-square&logo=postgresql&logoColor=white&labelColor=00E599)
![GitHub Actions](https://img.shields.io/badge/GitHub%20Actions-CI%20·%20Cron-555555?style=flat-square&logo=githubactions&logoColor=white&labelColor=2088FF)
![allauth](https://img.shields.io/badge/django--allauth-Social%20Login-555555?style=flat-square&logo=django&logoColor=white&labelColor=0C4B33)
![Sentry](https://img.shields.io/badge/Sentry-Error%20Tracking-555555?style=flat-square&logo=sentry&logoColor=white&labelColor=362D59)

[전체 README](../README.md) · [배포 사이트](https://paljapick.onrender.com) · [설계 문서](design.md) · [기능 명세](features.md) · [에이전트](agents.md) · [기술 스택](tech-stack.md)

</div>

| 항목 | 내용 |
| --- | --- |
| 다루는 범위 | 어디에 어떻게 올리는가 (배포) · 어떻게 지키는가 (보안 · 로그인 · 개인정보) · 화면을 어떻게 바꾸는가 (프론트엔드) |
| 문서 상태 | 초안 v0.2 (2026.12.11) · 무료 배포 반영 (2026.12.17) |
| 짝 문서 | [design.md](design.md) 아키텍처 · [features.md](features.md) 기능 명세 · [tech-stack.md](tech-stack.md) 기술 스택 · [agents.md](agents.md) 멀티 에이전트 |

## ℹ️ 결정 요약

| 항목 | 결정 |
| --- | --- |
| 운영 성격 | **포트폴리오 데모** · 누구나 체험 가능 · 규모 작게 · 개인정보 최소 수집 |
| 마감 | 없음 · 단계마다 **배포 가능한 상태** 유지 (CI 이미지 빌드 · 운영 설정 점검 통과) |
| 배포 | **Render 무료 웹 + Neon 무료 Postgres + GitHub Actions 하루 1회 작업** (2026.12.17 배포 완료) · Railway는 유료 전환 대비 설정 보존 |
| DB | Neon PostgreSQL + pgvector |
| 로그인 | 소셜 로그인 (구글 · 카카오) 추가 + 기존 아이디 · 비밀번호 유지 (보안 보강) |
| 결제 | 없음 (원본에도 없음) |
| 오류 추적 | Sentry 무료 플랜 (개인정보 전송 끔) |
| LLM 추적 | Langfuse Cloud 무료 플랜 + 마스킹 (계획 · 게이트웨이 콜백 자리만 준비) |
| 예산 | 미정 · 메시지당 실제 비용 측정 후 결정 · 그전까지 비용 안전장치 (데모 운영 규칙) |
| 프론트엔드 | 개편 · Django 템플릿 유지 · 이미지 UI ⇒ HTML / CSS · 디자인 토큰 = CSS 변수 · 모바일 앱 X |

## ℹ️ 배포

### 1️⃣ 무료 구성 (Render + Neon + GitHub Actions)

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
    CI["<b>GitHub Actions CI</b><br/><small>ruff · pytest · 골든셋<br/>gitleaks · 이미지 빌드</small>"]
    RW["<b>Render 무료 웹</b><br/><small>Dockerfile 빌드 · 싱가포르 · 512MB<br/>autoDeployTrigger: checksPass</small>"]
    NE[("<b>Neon 무료 Postgres</b><br/><small>pgvector · 싱가포르</small>")]
    DJ["<b>Daily jobs</b><br/><small>매일 03:00 (한국 시간)<br/>process_ended_sessions · purge_trials</small>"]
    P --> CI -->|통과 커밋만| RW
    RW <--> NE
    DJ -->|직접 실행| NE
    classDef gray fill:#f2ede4,stroke:#d9d1c3,stroke-width:1.5px,color:#24211d
    classDef blue fill:#f8e3dd,stroke:#c2412d,stroke-width:1.5px,color:#24211d
    class P,NE gray
    class CI,RW,DJ blue
```

| 항목 | 내용 | 한계 |
| --- | --- | --- |
| 웹 | Render 무료 웹 서비스 · `https://paljapick.onrender.com` · 자동 HTTPS · 설정 `render.yaml` (Blueprint) | 15분 요청 없음 ⇒ 잠듦 · 깨어나는 데 약 1분 |
| DB | Neon 무료 (프로젝트당 1GB · 월 100 CU-시간 · pgvector · 카드 등록 없음) | 5분 유휴 ⇒ 멈춤 · 첫 쿼리 수백 ms 안에 재개 · Render 무료 DB는 30일 만료라 미사용 |
| 하루 1회 작업 | `.github/workflows/cron.yml` · 공개 레포라 무료 · 레포 Secrets `DATABASE_URL` · `SECRET_KEY` · `OPENAI_API_KEY` | 비밀값 없으면 건너뜀 · 예약 실행 몇 분 지연 가능 |
| 헬스 체크 | Render가 `Host: localhost:<PORT>`로 `/healthz` 호출 ⇒ `RENDER` 환경 변수 있을 때만 `localhost` 허용 | |
| 허용 도메인 | `RENDER_EXTERNAL_HOSTNAME`을 `ALLOWED_HOSTS` · CSRF 출처에 자동 추가 (`settings/prod.py`) | |
| 메모리 | 무료 인스턴스 512MB ⇒ `CHAT_STREAM_WORKERS=4` | |
| 비용 | 플랫폼 0원 · **LLM API 사용료 별도** | 서비스 하루 상한 `SERVICE_DAILY_LLM_CALLS`로 제한 |

### 2️⃣ 올리는 순서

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
    A["<b>① Neon</b><br/><small>프로젝트 생성 (싱가포르)<br/>직접 연결 문자열</small>"] --> B["<b>② Render</b><br/><small>New ⇒ Blueprint<br/>환경 변수 입력</small>"] --> C["<b>③ GitHub Secrets</b><br/><small>DATABASE_URL · SECRET_KEY<br/>OPENAI_API_KEY</small>"] --> D["<b>④ Daily jobs</b><br/><small>수동 1회 실행</small>"] --> E["<b>⑤ 점검</b><br/><small>/healthz 200<br/>첫 문장 실시간 표시</small>"]
    classDef gray fill:#f2ede4,stroke:#d9d1c3,stroke-width:1.5px,color:#24211d
    class A,B,C,D,E gray
```

| 단계 | 내용 | 상태 (2026.12.17) |
| --- | --- | :---: |
| ① Neon | 프로젝트 생성 · 지역 싱가포르 · pooler가 아닌 직접 연결 문자열 | ✅ |
| ② Render | Blueprint로 레포 연결 · `DATABASE_URL` 입력 · GitHub 앱 권한 = paljapick 레포 하나 | ✅ |
| ② Render 나머지 값 | `OPENAI_API_KEY` · `PRIVACY_CONTACT_EMAIL` · `SENTRY_DSN` | 📅 운영자 입력 예정 |
| ③ GitHub Secrets | `DATABASE_URL` · `SECRET_KEY` (긴 무작위 값) | ✅ |
| ④ Daily jobs | 수동 실행 1회 · 모든 단계 성공 | ✅ |
| ⑤ 점검 | `/healthz` = `{"ok": true}` · 자동 배포 (CI 통과 ⇒ 배포) 확인 | ✅ · 첫 문장 실시간 표시는 키 입력 후 |

- 계정 만들기 · 키 입력 = 운영자 직접 (레포 · 대화에 키 없음)
- `OPENAI_API_KEY` 없음 ⇒ 상담 답변 = 고정 문장
- 시작 명령의 `index_knowledge --if-possible` = 검수된 지식 문서만 색인 ⇒ 31개 모두 검수 전이라 운영 근거 검색 비어 있음 ⇒ **문서 검수 (`reviewed: true`) 선행 필요**

### 3️⃣ 공통 운영 항목

| 항목 | 방법 |
| --- | --- |
| 빌드 | 레포 `Dockerfile` 하나를 로컬 · Render가 같이 사용 · 로컬은 `docker compose` (web + postgres) |
| 마이그레이션 | 시작 명령에서 `migrate --noinput` 후 서버 실행 |
| 정적 파일 | `whitenoise`로 Django 직접 제공 · CDN 없음 |
| 비밀값 | Render 환경 변수 (`sync: false`) · GitHub Secrets · 이미지 · 레포에 키 없음 |
| SSE 스트리밍 | 응답 헤더 `Cache-Control: no-cache` · `X-Accel-Buffering: no` |
| 백그라운드 작업 | 세션 종료 그래프 = 웹 프로세스 안 `asyncio` 작업 ⇒ 재배포 때 끊길 수 있음 ⇒ Daily jobs의 `process_ended_sessions`가 빠진 건 재처리 (agents.md ⑥⑦) |
| 백업 | Neon 복원 기능 확인 · 부족하면 GitHub Actions 주 1회 `pg_dump` ⇒ 비공개 저장 |

<details>
<summary><b>📁 Railway 구성 (유료 전환 대비 보존)</b></summary>

- 2026.12.11 계획 · Railway 무료 체험 종료 ⇒ 월 $5부터 ⇒ 무료 구성 우선
- `Dockerfile` · `railway.json` · `settings/prod.py` 레포에 유지 ⇒ 사용자 증가 시 이전 가능

| 서비스 | 내용 |
| --- | --- |
| web | Django ASGI (uvicorn) · `paljapick.up.railway.app` |
| postgres | PostgreSQL + pgvector (외부 비공개 · 생성 시 확장 지원 확인 · 안 되면 pgvector 이미지 + 볼륨) |
| cron | 같은 이미지로 `process_ended_sessions` · `purge_trials` 하루 1회 |
| 배포 조건 | GitHub 연동 + "Wait for CI" |
| 비용 | 기본 요금 + 사용량 과금 · 사용량 알림 설정 |

</details>

## ℹ️ 보안 정리 (M0)

- 원본 코드 점검 결과 · 사용자 데이터 접근 권한 검사 (`user_id` 필터)는 원본도 양호

| # | 문제 (원본) | 처리 |
| :---: | --- | --- |
| S1 | 로그인 필요 POST API 4개에 `@csrf_exempt` (세션 생성 · 메시지 · 종료 등) | `csrf_exempt` 제거 · `fetch`에 CSRF 헤더 ⇒ 외부 사이트의 몰래 상담 생성 · LLM 비용 유발 차단 |
| S2 | 비밀번호 검증 설정만 있고 가입 때 미실행 | 가입 시 `validate_password()` |
| S3 | 로그인 시도 횟수 제한 없음 | `django-axes` · 실패 5회 ⇒ 일정 시간 잠금 |
| S4 | `DEBUG` 기본 켜짐 · `SECRET_KEY` 고정 문자열 | settings base / dev / prod 분리 · prod = `DEBUG=False` 고정 · `SECRET_KEY` 없으면 시작 실패 |
| S5 | 회원 탈퇴 · 데이터 삭제 없음 | 탈퇴 시 사주 · 상담 · 메모리 · 피드백 전부 삭제 |
| S6 | 운영 보안 헤더 없음 | `SECURE_SSL_REDIRECT` · 보안 쿠키 · HSTS · `SECURE_PROXY_SSL_HEADER` |
| S7 | 디버그 API (`api/debug/*`)가 운영 경로에 있음 | `DEBUG=True`일 때만 URL 등록 |
| S8 | 데모 사주를 오늘 날짜로 자동 생성 (`create_session`) | 제거 · 사주 등록 화면으로 안내 |
| CI | 비밀값 · 취약점 검사 없음 | `gitleaks` · `pip-audit` 추가 |

## ℹ️ 로그인 · 회원

### 1️⃣ 기능

| 기능 | 방법 | 상태 |
| --- | --- | :---: |
| 아이디 · 비밀번호 | 유지 + S2 · S3 보강 · **아이디 또는 이메일**로 로그인 | ✅ M0 |
| 소셜 로그인 | `django-allauth` · 구글 · 카카오 | ✅ M4 (2026.12.13) |
| 첫 로그인 후 출생 정보 | 내 사주 없으면 로그인마다 F1 등록 화면으로 | ✅ M4 |
| 비밀번호 재설정 | 이메일 링크 · 가입 여부 비공개 | ✅ M4 |
| 이메일 인증 | 가입 확인 메일 · 다시 보내기 · 이메일 바꾸기 · 인증된 주소로만 요약 메일 | ✅ M4 |
| 체험 계정 | "체험해 보기" ⇒ 예시 사주 임시 계정 즉시 로그인 · 가입 · 개인정보 입력 없음 | ✅ M3 (2026.12.13) |
| 회원 탈퇴 | S5 | ✅ M0 |

| 체험 계정 규칙 | 내용 |
| --- | --- |
| 예시 사주 | 4개 (봄 · 여름 · 가을 · 겨울생 · 지어낸 생년월일 · 하나는 시각 모름) |
| 계정 | 비밀번호 없음 (로그아웃 = 끝) · 새 사주 등록 막음 · "지금 끝내기" |
| 생성 상한 | 같은 IP 하루 5개 · 전체 하루 200개 (IP는 HMAC 값만 저장) |
| 위치 | `core/trial.py` · `/trial` |

- 카카오: 개인 개발자 사용 가능 · 이메일 동의 항목은 비즈 앱 전환 필요 가능 ⇒ 이메일 없이도 가입 가능하게
- 리디렉트 주소: `https://paljapick.onrender.com/accounts/google/login/callback/` · `.../kakao/login/callback/` (도메인 변경 시 재등록)

<details>
<summary><b>📁 소셜 로그인 구현 메모 (2026.12.13)</b></summary>

- 위치: `core/accounts.py` (어댑터) · `web/templates/allauth/` · `account/` · `socialaccount/` · 테스트 `tests/test_auth_social.py`

| 항목 | 내용 |
| --- | --- |
| allauth 사용 범위 | 소셜 로그인 · 비밀번호 재설정 · 이메일 인증 · 이메일 바꾸기 · 비밀번호 바꾸기 / 만들기만 · 로그인 · 가입 · 체험 · 탈퇴는 기존 뷰 유지 (`/accounts/login` · `signup` ⇒ 기존 화면) |
| 로그인 백엔드 | `ModelBackend` 대신 allauth 백엔드 ⇒ 라벨대로 아이디 또는 이메일 로그인 |
| 화면 | allauth 레이아웃 · 요소 템플릿 덮어쓰기 ⇒ 모든 allauth 화면 = 로그인과 같은 가운데 카드 · 자주 보는 화면 · 메일 문구 우리 말투로 |
| 소셜 버튼 | 키 있는 공급자만 표시 (`GOOGLE_CLIENT_ID` · `KAKAO_CLIENT_ID`) · 카카오 먼저 · POST 폼 · 공급자 가이드 색 토큰 · 로고는 사용 규정 확인 후 |
| 개인정보 | 구글 = `email`만 · 카카오 = 동의 항목 없음 (`KAKAO_SCOPE`로 `account_email` 추가 가능) · 이름 · 닉네임 미저장 · 아이디 = 이메일 앞부분 또는 `kakao_xxxxxxxx` · 공급자 토큰 미저장 |
| 같은 이메일 기존 계정 | 자동 병합 X (`SOCIALACCOUNT_EMAIL_AUTHENTICATION=False`) ⇒ 공급자 이메일 인증만 믿고 남의 계정 진입 방지 |
| 이메일 하나 | `ACCOUNT_CHANGE_EMAIL` · 확인 링크 후 변경 · 가입 시 중복 이메일 거부 · 기존 가입자 이메일은 `core/0010`이 "확인 전"으로 이전 |
| 비밀번호 없는 소셜 계정 탈퇴 | "모두 지워진다" 확인 체크 · 내 정보에서 비밀번호 만들기 가능 |
| 배포 때 할 일 | 콘솔에 리디렉트 주소 등록 · 키를 Render 환경 변수에 · 실제 메일 발송 설정 (`EMAIL_*`) · 실제 공급자 로그인 확인 (테스트는 응답 흉내) |

</details>

## ℹ️ 데모 운영 규칙 · 개인정보

### 1️⃣ 운영 규칙

| 항목 | 규칙 |
| --- | --- |
| 체험 계정 | 데이터 **7일 뒤 자동 삭제** (`purge_trials` · Daily jobs) · 새 체험 계정 만들 때도 만료분 먼저 삭제 |
| 메시지 제한 | 일반 하루 50건 · 체험 하루 20건 (`core/limits.py` `daily_limit_for`) |
| **서비스 하루 상한** | `SERVICE_DAILY_LLM_CALLS` (기본 1500 · 재시도 · 대체 모델 포함) 초과 ⇒ "오늘 체험 한도가 다 찼어요" · 예산 결정 전 핵심 안전장치 |
| OpenAI 월 한도 | 대시보드에서 낮게 설정 |
| 고지 | 개인정보처리방침 · "상담 내용은 답변 생성을 위해 OpenAI로 전송" · "사주 상담은 참고용" |
| 받는 개인정보 | 출생 정보 (필수) · 이메일 (선택) · 실명 X · 닉네임만 |
| 보관 | 상담 메모리 1년 · 체험 계정 7일 · 탈퇴 즉시 삭제 |

- 하루 상한 구현 (2026.12.13): `core/usage.py` · 상담 메시지 · 요약 API가 처리 전 확인 (429 `service_limit`) · 처리 후 `DailyLlmUsage`에 호출 · 토큰 · 추정 비용 누적 · 동시 요청 몇 건만큼 초과 가능

### 2️⃣ 개인정보처리방침 (`/privacy`)

| 항목 | 내용 |
| --- | --- |
| 위치 | `web/templates/privacy.html` · 값 `core/privacy.py` · 테스트 `tests/test_privacy.py` |
| AI 위탁처 | `LLM_*_MODEL`의 공급자 접두어에서 자동 표시 (공급자 변경 ⇒ 방침도 변경) |
| 보관 기간 | `MEMORY_RETENTION_DAYS` · `TRIAL_DAYS` · `LOGIN_FAILURE_RETENTION_HOURS` |
| 기타 위탁처 | Sentry = `SENTRY_DSN` 있을 때만 · 메일 발송 = `PRIVACY_EMAIL_SERVICE` 있을 때만 |
| 서버 위치 | `PRIVACY_HOSTING` = "Render (싱가포르) · Neon (싱가포르)" (`render.yaml`) |
| 문의처 | `PRIVACY_CONTACT_EMAIL` · 비우면 공개 이슈 게시판 주소 ⇒ **운영자 메일 입력 필요** |
| 가입 화면 | "가입하면 만 14세 이상이고 개인정보처리방침을 확인했다는 뜻이에요" · 별도 동의 체크 X |
| 아직 없는 것 | 상담 기록 하나씩 지우기 (문의로 처리) |

| 방침에 맞춰 바꾼 동작 | 이유 |
| --- | --- |
| 함께 볼 사람 **이름 LLM 미전송** (한 줄 풀이 "이분은" ⇒ 화면에서 이름 치환 · oneliner v2) | 채팅 화면 안내 "이름과 생년월일은 보내지 않아요"와 불일치 |
| 소셜 계정 `extra_data` = 공급자 사용자 번호만 | allauth가 응답 전체 (카카오 닉네임 · 프로필 사진) 저장 |
| 로그인 성공 기록 미저장 (`AXES_DISABLE_ACCESS_LOG`) · 실패 기록 하루 뒤 · 탈퇴 시 삭제 | axes 기록은 사용자 FK가 없어 CASCADE 삭제 안 됨 |
| 함께 볼 사람 지우기 (그 사주 상담도 삭제) | 등록 화면 "언제든 지울 수 있어요" 안내에 기능 없음 |
| 제목 글꼴 직접 호스팅 | 방문자 IP의 Google 전달 제거 |
| 태어난 도시 수집 항목 추가 | 시태양시 경도 계산 (#43) |

## ℹ️ 관측 · 모니터링

| 대상 | 도구 | 설정 |
| --- | --- | --- |
| 서버 오류 | Sentry 무료 플랜 | `send_default_pii=False` · 요청 본문 · 쿠키 전송 끔 · 출생 정보 · 메시지 필드 마스킹 · 오류율 메일 알림 |
| LLM 호출 | Langfuse Cloud (계획) | 이름 · 출생 정보 마스킹 (tech-stack.md 6.1) |
| 사용량 · 비용 | `manage.py llm_usage --days 7` · OpenAI 대시보드 · Admin "하루 LLM 사용량" | 날짜별 합계 · 답변당 평균 · 95백분위 호출 · 토큰 · 비용 · 경로별 평균 · 월 예상 비용 · 단가 `LLM_PRICES` (추정값) |
| 가동 상태 | Render 헬스 체크 (`/healthz`) + 외부 업타임 체크 (무료) | |

## ℹ️ 프론트엔드 개편

### 1️⃣ 방향

| 항목 | 결정 |
| --- | --- |
| 틀 | Django 템플릿 유지 · SPA · 빌드 도구 X |
| 스타일 | 이미지 UI ⇒ HTML / CSS · 디자인 토큰 = CSS 변수 (`static/css/tokens.css`) |
| 레이아웃 | 모바일 우선 반응형 · 모바일 앱 X |
| 상호작용 | 바닐라 JS + `EventSource` (SSE) |
| 차트 | CSS 막대 · 서버 SVG (오행 오각형 · 신강약 눈금 · F7 운세 흐름) |
| 답변 표시 | 서버 `markdown-it-py` 렌더링 (원시 HTML · 링크 · 이미지 끔) |
| 접근성 | 오행 색 + 글자 라벨 · 키보드로 전 기능 · 명도 대비 WCAG 2.2 AA |

### 2️⃣ 디자인 방향 · A안 "한지와 인주"

| 항목 | 내용 |
| --- | --- |
| 색 | 따뜻한 한지색 바탕 · 강조색 = 인주 빨강 하나 (주요 버튼 · 현재 메뉴 · 내 일간 · 고른 것만) |
| 글꼴 | 제목 · 한자 = 명조 (Noto Serif KR) · 본문 = 기기 기본 고딕 |
| 정렬 규칙 | 패널 한 모양 (흰 바탕 · 옅은 테두리 · 모서리 16px) · 간격 24px · 구역 머리 = "명조 제목 + 작은 설명 + 오른쪽 버튼" · 구역 사이 가는 선 |
| 도장 모티프 | 로고 · 주제 카드에 한자 도장 (緣 · 財 · 業 · 康 · 我 · 心 · 運 · 擇 · 命) · 고르면 인주색 + 살짝 기울임 |
| 한지 결 | 배경 옅은 노이즈 (`--texture-paper` · `none`으로 끔) |
| 움직임 | 카드 차례로 떠오름 · 호버 시 살짝 뜸 · `prefers-reduced-motion`이면 끔 |
| 시안 | claude.ai 디자인 캔버스 "팔자픽 디자인 시안 후보" · 확정본 "v4 · 내 사주" · "v6 · …" 보드 |

| 화면 (v6) | 구성 |
| --- | --- |
| 홈 | ① 주제 9개 ② 질문창 · 로그인 전 질문창 아래 로그인 안내 |
| 내 사주 | 한 줄 (폭 1040px) 스크롤 · 사주팔자 ⇒ 오행 ⇒ 십성 ⇒ 대운 ⇒ 세운 ⇒ 신강 · 신약 ⇒ 계산 설정 |
| 상담 | 대화 한 칸 (폭 720px) · 근거는 답변 아래 접기 · + 버튼으로 함께 볼 사람 |
| 등록 | 내 사주 · 함께 볼 사람 분리 · 고르는 입력 · 하단 고정 버튼 · 태어난 도시 선택 |
| 운세 흐름 | 대운 · 세운 · 월운 막대 그래프 · 구간 풀이 · 이 시기 상담하기 (F7) |
| 상담 리포트 | 네 칸 리포트 · PDF 저장 인쇄 화면 (F6) |

<details>
<summary><b>📁 답변 표시를 서버 렌더링으로 바꾼 이유 (2026.12.13)</b></summary>

| 항목 | 내용 |
| --- | --- |
| 처음 설계 | 브라우저 `marked` 변환 + `DOMPurify` 정리 |
| 바꾼 방식 | 서버 `markdown-it-py` (`core/markdown.py`) · `html: False` · 링크 · 이미지 · 자동 링크 · 참조 링크 규칙 끔 |
| 이유 | LLM이 만든 주소 · 추적 이미지 원천 차단 (걸러 내기 X · 처음부터 안 만듦) · 외부 스크립트 불필요 · 안전 규칙 pytest 검증 (`tests/test_consult_ui.py`) |
| 인용 | 답변의 `[n]` ⇒ 근거 카드 버튼 |
| 사용자 글 | `textContent`로만 삽입 · `innerHTML`은 서버 렌더링 HTML에만 |
| 스트리밍 (M4) | `token` 이벤트마다 **지금까지 답변 전체**를 같은 규칙으로 렌더링해 `html` 전송 ⇒ 문장 사이 목록 · 문단 끊김 방지 · `done`에서 최종 HTML 교체 |

</details>

<details>
<summary><b>📁 디자인 토큰 관리</b></summary>

- 모든 색 · 글꼴 · 간격 · 모서리 · 그림자 = `tokens.css` 변수만 사용 ⇒ 이 파일만 바꾸면 전체 화면 변경
- 오행 5색 = 차트 · 명식표 · 근거 카드 공용 ⇒ 토큰 분리 필수 · 글자용 진한 오행색 `--element-*-text` 별도

```css
:root {
  --color-bg: …;  --color-surface: …;  --color-text: …;  --color-primary: …;
  --color-wood: …; --color-fire: …; --color-earth: …; --color-metal: …; --color-water: …;
  --font-body: …;  --font-display: …;
  --space-1: 4px; --space-2: 8px; …
  --radius-sm: …;  --radius-lg: …;
}
```

</details>

### 3️⃣ 화면별 개편 시점

| 화면 | 시점 |
| --- | --- |
| 공통 레이아웃 · `tokens.css` · 홈 | M0 (A안 토큰) |
| 로그인 · 회원가입 (계정만) | 2026.12.12 |
| F1 출생 정보 입력 · F2 명식표 | 화면 2026.12.12 · 실제 값 M1 엔진 |
| 상담 채팅 (근거 카드 · 피드백) | M3 (2026.12.13) · `--layout-chat` 720px · `--layout-wide` 1040px |
| 스트리밍 진행 단계 | M4 (2026.12.13) · 지난 단계 ✓ · 지금 단계 점 애니메이션 · 첫 문장 오면 답변으로 교체 |
| 메모리 관리 (`/memory`) · 소셜 로그인 버튼 | M4 (2026.12.13) |
| 옛 화면 정리 · 시안 맞추기 · 대비 · 글꼴 | D 단계 (2026.12.14) |
| F6 리포트 · F7 운세 흐름 · 태어난 도시 | M5 (2026.12.17) |

### 4️⃣ D 단계 · 시안 적용 (2026.12.14)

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
    A["<b>1차</b><br/><small>옛 화면 정리</small>"] --> B["<b>2차</b><br/><small>화면별 시안 맞추기</small>"] --> C["<b>3차</b><br/><small>명도 대비 · 키보드</small>"] --> D["<b>4차</b><br/><small>제목 글꼴 직접 호스팅</small>"]
    classDef green fill:#e5f1e9,stroke:#3f8f5b,stroke-width:1.5px,color:#24211d
    class A,B,C,D green
```

- 기준: 확정 시안 (v6 보드 8개 + v4 내 사주)과 실제 화면 일치 · 토큰은 이미 A안 값

<details>
<summary><b>📁 1차 · 옛 화면 정리</b></summary>

- 메뉴 "상담하기" = 홈 (옛 `/categories` 두루마리 화면 제거) · `/categories` · `/consult/` ⇒ 홈 · GET으로 세션 만들던 `/categories/<주제>/go` 삭제 (`POST /consult/start`로 대체)
- 상담 요약 ⇒ 상담 기록의 "요약" 화면
- 로그인 뒤 홈 안내 = "내 사주(乙木 · 己未 대운)를 근거로 답해 드려요." (성별 없으면 일간만)
- 삭제: `base.html` · `style.css` · `consult.css` · `categories.css` · `consult_result.css` · `consult.js` · 이미지 UI · `YoonDokrip.ttf` (라이선스 미확인) · `.prose`는 `app.css`로 이동

</details>

<details>
<summary><b>📁 2차 · 화면별 시안 맞추기</b></summary>

| 화면 | 내용 |
| --- | --- |
| 홈 · 상담 | 구조 · 문구 · 상태 이미 일치 ⇒ 유지 |
| 내 사주 (F2) | v4 + v6 순서로 재구성 (전에는 대운 · 세운 · 신강약이 한 패널) |
| 오행 | 상생 (실선) · 상극 (점선) 오각형 SVG · 8글자 ↔ 지장간 포함 토글 · 보정 적용 보기 · 라디오 + CSS `:has()` (스크립트 X) |
| 대운 | 카드별 만 나이 · 십성 · 연도 · 지금 대운 표시 · "지금 / 다음 대운" 한 줄 |
| 세운 | 올해부터 5년 (전에는 2년) |
| 신강 · 신약 | 0 \~ 100점 눈금 · 신약 · 중화 · 신강 구간 (`WEAK_AT` · `STRONG_AT`) · 내 점수 |
| 시안과 다른 점 | 대운 · 세운 설명 문장 ⇒ LLM 없이 지어내지 않도록 십성 · 오행 핵심어 (`TEN_GOD_KEYWORDS` · `ELEMENT_KEYWORDS`)만 |
| 등록 (F1) | 이름 "실명이 아니어도 괜찮아요. 이름은 화면에만 쓰고 AI에는 보내지 않아요." · 성별 "대운이 흐르는 방향(순행·역행)을 정할 때 써요." |

</details>

<details>
<summary><b>📁 3차 · 명도 대비 · 키보드 점검 (WCAG 2.2 AA)</b></summary>

- 방법: 로컬 서버 전 화면의 보이는 글자색 ↔ 실제 배경 (반투명 · opacity 포함) 대비 측정 · Tab · 화살표 · Esc 직접 이동

| 구분 | 문제 | 수정 |
| --- | --- | --- |
| 대비 | 오행 한자 2.6 \~ 4.1:1 | 글자용 진한 오행색 `--element-*-text` (4.5:1 이상) |
| 대비 | 주제 흐리기 `opacity: 0.55` ⇒ 2.5 \~ 3.6:1 | 한지색 배경 + 보조색 글자 (5.5:1) |
| 대비 | "진행 중" 배지 4.45:1 | `--color-success` 한 단계 진하게 |
| 대비 | 상담 입력창 포커스 = 연한 그림자 | 홈 질문창과 같은 파란 포커스 테두리 |
| 키보드 | 주제 바꿀 때마다 질문창으로 포커스 이동 ⇒ 화살표 탐색 불가 | 마우스 · 터치일 때만 이동 |
| 키보드 | 좁은 화면 메뉴 Esc로 안 닫힘 | `nav.js` · Esc ⇒ 닫고 "메뉴" 버튼 포커스 |

- 테스트: `tests/test_contrast.py` · `tokens.css` 값으로 글자 · 배경 짝 47개 대비 계산 · 한자 진한 글자색 · 흐리기 opacity 금지 확인

</details>

<details>
<summary><b>📁 4차 · 제목 글꼴 직접 호스팅</b></summary>

- Noto Serif KR 700 ⇒ `web/static/fonts/` · `fonts/noto-serif-kr.css` · Google Fonts 연결 제거 ⇒ 방문자 IP Google 미전달
- 유니코드 범위별 조각 124개 (woff2 · 총 3.6MB) 그대로 ⇒ 화면에 쓰인 글자 조각만 다운로드 (화면당 수십 \~ 수백 KB) · `font-display: swap`
- 라이선스: SIL Open Font License 1.1 (`web/static/fonts/noto-serif-kr/OFL.txt`)
- 테스트: 응답에 `googleapis` · `gstatic` 없음 · CSS가 가리키는 조각 파일 존재 · 라이선스 파일 존재

</details>

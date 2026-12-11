# 팔자픽 고도화 — 배포·운영·보안·프론트엔드

> 짝 문서: [design.md](design.md) (아키텍처) · [features.md](features.md) (기능 명세) · [tech-stack.md](tech-stack.md) (기술 스택) · [agents.md](agents.md) (멀티 에이전트)
> 상태: 초안 v0.2 (2026-12-11)

이 문서는 **어디에 어떻게 올리고, 어떻게 지키고, 화면을 어떻게 바꾸는가**를 정한다.

---

## 0. 결정 요약

| 항목 | 결정 |
|---|---|
| 운영 성격 | **포트폴리오 데모.** 누구나 들어와 체험할 수 있지만 규모는 작게, 개인정보는 최소한으로 받는다 |
| 마감 | 없음. 주 단위 일정 대신 **단계마다 배포 가능한 상태**(CI에서 이미지 빌드·운영 설정 점검 통과)를 유지한다 |
| 배포 | **보류.** 1순위 후보는 Railway (GitHub 연동 자동 배포, `*.up.railway.app` HTTPS 주소). 기존 계정의 무료 체험이 끝나 유료 플랜이 필요해 시점·플랫폼을 나중에 정한다 |
| DB | Railway PostgreSQL + pgvector |
| 로그인 | **소셜 로그인(구글·카카오) 추가 + 기존 아이디·비밀번호 유지(보안 보강)** |
| 결제 | 없음. 추가하지 않는다 (원본에도 결제 기능 없음) |
| 오류 추적 | **Sentry 무료 플랜** (개인정보 전송 끔) |
| LLM 추적 | Langfuse Cloud 무료 플랜 + 마스킹 |
| 예산 | 미정. M3에서 메시지당 실제 비용을 잰 뒤 정한다. 그때까지 비용 안전장치(4장)로 막는다 |
| 프론트엔드 | **개편한다.** Django 템플릿 유지, 이미지 UI → HTML/CSS, 디자인 토큰은 CSS 변수. 모바일 앱은 만들지 않는다 |

---

## 1. 배포 구성 (Railway, 보류 중)

> **상태 (2026-12-11):** 배포는 보류했다. 아래는 Railway로 갈 때의 계획이며, `Dockerfile`·`railway.json`·운영 설정(`settings/prod.py`)은 이미 레포에 있다. 다른 플랫폼을 고르면 이 장만 바꾼다.

```
GitHub main push
  └─ GitHub Actions: ruff → pytest → 사주 골든셋     (실패하면 배포 안 함)
  └─ Railway: GitHub 연동으로 Dockerfile 빌드 → 배포  ("Wait for CI" 설정)

Railway 프로젝트 (private network로 연결)
  ├─ web       : Django ASGI (uvicorn), 공개 주소 paljapick.up.railway.app
  ├─ postgres  : PostgreSQL + pgvector (외부 공개 안 함)
  └─ cron      : 같은 이미지로 관리 명령 실행 (하루 1회)
                 process_ended_sessions, 체험 계정 정리, 메모리 보관 기간 정리
```

| 항목 | 방법 | 비고 |
|---|---|---|
| 주소 | `paljapick.up.railway.app` (Railway 기본 도메인, 자동 HTTPS) | 이름이 이미 쓰이고 있으면 다른 이름. 나중에 도메인을 사면 연결만 하면 됨 |
| 빌드 | 레포의 `Dockerfile` 하나를 로컬·Railway가 같이 쓴다 | 로컬은 `docker compose`(web + postgres) |
| 마이그레이션 | 배포 시작 명령에서 `migrate` 후 서버 실행 | `python manage.py migrate --noinput && uvicorn ...` |
| 정적 파일 | `whitenoise`로 Django가 직접 제공 | 별도 CDN 없음 |
| 비밀값 | Railway 서비스 변수 (`SECRET_KEY`, `OPENAI_API_KEY`, `DATABASE_URL`, `SENTRY_DSN` …) | 이미지·레포에 키를 넣지 않음 |
| DB | Railway PostgreSQL. **pgvector는 템플릿/확장 지원을 생성 시 확인** | 안 되면 pgvector 이미지를 Railway 서비스 + 볼륨으로 직접 띄움 |
| 백업 | Railway DB 백업 기능을 확인해 켠다. 없거나 부족하면 GitHub Actions에서 주 1회 `pg_dump` → 비공개 저장 | 데모라 이 정도로 충분 |
| SSE 스트리밍 | 응답 헤더 `Cache-Control: no-cache`, `X-Accel-Buffering: no` | **M0 체크리스트:** 배포 직후 첫 문장이 끊김 없이 실시간으로 나오는지 확인 |
| 백그라운드 작업 | 세션 종료 그래프는 웹 프로세스 안 `asyncio` 작업 → 재배포 때 끊길 수 있음 | cron 서비스의 `process_ended_sessions`가 빠진 건을 다시 처리 (agents.md 3장 ⑥⑦) |
| 비용 | 기본 요금 + 사용량 과금 | Railway 사용량 알림을 설정하고, 한도를 넘으면 알림 |

### 처음 배포하는 시점: 보류
- 원래 계획은 M0 끝에 먼저 올리는 것이었지만, 플랫폼 비용을 정할 때까지 미룬다.
- 그동안 CI가 매번 Docker 이미지 빌드와 `check --deploy`를 돌려, 결정하면 바로 올릴 수 있는 상태를 유지한다.
- 소셜 로그인(M4)은 리디렉트 주소가 필요하므로, 그 전에는 배포 주소를 정해야 한다. 로컬 개발용 주소로 먼저 붙일 수는 있다.

---

## 2. 보안 정리 (M0)

원본 코드에서 확인한 문제와 처리 방법이다. 사용자 데이터 접근 권한 검사(`user_id` 필터)는 원본에서도 잘 되어 있었다.

| # | 문제 (원본) | 처리 |
|---|---|---|
| S1 | 로그인이 필요한 POST API 4개에 `@csrf_exempt` (`core/views.py`: 세션 생성·메시지·종료 등) | `csrf_exempt` 제거, 프론트 `fetch`에 CSRF 토큰 헤더 추가. 외부 사이트가 로그인한 사용자 몰래 상담을 만들거나 LLM 비용을 쓰게 하는 공격을 막음 |
| S2 | 비밀번호 검증 설정은 있는데 회원가입에서 실행하지 않음 | 가입 시 `validate_password()` 실행 |
| S3 | 로그인 시도 횟수 제한 없음 | `django-axes`로 실패 5회 시 일정 시간 잠금 |
| S4 | `DEBUG` 기본값 켜짐, `SECRET_KEY` 기본값 고정 문자열 | settings를 base/dev/prod로 나누고, prod는 `DEBUG=False` 고정·`SECRET_KEY` 없으면 시작 실패 |
| S5 | 회원 탈퇴·데이터 삭제 기능 없음 | 탈퇴 시 사주·상담·메모리·피드백을 모두 삭제 (출생 정보를 다루는 서비스라 필수) |
| S6 | 운영 보안 헤더 없음 | prod에서 `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, HSTS, `SECURE_PROXY_SSL_HEADER` 설정 |
| S7 | 디버그 API(`api/debug/*`)가 운영 경로에 있음 | `DEBUG=True`일 때만 URL 등록 (design.md 8장) |
| S8 | 데모 사용자 사주를 오늘 날짜로 자동 생성하는 코드 (`create_session`) | 제거하고 사주 등록 화면으로 안내 |

추가로 CI에 `gitleaks`(비밀값 검사)와 의존성 취약점 검사(`pip-audit`)를 넣는다.

---

## 3. 로그인·회원

| 기능 | 방법 | 시점 |
|---|---|---|
| 기존 아이디·비밀번호 | 유지 + S2·S3 보강 | M0 |
| **소셜 로그인** | `django-allauth`로 구글·카카오 | M4 (프론트 로그인 화면 개편과 함께) |
| 첫 로그인 후 출생 정보 입력 | 소셜 로그인 직후 F1 입력 화면으로 보냄 | M4 |
| 비밀번호 재설정 | 이메일 링크 (allauth 기능 사용) | M4 |
| 이메일 인증 | 요약 리포트 메일을 보내기 전에 인증된 이메일만 허용 | M4 |
| **체험 계정** | "체험해 보기" 버튼 → 예시 사주가 든 임시 계정으로 바로 로그인. 가입·개인정보 입력 없음 | M3 (데모 공개 전) |
| 회원 탈퇴 | S5 | M0 |

- 카카오 로그인은 개인 개발자도 쓸 수 있지만, 이메일 같은 일부 동의 항목은 비즈 앱 전환이 필요할 수 있다. 붙일 때 확인하고, 이메일을 못 받으면 이메일 없이 가입되게 한다.
- 소셜 로그인 리디렉트 주소는 Railway 주소(`https://paljapick.up.railway.app/...`)로 등록한다. 도메인을 바꾸면 다시 등록해야 한다.

---

## 4. 데모 운영 규칙

| 항목 | 규칙 |
|---|---|
| 체험 계정 | 예시 사주 3~4개 중 하나로 시작. **데이터는 7일 뒤 자동 삭제** (cron) |
| 메시지 제한 | 일반 사용자 하루 50건, 체험 계정 하루 20건 (DB 카운트) |
| **서비스 전체 하루 상한** | 하루 LLM 호출 수가 상한을 넘으면 "오늘 체험 한도가 다 찼어요" 안내. 예산을 정하기 전까지의 핵심 안전장치 |
| OpenAI 월 한도 | 대시보드에서 낮게 설정 |
| 고지 | 짧은 개인정보처리방침 페이지 + "상담 내용은 답변 생성을 위해 OpenAI로 전송됩니다" 안내 + "사주 상담은 참고용" 문구 |
| 받는 개인정보 | 출생 정보(필수), 이메일(선택, 소셜 로그인 시 제공되는 범위). 실명은 받지 않고 닉네임만 |
| 보관 | 상담 메모리 1년, 체험 계정 7일, 탈퇴 즉시 삭제 |

---

## 5. 관측·모니터링

| 대상 | 도구 | 설정 |
|---|---|---|
| 서버 오류 | **Sentry** (무료 플랜) | `send_default_pii=False`, 요청 본문·쿠키 전송 끔, 출생 정보·메시지 필드 마스킹. 오류율이 높아지면 메일 알림 |
| LLM 호출 | Langfuse Cloud | 이름·출생 정보 마스킹 (tech-stack.md 6.1) |
| 사용량·비용 | Railway 사용량 알림, OpenAI 대시보드, 서비스 하루 상한 로그 | |
| 가동 상태 | Railway 헬스체크(`/healthz`) + 외부 업타임 체크(무료) | |

---

## 6. 프론트엔드 개편

### 현재 상태
- 버튼·입력 라벨까지 **PNG 이미지로 만든 UI**다. (`login-btn.png`, `signup_birthyear.png` 등, 회원가입 화면에 `<img>` 23개)
- 그래서 반응형, 접근성(스크린 리더·확대), 디자인 토큰 적용이 어렵다.
- 폰트 `YoonDokrip.ttf`의 웹 사용 라이선스 확인이 필요하다.

### 방향
| 항목 | 결정 |
|---|---|
| 틀 | **Django 템플릿 유지.** SPA·빌드 도구 없이 간다 |
| 스타일 | 이미지 UI를 실제 HTML/CSS로 바꾼다. 디자인 토큰은 **CSS 변수**(`static/css/tokens.css`) |
| 레이아웃 | 모바일 우선 반응형. 모바일 앱은 만들지 않는다 |
| 상호작용 | 바닐라 JS + `EventSource`(SSE). 필요하면 HTMX를 부분적으로 |
| 차트 | ECharts (오행·십성 분포, 신강약 점수, F7 타임라인) |
| 답변 표시 | `marked` + `DOMPurify` (LLM 출력 XSS 방지) |
| 접근성 | 오행 색상에 글자 라벨 함께 표시, 키보드로 모든 기능 사용 가능, 명도 대비 확인 |

### 디자인 토큰 받는 방법
- 시안(디자인 토큰)은 나중에 받는다. 그전까지 **임시 토큰**으로 화면 구조를 만든다.
- 모든 색·글꼴·간격·모서리·그림자는 `tokens.css`의 변수만 쓴다. 시안이 오면 **이 파일만 바꾸면** 전체 화면이 바뀌게 한다.
  ```css
  :root {
    --color-bg: …;  --color-surface: …;  --color-text: …;  --color-primary: …;
    --color-wood: …; --color-fire: …; --color-earth: …; --color-metal: …; --color-water: …;
    --font-body: …;  --font-display: …;
    --space-1: 4px; --space-2: 8px; …
    --radius-sm: …;  --radius-lg: …;
  }
  ```
- 오행 5색은 차트·명식표·근거 카드에서 같이 쓰므로 토큰으로 반드시 분리한다.

### 화면별 개편 시점
| 화면 | 시점 |
|---|---|
| 공통 레이아웃, `tokens.css`, 홈 | M0 끝 (임시 토큰) |
| F1 출생 정보 입력, F2 명식표 | M1 |
| 상담 채팅 (근거 카드·피드백 포함) | M3 |
| 스트리밍 진행 단계, 메모리 관리 | M4 |
| 로그인·회원가입 (소셜 로그인) | M4 |
| **시안 적용** | 디자인 토큰을 받는 시점에 끼워 넣는 독립 단계 |

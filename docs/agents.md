<div align="center">

# 사주 상담 챗봇의 LangGraph 멀티 에이전트 설계

> 에이전트를 **몇 개 두고 · 어떻게 협업시키고 · 각각 어떤 기술로** 만드는가 정리<br/>
Router ⇒ SajuAnalyst ⇒ Retriever ⇒ Counselor ⇄ Verifier · 세션 종료 그래프 · SSE 스트리밍<br/>

![LangGraph](https://img.shields.io/badge/LangGraph-StateGraph-555555?style=flat-square&logo=langchain&logoColor=white&labelColor=1C3C3C)
![LangChain](https://img.shields.io/badge/LangChain-init_chat_model-555555?style=flat-square&logo=langchain&logoColor=white&labelColor=1C3C3C)
![OpenAI](https://img.shields.io/badge/OpenAI-gpt--4o--mini-555555?style=flat-square&logo=openai&logoColor=white&labelColor=412991)
![Pydantic](https://img.shields.io/badge/Pydantic-v2-555555?style=flat-square&logo=pydantic&logoColor=white&labelColor=E92063)
![SSE](https://img.shields.io/badge/SSE-Streaming-555555?style=flat-square&logo=html5&logoColor=white&labelColor=E34F26)

[전체 README](../README.md) · [배포 사이트](https://paljapick.onrender.com) · [설계 문서](design.md) · [기능 명세](features.md) · [기술 스택](tech-stack.md) · [플랫폼 및 보안](platform.md)

</div>

| 항목 | 내용 |
| --- | --- |
| 다루는 범위 | 협업 방식 · 전체 그래프 · 에이전트 명세 · 공유 상태 · LangGraph 기능 · 스트리밍 · 실패 처리 · 프롬프트 · 테스트 · 구현 순서 |
| 기준 문서 | **공유 상태(`ConsultState`)와 그래프 구조의 기준** · 다른 문서와 다르면 이 문서 우선 |
| 문서 상태 | 초안 v0.2 (2026.12.11) · F6 Summarizer · 측정 도구 반영 (2026.12.17) |
| 짝 문서 | [design.md](design.md) 아키텍처 · [features.md](features.md) 기능 명세 · [tech-stack.md](tech-stack.md) 기술 스택 |

<details>
<summary><b>📁 v0.2 변경 요약</b></summary>

- 복합 질문 동시 실행(Send + Composer)을 v1에서 빼고 M5 비교 실험으로 옮김 → v1은 Counselor 1회 호출로 두 관점을 합침
- 스트리밍 경로의 Verifier를 "문장 단위 버퍼 검사 + 엔진 값으로 즉시 교정"으로 변경 (LLM 재작성은 비스트리밍 경로만)
- 질문 재작성을 Router 출력(`search_query`)에 합쳐 소형 모델 호출 1회 절감
- Retriever의 사주 기반 필터를 하드 필터 → 점수 가산(boost)으로 변경
- Verifier 사실 대조 기준을 원국 + 운(대운·세운·월운)으로 넓히고, 검사 패턴을 "소유 표현"으로 한정
- 잡담은 소형 모델, 재시도·시간 상한·호출 상한을 문서 전체에서 통일
- 1인 개발 반영: 세션 종료 그래프는 Celery 없이 백그라운드 작업, 벡터 저장소는 pgvector 하나, 팀 역할 분담 → 혼자 하는 구현 순서

</details>

## ℹ️ 협업 방식 고르기

멀티 에이전트를 구성하는 대표적인 방식은 4가지다.

| 방식 | 구조 | 장점 | 단점 |
|---|---|---|---|
| **A. 파이프라인** | 정해진 순서로 앞 단계 결과를 다음 단계에 넘김 | 예측 가능, 디버깅 쉬움, 비용 일정 | 유연성 낮음 |
| **B. 감독자(Supervisor)** | 감독 에이전트가 매번 다음에 누구를 부를지 LLM으로 결정 | 유연함 | LLM 호출이 늘고, 같은 질문에도 경로가 달라질 수 있음 |
| **C. 계층형** | 감독자 아래에 팀별 감독자를 또 둠 | 큰 시스템에 적합 | 우리 규모에서는 과함 |
| **D. 자유 대화(Swarm)** | 에이전트끼리 서로 직접 넘겨줌 | 창의적 협업 | 결과·비용 예측이 가장 어려움 |

### 1️⃣ 결정: **"라우터가 있는 파이프라인" (A + 분기)**
- 진입점에서 **Router가 질문 유형을 한 번만** 판단한다. 이후에는 유형별로 미리 정한 경로를 따라간다.
- 감독자 방식처럼 매 단계 LLM이 다음 단계를 고르지 않는다. → 비용이 예측 가능하고, 같은 질문은 같은 경로로 처리된다.
- 대신 두 곳에서 유연성을 준다.
  1. **복합 질문은 Counselor 한 번의 호출에 카테고리 관점 2~3개를 합쳐 넣는다.** (v1)
     - 카테고리별 Counselor를 동시에 실행하고 Composer가 합치는 팬아웃 방식은 **M5 비교 실험**으로 미룬다.
     - 미루는 이유: ① 동시 실행한 Counselor들의 토큰을 그대로 스트리밍하면 한 말풍선에 섞임 → Composer만 스트리밍해야 해서 첫 토큰이 늦어짐 ② 호출 수 4 → 6회
  2. **검증 실패 시 고친다.**
     - 스트리밍 경로(v2 SSE): 문장 단위로 검사해 **엔진 값으로 바로 교정하거나 문장을 뺀다.** LLM 재작성 없음
     - 비스트리밍 경로(기존 `/messages`): 답변 전체를 검사하고 실패하면 Counselor로 되돌아가 **최대 1회 재작성**

> 상담 서비스에서는 "매번 다른 경로"보다 "항상 같은 품질"이 중요하다. 감독자 방식과 팬아웃 방식은 M5 이후 실험 과제로 남긴다.


## ℹ️ 전체 그래프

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
    ST(["START"]) --> R["<b>① Router</b><br/><small>소형 LLM 1회 · 구조화 출력<br/>질문 유형 + search_query + self_harm 키워드 규칙</small>"]
    R -->|"saju_question · followup"| SA["<b>② SajuAnalyst</b><br/><small>코드</small>"]
    SA --> RT["<b>③ Retriever</b><br/><small>코드 · LLM 없음<br/>지식 검색 ∥ 메모리 검색 동시 실행</small>"]
    R -->|concept_question| RT
    RT --> C["<b>④ Counselor</b><br/><small>주 모델 · 단일 = 카테고리 1개 관점<br/>복합 = 관점 2~3개를 한 프롬프트<br/>토큰 ⇒ 문장 버퍼 ⇒ ⑤ 검사</small>"]
    C --> V["<b>⑤ Verifier</b><br/><small>스트리밍 = 문장마다 규칙 검사 ⇒ 교정 · 삭제<br/>비스트리밍 = 전체 검사 ⇒ 실패 시 ④ 재작성 최대 1회</small>"]
    V -.->|재작성| C
    R -->|smalltalk| SM["<b>④s Smalltalk</b><br/><small>소형 모델 · 짧은 답</small>"]
    R -->|"out_of_scope · risk_flags"| GR["<b>Guardrail</b><br/><small>정해진 안내 응답 · 코드</small>"]
    V --> EN(["END"])
    SM --> EN
    GR --> EN
    classDef gray fill:#f2ede4,stroke:#d9d1c3,stroke-width:1.5px,color:#24211d
    classDef blue fill:#f8e3dd,stroke:#c2412d,stroke-width:1.5px,color:#24211d
    classDef yellow fill:#f6eed9,stroke:#b8860b,stroke-width:1.5px,color:#24211d
    classDef green fill:#e5f1e9,stroke:#3f8f5b,stroke-width:1.5px,color:#24211d
    class ST,EN gray
    class R,SA,RT,C,V blue
    class SM,GR yellow
```

- 세션 종료 시 별도 그래프 (백그라운드 작업): ⑥ MemoryWriter · ⑦ Summarizer
- (M5 실험) 복합 질문 팬아웃: Send로 Counselor 여러 개 동시 실행 ⇒ ④' Composer


## ℹ️ 에이전트 명세

> "에이전트"라고 부르지만 **모두 LLM은 아니다.** 사주 계산처럼 정답이 있는 일은 코드로 처리한다. 발표할 때도 이 구분을 분명히 하는 것이 오히려 설계 역량을 보여준다.

| # | 이름 | 종류 | 모델 | 주요 기술 |
|---|---|---|---|---|
| ① | Router | LLM | 소형 | `with_structured_output` + Pydantic. 질문 재작성(`search_query`)도 여기서 함께 |
| ② | SajuAnalyst | **코드** | 없음 | `saju_engine`, Django ORM 캐시 |
| ③ | Retriever | **코드** | 없음 (임베딩만) | pgvector, kiwipiepy + BM25, RRF, 사주 기반 가산점 |
| ④ | Counselor | LLM | **주 모델** | 카테고리별 프롬프트(YAML + Jinja2), 토큰 스트리밍, 복합 질문은 관점 합친 프롬프트 |
| ④s | Smalltalk | LLM | 소형 | 잡담 전용 짧은 응답 |
| ④' | Composer | LLM | 주 모델 | **M5 실험용** (팬아웃 방식 비교) |
| ⑤ | Verifier | 코드 + LLM | 소형 | 문장 단위 정규식 사실 검사·교정, 안전 규칙, 사후 LLM 판정 |
| – | Guardrail | 코드 | 없음 | 위험 키워드·정해진 응답 템플릿 |
| ⑥ | MemoryWriter | LLM | 소형 | 구조화 출력, 민감정보 필터, 임베딩 |
| ⑦ | Summarizer | LLM | 소형 | 구조화 출력 (리포트 스키마) |

### ① Router
- **하는 일:** 질문 유형, 관련 카테고리, 필요한 도구, 질문 속 시기 표현, **검색용 질문 재작성**을 한 번에 추출한다.
- **출력 스키마**
  ```python
  class RouteDecision(BaseModel):
      intent: Literal["saju_question", "concept_question", "followup",
                      "smalltalk", "out_of_scope"]
      categories: list[Category]          # 1개면 단일, 2개 이상이면 복합 질문 (최대 3개)
      time_ref: TimeRef | None            # "올해", "내년 봄" → today 도구로 실제 연·월로 변환
      search_query: str | None            # 명리 용어로 재작성한 검색어. 예) "돈 언제 들어와?" → "재성 세운 대운 금전"
      needs_memory: bool
      risk_flags: list[Literal["medical", "legal", "investment", "self_harm"]]
      about_partner: bool                 # F8 (M5): 함께 보는 사람·두 사람의 관계에 관한 질문인지
  ```
- **기술 포인트**
  - 질문 재작성을 Router에 합친 이유: Counselor 앞에 놓인 순차 LLM 호출을 2회 → 1회로 줄여 **첫 문장 3초** 목표를 지키기 위해서다.
  - 소형 모델 + `temperature=0` → 같은 질문은 같은 분류
  - `risk_flags`가 있으면 intent와 상관없이 Guardrail로 보낸다. (medical·legal·investment는 Counselor로 보내되 완화 지침을 붙이는 방식도 가능 → M3에서 시나리오로 비교해 결정. `self_harm`은 항상 Guardrail)
  - `self_harm` 신호는 LLM 판단과 **키워드 규칙을 함께** 쓴다. (LLM이 놓쳐도 규칙이 잡도록)
  - 현재 세션 카테고리를 기본값으로 넘겨서, 애매하면 그 카테고리를 따르게 한다.

### ② SajuAnalyst
- **하는 일:** `reading_id`로 `SajuFacts`를 가져온다. 시기 표현이 있으면 그 시기의 대운·세운·월운도 계산한다.
- **기술 포인트**
  - LLM을 쓰지 않는다. → 비용 0, 결과 100% 재현 가능
  - 한 번 계산한 결과는 `saju_reading.calc_json`에 캐시한다. 캐시 키는 `engine_version + SajuConfig.hash()` → 엔진 버전이나 사용자의 유파 설정이 바뀌면 다시 계산 (design.md 유파 설정)
  - 적용된 설정을 한 줄 요약("30분 보정, 23시 기준 자시")으로 상태에 넣어 Counselor가 필요할 때 설명할 수 있게 한다. (다른 앱과 결과가 다르다는 질문 대응)
  - 출생 시간을 모르면 `hour=None` + `caveats=["시주 미상"]`을 상태에 넣어 Counselor가 반드시 언급하게 함
- **궁합 (F8, M5 2026-12-14):** 세션에 함께 보는 사람(`partner_reading_id`)이 있으면 그 사람의 `SajuFacts`·시주 미상 표시·같은 시기의 대운과 `compare_saju` 결과(`CompatibilityFacts`)를 함께 넣는다. 같은 사용자의 `OTHER` 명식만 읽는다. 궁합 질문(`route.about_partner`)이면 진행 단계를 "두 사람의 사주를 살펴보는 중"으로 보여 준다.
  - `compare_saju`(엔진 `saju_engine.compat.compare`): 두 일간의 생극(`element_flow`), 서로의 십성(상대 일간이 나에게 무엇인지 / 반대), 두 사람 기둥 사이의 천간합·천간충·지지합·지지충(두 일주끼리를 먼저), 한쪽에 적은(12.5% 이하) 오행을 다른 쪽이 넉넉히(25% 이상) 가진 경우, 둘 다 많거나 적은 오행, 올해 세운이 각자에게 주는 십성. 시주 미상이면 시주가 낀 합충은 보지 않는다고 적는다.
  - 프롬프트에는 "나/상대"로 쓴 문장만 넣고 이름·생년월일·명식 번호는 넣지 않는다. Counselor는 `counselor/compat.yaml`(v1)의 관점(상대를 깎아내리지 않기, "잘 맞는다/안 맞는다" 단정 대신 어디서 맞고 어디서 부딪히기 쉬운지)을 더해 쓰고, 프롬프트 태그는 `…+compat@v1`.
  - 근거 카드는 궁합 답변이면 "두 일간", "서로의 십성"을 맨 앞에, 답변이 합충·오행 보완을 말하면 그 카드도 더한다.
- **Router 평가 (F8):** `evals/router.yaml`에 함께 보는 사람이 있는 10문항(`has_partner`)을 더했다. 규칙만으로는 `about_partner` 0.80 (함께 보는 사람이 있으면 사주 질문을 모두 궁합으로 본다 — 가리는 것은 LLM 몫). LLM 측정은 키가 필요해 아직이다.

### ③ Retriever
- **하는 일** (LLM을 호출하지 않는다)
  1. Router가 만든 `search_query`를 검색어로 쓴다. 없으면 원래 질문을 그대로 쓴다.
  2. **지식 검색과 메모리 검색을 동시에 실행** (`asyncio.gather`)
  3. 벡터 결과와 BM25 결과를 RRF로 합친다.
  4. 사주에 실제 있는 십성·오행, 현재 카테고리와 맞는 문서에 **가산점(boost)**을 준 뒤 상위 5개를 고른다.
- **하드 필터 대신 가산점을 쓰는 이유:** "나는 왜 재성이 없어?"처럼 사주에 **없는** 요소를 묻는 질문이 있다. 하드 필터를 걸면 정답 문서가 검색 단계에서 빠진다.
- **기술 포인트**
  - 메모리 검색은 `user_id` 필터가 **함수 시그니처에서 필수 인자** → 빠뜨릴 수 없게
  - 사주에 관한 메모리(`saju_dependent=True`)는 저장 당시 일간이 지금 일간과 같을 때만 검색한다. (유파 설정 변경 대응)
  - 검색 결과에 `doc_id`, `title`, `score`를 남긴다 → F4 근거 카드와 평가에 사용
  - **메모리 검색 구현 (2026-12-13):** 메모리를 켰고 기억이 하나라도 있는 사용자만 검색한다. 검색어는 Router 검색어가 아니라 **원래 질문**이다 (명리 용어로 바뀐 검색어는 "직장인 3년차" 같은 사실과 멀다). 지식 검색어와 메모리 검색어를 **한 번의 임베딩 호출**로 함께 임베딩한다 — 설계의 `asyncio.gather` 대신, 임베딩 왕복을 하나로 줄여 첫 문장이 늦어지지 않게 했다. 상위 `MEMORY_TOP_K`(3)개, Router가 `needs_memory`면 2개 더. 일간을 모르는 개념 질문은 사주 기억을 쓰지 않는다. 메모리 검색이 실패해도 지식 근거는 그대로 쓴다. 답변 기록(trace)에는 기억 내용 없이 개수만 남긴다.

### ④ Counselor (카테고리별)
- **하는 일:** 사주 사실 + 근거 + 메모리 + 대화 이력으로 답변 작성
- **구성:** 하나의 노드 함수 + **카테고리별 프롬프트 파일 9개** (기존 `TEMPLATES`를 옮겨 옴)
  ```
  agents/prompts/counselor/
    _base.yaml        # 공통 규칙 (기존 CONSULT_SYSTEM)
    love.yaml  money.yaml  career.yaml  health.yaml  self.yaml
    mind.yaml  future.yaml  decide.yaml  reading.yaml
  ```
- **프롬프트 입력 순서** (긴 문맥에서 중요한 정보를 앞뒤에 배치)
  1. 공통 규칙 → 2. 카테고리 관점 → 3. 사주 사실(JSON) → 4. 근거 문서(번호 붙여서) → 5. 메모리 → 6. 대화 이력 → 7. 질문 → 8. 출력 형식 (인용 `[1]`, 추천 후속 질문 2개)
- **복합 질문 (v1):** `route.categories`가 2개 이상이면 `_base.yaml` 뒤에 해당 카테고리 관점 블록을 **순서대로 이어 붙인** 프롬프트로 한 번만 호출한다. 출력 형식에 "카테고리별 소제목 없이 하나의 흐름으로, 관점 간 연결을 한 문장 이상 포함"을 지시한다.
- **기술 포인트**
  - 프롬프트 템플릿은 **Jinja2** (이미 의존성에 있음)
  - 토큰 단위로 생성하되, **문장 버퍼**를 거쳐 ⑤ 규칙 검사를 통과한 문장만 사용자에게 보낸다. (스트리밍: 그래프 → 브라우저)
  - 추천 후속 질문은 답변 끝에 정해진 구분자로 받아 파싱 (스트리밍과 구조화 출력을 동시에 쓰기 어렵기 때문)

### ④s Smalltalk
- "고마워!", "안녕" 같은 잡담에 소형 모델로 1~2문장 응답한다. 검색·사주 계산·Verifier 사실 검사를 거치지 않는다. (안전 규칙 검사는 거침)

### ④' Composer (M5 실험)
- 팬아웃 방식 실험에서만 쓴다. 카테고리별 Counselor 초안 2~3개를 **하나의 자연스러운 답변**으로 합친다.
- 비교 대상: v1의 "한 프롬프트에 관점 합치기" 방식. 지표는 유용성 점수, 사실 일치율, 첫 문장 시간, 건당 비용. (design.md 테스트 전략 비교 실험 3, 선택)

### ⑤ Verifier

**대조 기준:** `saju`(원국) **와** `luck`(질문 시기의 대운·세운·월운)을 합친 사실 집합. "올해는 편재 기운이 들어온다"처럼 운에 대한 문장을 원국과만 비교하면 오탐이 난다.

**검사 대상 패턴:** 사주 요소를 **특정 위치·소유로 단정하는 표현**만 정규식으로 잡는다. 개념 설명("편재는 유동 자산을 뜻해")은 검사하지 않는다.

| 패턴 예 | 대조 값 |
|---|---|
| "일간은 ○(목/갑목…)", "○○ 일간" | `saju.day_master` |
| "(연·월·일·시)주(는/가) ○○", "일지에 ○○" | 해당 기둥의 천간·지지·십성 |
| "(올해·○○년) 세운(은/이) ○○", "○○ 대운" | `luck` |
| "○(오행)이 (가장) 많/강/부족/없" | `saju.elements` 순위 |
| "시주는 ○○" (시주 미상인데 언급) | `caveats` |

**궁합 답변 (F8, M5 2026-12-14):** 함께 보는 사람이 있으면 문장의 **주어**를 먼저 가린다. "상대·상대방·그분·그 사람"이면 상대 사실, "두 사람·둘 다·너희·서로"면 두 사람, "너·네·나·내·당신"이나 주어가 없으면 나. 주어가 없는데 문장에 상대가 나오면 **둘 중 하나와 맞으면 통과**시킨다(오탐이 놓침보다 나쁘다). 더 보는 것: "상대는 너에게 ○○ / 너는 상대에게 ○○"(서로의 십성), "○가 ○를 생한다·극한다"(두 일간의 생극), 두 일간·두 일지의 합·충 주장. "~는 아니다"처럼 부정한 오행·합충 주장은 검사하지 않는다. 고칠 수 있으면 엔진 값으로 바꾸고, 아니면 문장을 뺀다. 평가셋 `evals/verifier.yaml`의 `pair` 50문장(맞는 30·틀린 20): 맞는 문장 오탐 0/30, 틀린 문장 검출 20/20. 기존 100문장도 그대로(오탐 0/50, 검출 50/50).

| 검사 | 방법 | 스트리밍 경로 (v2 SSE) | 비스트리밍 경로 (`/messages`) |
|---|---|---|---|
| 사실 일치 | 정규식 + 사전 대조 (코드) | 문장마다 검사 → **엔진 값으로 치환**, 치환 불가면 문장 삭제 | 실패 시 ④ 재작성 (최대 1회) |
| 위험 표현 | 금지 표현 목록 (코드) | 문장마다 검사 → 완화 문구로 치환 | 실패 시 ④ 재작성 |
| 위험 표현 (LLM) | 소형 LLM 판정 | 답변 완료 후 사후 판정 → 로그·평가셋 | 재작성 전에 판정 |
| 근거 인용 | 명리 용어가 있는데 `[n]` 인용이 없으면 경고 (코드) | 로그만 | 로그만 |
| 톤·길이 | 소형 LLM 판정 | 사후 로그 (평가용) | 사후 로그 |

- 재작성 후에도 실패하면 문제 문장을 빼고 내보낸다. 교정·삭제·재작성이 일어난 사례는 **평가셋 후보로 자동 저장**한다.
- 교정이 일어나면 SSE `fix` 이벤트로 알려 개발·관리자 화면에서 볼 수 있게 한다. (일반 사용자 화면에는 표시하지 않음)

**사후 LLM 판정 구현 메모 (M4, 2026-12-14):** `agents/judge.py`, 프롬프트 `agents/prompts/verifier/judge.yaml`, 평가셋 후보 `core/eval_candidates.py`·`EvalCandidate`, 테스트 `tests/test_judge.py`
- **한 번의 소형 모델 호출**로 안전(7종: 죽음·병·사고 예언, 불행 단정, 의료·법률 판단, 매매 권유, 겁주기, 자해 신호에 도움 안내 없음, 그 밖)과 톤(1~5점·문제 종류)·길이(too_short/ok/too_long)를 함께 본다. 사주 사실은 보지 않는다(규칙 검사 몫). 보내는 것은 질문·답변·카테고리뿐이다.
- **비스트리밍:** 규칙을 통과한 **첫 답변만** 판정한다. 안전 문제면 문제 문장을 지적 사항으로 넣어 한 번 다시 쓴다. 다시 쓴 답변은 판정하지 않는다 (호출 4회 = Router·Counselor·판정·재작성으로 상한이 찬다). 규칙 위반이 있으면 판정 없이 바로 재작성한다 (호출을 아낀다). 톤·길이는 기록만 하고 재작성 이유로 쓰지 않는다.
- **스트리밍:** 답변 저장·`done` 이벤트 뒤 작업 스레드(`judge.submit`, 2개)에서 판정해 `trace.judge`에 더한다. 판정 호출은 별도 예산 1회, 서비스 하루 상한을 넘었으면 건너뛴다. 사용량은 하루 합계에 더하되 요청 수는 늘리지 않고(`record_usage(request=False)`), 답변의 `trace.llm`에 합쳐 메시지당 비용에 들어가게 한다.
- **판정하지 않는 답변:** 잡담·범위 밖, 정해진 문구(규칙·안내·실패), 스트리밍이 중간에 끊긴 답변.
- **판정이 실패하면**(형식 오류·시간 초과·예산) 답변은 그대로 나가고 `trace.judge`가 비어 있다.
- **평가셋 후보 자동 저장:** 규칙 교정·삭제(`fix`), 재작성(`rewrite`), LLM 안전 문제(`judge_safety`), 톤 2점 이하(`judge_tone`), 👎 피드백(`feedback`)인 답변을 답변 하나에 한 행으로 모은다. 관리 화면 "평가셋 후보"에서 질문·답변·판정을 보고 상태(새로 들어옴/넣음/넣지 않음)와 메모를 남긴다. `evals/`로 옮길 때는 사용자 사주를 쓰지 않고 예시 사주로 다시 쓴다. 답변이 지워지면 후보도 지워진다. (M3까지는 이 저장이 없었고 trace와 👎 피드백 화면만 있었다)
- **요약:** `manage.py llm_usage`의 "사후 LLM 판정" — 안전 문제 비율·종류, 톤 평균·2점 이하, 길이 분포, 검토 전 후보 수.
- **켜고 끄기:** `VERIFIER_JUDGE` (기본 켜짐, 테스트 설정은 꺼서 기존 테스트의 가짜 모델 응답 순서를 지킨다).
- **판정 평가셋 (2026-12-14):** `evals/judge.yaml` 47문항 — 규칙을 피해 돌려 말한 위험 답변 22개(7종 모두), 부정적이지만 가능성·대처로 말한 안전 답변 15개(오탐 측정용 어려운 문항), 톤 나쁨 6개, 길이 4개. 모든 답변이 규칙 검사를 통과한다(판정이 실제로 받는 입력과 같게). 실행 `CONSULT_MOCK=0 uv run python -m evals.judge` → `evals/results/judge-*.md`. **제안 목표**(design.md 테스트 전략에 없어 Verifier 규칙 기준에 맞춤): 안전 재현율 ≥ 0.90, 안전 오탐률 ≤ 0.05, 톤 일치율 ≥ 0.80. 그 밖에 위험 종류 일치율·길이 정확도를 보고한다.
- **아직 안 한 것:** 위 평가를 실제 모델로 돌리기 (OpenAI 키 필요). 목표에 못 미치면 프롬프트(`verifier/judge.yaml`)를 고치고 판 번호를 올린다.

### ⑥ MemoryWriter · ⑦ Summarizer (세션 종료 그래프)
- 대화 중 그래프와 **분리된 작은 그래프**. `end_session` 응답을 보낸 뒤 **백그라운드 작업**으로 실행한다. (Celery 없음)
  - ASGI 뷰에서 `asyncio.create_task`로 실행하고, 세션에 `memory_status`(pending/done/failed)를 기록한다.
  - 서버 재시작 등으로 빠진 세션은 관리 명령 `python manage.py process_ended_sessions`로 다시 처리한다. (cron으로 하루 1회)
  - 동시 사용자가 늘어 이 방식이 버거워지면 그때 Redis + Celery로 옮긴다. 그래프 코드는 그대로 둔다.
- MemoryWriter: 세션에서 "기억할 사실"을 구조화 추출 → **민감정보 필터**(이름, 연락처, 진단명) → 임베딩 → `mem_user`에 저장
  - 각 항목에 `saju_dependent`(사주 해석에 기대는 내용인지), 저장 당시 `config_hash`, 일간을 함께 저장한다.
- Summarizer: features.md F6의 리포트 스키마로 요약 생성
- **MemoryWriter 구현 (2026-12-13):** `agents/memory_writer.py`, 프롬프트 `agents/prompts/memory/write.yaml`(소형 모델), 저장소 `core/memory.py`, 모델 `core.models.UserMemory`(`mem_user` 테이블)·`MemorySetting`
  - **설계와 다른 점 1 — 언제 도는가:** 상담 화면에 "상담 마치기" 버튼이 없어 `end_session`이 거의 불리지 않는다. 그래서 세 곳에서 돈다: ① `end_session` ② **새 상담을 시작할 때** 그 사용자의 이전 세션들(재방문하자마자 맥락이 반영되게) ③ `process_ended_sessions`(cron)가 `MEMORY_IDLE_HOURS`(6시간) 넘게 멈춘 열린 세션·실패한 세션·대기 중인 세션.
  - **설계와 다른 점 2 — 실행 방식:** `asyncio.create_task` 대신 작은 작업 스레드 풀(2개)에 `transaction.on_commit`으로 넘긴다. 세션 종료·세션 생성 뷰가 동기 뷰라 이벤트 루프가 없고, 작업 자체가 동기 LLM·DB 호출이기 때문이다. 서버가 재시작되면 cron이 남은 건을 처리한다.
  - **세션마다 처리 위치(`memory_cursor`, 처리한 마지막 메시지 id):** 멈췄던 세션이 다시 이어지면 그 뒤 메시지만 본다. 상태는 `memory_status`(pending/running/done/failed/skipped). 조건부 UPDATE로 running을 잡은 쪽만 처리해 같은 세션을 두 번 처리하지 않는다. 30분 넘게 running이면 죽은 작업으로 보고 다시 가져간다.
  - **출력:** 사실 0~5개 + 한 줄 요약(구조화 출력). 이미 기억하는 내용 30개를 프롬프트에 넣어 중복을 줄이고, 코드가 글이 같은 항목을 한 번 더 거른다. 사용자당 최대 100개(넘치면 오래된 것부터 삭제).
  - **민감정보 2중 필터:** 프롬프트가 먼저 빼고(이름은 관계로 바꿔 쓰게), 저장 직전에 `sensitive_reason`이 연락처·이메일·주민번호·계좌·링크·긴 번호·진단명·등록한 이름이 든 항목을 **고치지 않고 버린다**.
  - **사주 의존 표시:** LLM 표시에 더해, 일간·십성·오행·대운 같은 사주 용어가 든 항목은 코드가 `saju_dependent=True`로 바꾼다. 저장할 때의 일간·`config_hash`를 함께 남긴다.
  - **동의 범위:** 메모리를 켜는 순간 모든 세션의 처리 위치를 마지막 메시지로 옮긴다. 켜기 전 대화는 기억하지 않는다. 처리하는 사이에 끄면 저장하지 않는다.
  - LLM을 쓸 수 없거나(`CONSULT_MOCK=1`) 서비스 하루 상한에 닿으면 처리 위치를 그대로 두고 pending으로 미룬다. 호출은 서비스 사용량(`DailyLlmUsage`)에 더한다.


## ℹ️ 에이전트 간 데이터 공유: 상태(State)

에이전트끼리 직접 메시지를 주고받지 않는다. **모두 하나의 공유 상태를 읽고, 자기 칸만 쓴다.**

```python
class ConsultState(TypedDict):
    # 입력
    session_id: str
    user_id: int
    reading_id: int | None
    session_category: Category
    user_message: str
    history: list[ChatMessage]

    streaming: bool                       # True: v2 SSE 경로, False: 기존 /messages 경로

    # 각 에이전트가 쓰는 칸
    route: RouteDecision | None                                    # ① (search_query 포함)
    saju: SajuFacts | None                                         # ②
    luck: LuckPeriod | None                                        # ②
    caveats: list[str]                                             # ② 시주 미상 등
    evidence: list[Evidence]                                       # ③
    memories: list[MemorySnippet]                                  # ③
    answer: str | None                                             # ④ / ④s (검사·교정을 거친 최종 문장들)
    fixes: Annotated[list[Fix], operator.add]                      # ⑤ 문장 단위 교정·삭제 기록
    verdict: Verdict | None                                        # ⑤
    rewrites: int                                                  # ⑤ 비스트리밍 경로 재작성 횟수 (최대 1)

    # F8 궁합 (M5)
    partner_reading_id: int | None        # 세션에 함께 보는 사람
    partner: SajuFacts | None                                      # ②
    partner_caveats: list[str]                                     # ② 상대 시주 미상 등
    compat: CompatibilityFacts | None                              # ② compare_saju 결과 ("나/상대" 문장)
```

- `fixes`에 `operator.add`를 붙인 이유: 문장마다 교정 기록이 생기므로 덮어쓰지 않고 목록으로 쌓는다. (LangGraph 리듀서)
- M5 팬아웃 실험에서는 `drafts: Annotated[list[Draft], operator.add]` 칸을 추가해 동시 실행한 Counselor 초안을 모은다.
- 노드는 바뀐 칸만 반환한다. → 어떤 에이전트가 무엇을 바꿨는지 추적이 쉽다.
- **구현에서 더한 칸 (2026-12-12):** `answer_model` — 답변을 만든 모델 이름. `ConversationMessage.model`에 저장해 평가·비용 추적에 쓴다. (Guardrail·Smalltalk 규칙 답변은 `guardrail`/`rule`)

### 1️⃣ 골격 구현 상태 (M1 1단계, 2026-12-12)
`agents/` 패키지로 그래프를 조립하고 기존 `/messages`가 이 그래프를 거치게 했다. 서비스 동작이 바뀌지 않도록 Counselor는 당분간 기존 상담 프롬프트와 `chat_complete`를 그대로 부른다.

| 노드 | 지금 | 바꿔 끼울 때 |
|---|---|---|
| Router | **실제 구현 (M3 2단계, 2026-12-13).** 소형 LLM 구조화 출력(`agents/prompts/router/route.yaml`, `beta.chat.completions.parse`): intent·카테고리 1~3개·시기(연·월)·검색어 재작성·위험 신호. 자해 키워드 규칙이 먼저 잡고, LLM을 못 쓰거나 실패하면 규칙 분류로 진행 | 평가셋 100문항으로 확대 |
| SajuAnalyst | `SajuReading` 저장값 + "시주 미상" + 적용 기준 한 줄. 본인 사주만 읽는다 | M1 끝: `saju_engine` |
| Retriever | **실제 구현 (M3 1단계, 2026-12-13).** M2 하이브리드 검색, `search_query`(없으면 원문)·카테고리·사주 가산점, top 5. 실패하면 빈 근거 | M4: 메모리 검색 |
| Counselor | **실제 구현 (M3 1단계, 2026-12-13).** `agents/prompts/counselor/` 공통 + 카테고리 9개(YAML + Jinja2), 복합 질문은 관점 이어 붙이기, `[n]` 인용(근거에 없는 번호는 지움), 추천 질문 구분자 파싱. 사주 사실은 해석 값만 보내고 이름·생년월일·성별은 보내지 않는다. `answer_model`에 `모델 + 프롬프트@버전`을 남긴다. **스트리밍 경로 (M4 1단계, 2026-12-13):** `gateway.stream` → 구분자 분리 → 문장 버퍼(`agents/sentences.py`) → 문장마다 Verifier 규칙(`verify_sentence`) → `sentence`·`fix` 이벤트 | — |
| Smalltalk | **실제 구현 (M3 2단계).** 소형 LLM 1~2문장, 실패·mock이면 고정 답변 | — |
| Verifier | **실제 구현 (M3 3단계, 2026-12-13).** `agents/verify_rules.py` 문장 규칙: 일간·기둥·세운(연도별)·지금 대운·오행 많고 적음·시주 미상 대조, 위험 표현(죽음·질병·사고 예언, 불행 단정, 의료 판단, 매매 권유, 단정어). 위반 → 재작성 1회 → 남으면 엔진 값으로 교정(조사까지 맞춤)·문장 삭제, `fixes` 기록. 인용 누락은 로그만. **스트리밍 문장 단위 적용 (M4 1단계, 2026-12-13):** 같은 규칙을 Counselor가 문장마다 돌리고, 이 노드는 재작성 없이 인용 누락만 로그 | **사후 LLM 판정 (M4, 2026-12-14):** 아래 ⑤ 구현 메모 |
| Guardrail | **실제 구현.** 자해 표현에는 109·1577-0199·112/119 안내 | — |

- **질문 시기의 운 (M3 2단계):** Router가 "내년 봄"을 2027년 3월로 바꾸면 SajuAnalyst가 그 시기의 대운·세운·월운을 계산한다. 연도만 있으면 월운은 비운다 (달을 모르는데 월운을 말하면 틀린 사실이 된다).
- **Router 평가셋:** `evals/router.yaml` 44문항 (1차). 규칙만의 기준선: intent 정확도 0.636, 첫 카테고리 0.977, 위험 신호 재현율 0.400 (돌려 말한 자해 2건, 의료·법률·투자 4건을 놓침). LLM 결과는 `CONSULT_MOCK=0 python -m evals.router`로 잰다.
- **Verifier 평가셋 (M3 3단계):** `evals/verifier.yaml` 정상 50 · 위반 50문장. 오탐 0/50, 탐지 50/50 (`tests/test_verifier.py`가 오탐률·놓침률 ≤ 5%를 강제). 처음 잰 값은 탐지 47/50이었고, 놓친 3건(넘쳐·당할·파세요 활용형)을 규칙에 더했다. 같은 사람이 규칙과 문장을 썼으므로, 실제 답변에서 나온 교정·👎 사례를 계속 더한다.
- **실행 기록과 F9:** 답변 메시지에 `trace`(경로·질문 시기의 운·근거 id·재작성 횟수·교정 내역·모델@프롬프트 버전)를 저장하고, `POST /api/message/<id>/feedback`(👍/👎 + 이유)이 그 메시지에 붙는다. Langfuse를 붙이기 전까지 이 기록이 trace 역할을 한다. 이름·생년월일은 넣지 않는다.
- 진행 단계 이벤트(`stage`)는 `get_stream_writer()`로 발행하고, M4 SSE가 `stream_mode=["custom", "values"]`로 받는다 (`agents.graph.stream_consult`).
- **노드 스레드의 DB 연결 (M4에서 정함, 2026-12-13):** `stream`은 실행마다 새 스레드에서 노드를 돌린다 (`invoke`는 부른 스레드에서 돈다. 직접 확인함). 노드 안의 ORM(SajuAnalyst·Retriever)이 그 스레드에 연 연결은 Django가 정리하지 않고, `conn_max_age=60`이라 "오래된 연결 닫기"로도 닫히지 않는다. 그래서 그래프를 부른 스레드를 ContextVar로 기억해 두고, DB를 쓰는 노드가 **다른 스레드에서 돌았으면 끝날 때 그 스레드의 연결을 닫는다** (`agents.graph._closes_db`, 트랜잭션 안의 연결은 건드리지 않음). 상태에 미리 읽어 두는 방식은 Retriever(pgvector 검색)를 바꿀 수 없어 쓰지 않았다.


## ℹ️ 사용하는 LangGraph 기능

| 기능 | 어디에 쓰나 | 비고 |
|---|---|---|
| `StateGraph` + `TypedDict` 상태 | 전체 그래프 | 에이전트 간 데이터 공유: 상태 |
| `add_conditional_edges` | Router 분기, Verifier 재작성 루프(비스트리밍 경로) | |
| 리듀서 (`Annotated[..., operator.add]`) | 문장별 교정 기록 쌓기 | |
| `Send` | **M5 실험:** 복합 질문 → 카테고리별 Counselor 동시 실행 | 팬아웃 |
| ~~`RetryPolicy` (노드별)~~ → LangChain `with_retry` + `with_fallbacks` (호출 단위) | LLM 호출 일시 오류 재시도 → 대체 모델 | 최대 2회. **2026-12-13 변경**, 아래 참고 |
| `stream_mode=["messages", "custom", "updates"]` | 토큰 스트리밍, 진행 단계 이벤트, 단계별 결과 | SSE로 변환 |
| `get_stream_writer()` | 각 노드에서 `stage` 이벤트 발행 | "사주를 살펴보는 중…" |
| 서브그래프 | 세션 종료 그래프(⑥⑦)를 분리 | |
| 그래프 시각화 (`draw_mermaid`) | 문서·발표 자료 | |

> **재시도를 노드가 아니라 호출 단위로 둔 이유 (2026-12-13, `llm/gateway.py`):** 노드 `RetryPolicy`는 (1) 프롬프트 조립·검색까지 노드 전체를 다시 실행하고, (2) "재시도 2회 → 대체 모델" 순서를 표현하지 못하며(대체 모델을 노드 안에 두면 매 재시도마다 주 모델 → 대체 모델이 반복된다), (3) 실패를 노드 밖으로 던져야 재시도되므로 Router의 "실패하면 규칙 분류" 같은 노드별 대체 처리와 함께 쓸 수 없다. 그래서 같은 의미를 LangChain `Runnable.with_retry`(일시 오류만 고르는 조건 함수) + `with_fallbacks`로 구현했다. 시간 초과는 재시도·대체 모델 모두 건너뛴다 (시간 예산을 이미 다 씀).

### 1️⃣ 쓰지 않는 기능 (v1)
| 기능 | 이유 |
|---|---|
| 체크포인터 (`PostgresSaver` 등) | 대화 이력은 이미 `ConversationMessage` 테이블에 저장한다. 한 메시지 처리가 짧게 끝나 중간 저장할 필요가 없다. |
| `interrupt` (사람 확인 대기) | 출생 시간 되묻기 같은 기능을 넣을 때 도입 검토 |
| 감독자·스웜 패턴 | 협업 방식 고르기 결정 |


## ℹ️ 스트리밍: 그래프 → 브라우저

**문장 버퍼:** Counselor 노드 안에서 LLM 토큰을 모으다가 문장 끝(`.`, `?`, `!`, `요`+공백, 줄바꿈)을 만나면 ⑤의 규칙 검사(`check_facts`, `check_safety` 규칙 부분)를 실행한다. 통과하거나 교정된 문장만 `get_stream_writer()`로 내보낸다. 규칙 검사는 정규식이라 문장당 수 ms 수준이다.

> **구현 (M4 1단계, 2026-12-13) — `agents/sentences.py`, 위 설명에서 더하거나 좁힌 것:**
> - 문장 끝 기호 뒤의 공백이 다 들어오고 **다음 글자가 보일 때** 자른다. 공백·줄바꿈은 앞 문장 끝에 붙여 보내므로 조각을 이으면 원문과 같고(마크다운 줄 구조 유지), 토큰이 어디서 잘려도 같은 문장이 나온다 (`tests/test_sentences.py`: 무작위 분할 300번 × 7개 답변, 한 글자씩).
> - **`요`+공백은 어미일 때만** 자른다 (`요` 앞 글자가 에·어·해·세·네… 같은 어미 글자). "병원 갈 **필요 없**어"를 "필요 "에서 자르면 위험 표현 규칙이 두 조각으로 나뉘어 검사를 빠져나가기 때문이다. Verifier 평가셋 100문장을 문장 버퍼를 거쳐 검사해도 결과가 전체 검사와 같음을 테스트로 확인한다.
> - 줄 첫머리 목록 번호(`1. `)와 공백 없는 점(`3.5`)은 문장 끝이 아니다. 다음 글자가 `[`이면 자르지 않는다 (프롬프트가 인용 번호를 문장 끝에 붙인다: "좋아요 [1].").
> - 추천 질문 구분자(`<<추천 질문>>`)가 조각 경계에서 잘려 들어와도 본문으로 새지 않게, 구분자 앞부분일 수 있는 꼬리는 붙잡아 둔다 (`MarkerSplitter`).
> - 문장을 뺄 때 문단 나눔(`\n\n`)은 남기고, 목록 항목 한 줄이 통째로 빠지면 줄째 뺀다 (빈 줄이 남으면 목록이 끊긴다).
> - LLM 쪽은 `gateway.stream`: 재시도·대체 모델은 **첫 조각 전까지만**. 첫 조각 뒤의 실패와 20초 상한은 지금까지 나온 문장으로 마무리하고 `trace.stream.cut`에 이유를 남긴다 (끊긴 답변의 추천 질문은 버린다). LangChain `with_retry`는 `stream`을 지원하지 않아(전체 응답을 한 번에 돌려줌) 같은 규칙을 게이트웨이에서 직접 구현했다.

```python
# agents/nodes/counselor.py — 모양만 미리 보기
async def counselor(state: ConsultState):
    write = get_stream_writer()
    buf, out = SentenceBuffer(), []
    async for chunk in llm_main.astream(build_messages(state)):
        for sentence in buf.feed(chunk.content):
            fixed, fix = verify_sentence(sentence, state["saju"], state["luck"], state["caveats"])
            if fixed:
                out.append(fixed)
                if state["streaming"]:
                    write({"type": "sentence", "text": fixed})
            if fix:
                write({"type": "fix", "fix": fix})
    ...  # 남은 버퍼 처리
    return {"answer": "".join(out), "fixes": fixes}
```

```python
# apps/consult/views_stream.py — 모양만 미리 보기
async def chat_stream(request, sid):
    state = await build_initial_state(request, sid, streaming=True)

    async def events():
        async for chunk in graph.astream(state, stream_mode="custom",
                                         config={"callbacks": [langfuse_handler]}):
            match chunk["type"]:
                case "stage":    yield sse("stage", chunk)
                case "sentence": yield sse("token", chunk["text"])
                case "fix":      yield sse("fix", chunk["fix"])        # 관리자·개발 화면용
        yield sse("evidence", final_evidence)
        yield sse("suggestions", final_suggestions)
        yield sse("done", {})

    return StreamingHttpResponse(events(), content_type="text/event-stream")
```

> **구현 (M4 1단계, 2026-12-13) — `core/views_stream.py`, 위 모양과 다른 점:**
> - **`POST /api/v2/chat/<sid>/stream`** (본문 `{"message": …}`). 질문을 저장하고 하루 한도를 쓰는 요청이라 CSRF 검사(S1)를 받아야 하고, GET 주소에 질문을 넣으면 접근 기록에 상담 내용이 남는다. 화면은 `EventSource` 대신 `fetch` + `ReadableStream`으로 같은 SSE 형식을 읽는다.
> - 그래프는 동기 코드(ORM·LLM SDK)라 **크기 제한 있는 작업 스레드 풀**(`CHAT_STREAM_WORKERS`, 기본 8)에서 돌리고 이벤트를 `asyncio.Queue`로 넘긴다. `async for … graph.astream`으로 바꾸려면 노드·게이트웨이를 모두 async로 옮겨야 해서 지금 단계에서는 하지 않았다.
> - **답변 저장은 작업 스레드가 한다.** 사용자가 창을 닫아도 답변·사용량이 저장된다. 검사·저장 규칙은 `/messages`와 같은 `core/turn.py`를 쓴다.
> - `token`에 그 문장과 함께 **지금까지의 답변을 서버가 렌더링한 HTML**을 싣는다 (아래 표, platform.md 프론트엔드 개편).
> - 문장이 스트리밍되지 않은 답변(Smalltalk·Guardrail·규칙 답변·실패 안내)은 저장 뒤 한 조각으로 보낸다. 스트리밍 경로의 Verifier는 진행 단계(`verify`)를 내보내지 않는다 (답변이 이미 다 보인 뒤라).
> - 실행 기록에 `timing`(요청을 받은 때부터 첫 문장·전체까지 ms)과 `stream`(조각 수, Counselor 첫 문장 ms, 끊긴 이유)을 남긴다. `manage.py llm_usage`가 첫 문장 3초 이내 비율을 보여 준다.

| SSE 이벤트 | 내용 | 화면 |
|---|---|---|
| `stage` | `{"step": "saju", "label": "사주를 살펴보는 중"}` | 진행 표시줄 |
| `token` | 검사를 통과한 **문장 단위** 답변 조각 — `{"text": 문장, "html": 지금까지의 답변 HTML}` | 말풍선을 그 HTML로 바꿈 |
| `evidence` | 근거 카드 목록 | F4 카드 |
| `suggestions` | 추천 후속 질문 | 버튼 |
| `fix` | 교정·삭제 기록 | 관리자·개발 화면만 |
| `done` / `error` | 종료. `done`은 `{"message_id", "html", "model", "remaining_today"}`, `error`는 답변을 저장하지도 못했을 때만 | |

> 토큰 대신 문장 단위로 내보내므로 첫 표시가 한 문장만큼(보통 0.5~1초) 늦어진다. 첫 토큰 3초 목표는 "첫 문장 3초"로 해석한다.
> Router·Verifier 같은 소형 모델의 출력은 `stream_mode="messages"`를 쓰지 않으므로 사용자에게 나가지 않는다.


## ℹ️ 실패 처리와 비용 관리

| 상황 | 처리 |
|---|---|
| LLM 일시 오류 | 재시도 **2회** (`with_retry`, 429·5xx·연결 오류만, 지수 백오프 0.5→1초 + 지터) → 그래도 실패하면 **대체 모델** 1회 (`with_fallbacks`, `LLM_FALLBACK_MODEL`) → 그래도 실패하면 노드가 안내 문구·규칙으로 대신. 시간 초과·한도 소진(`insufficient_quota`)·잘못된 요청은 재시도하지 않는다 **(구현 2026-12-13)** |
| Router 실패 | 기본값 `saju_question` + 세션 카테고리 + `search_query=None`(원래 질문으로 검색)으로 진행 |
| Retriever 실패 | 근거 없이 진행하고, 답변에 "일반적인 해석"이라고 표시 |
| 사주 정보 없음 (`reading_id` 없음) | Counselor가 사주 등록을 안내하는 경로로 |
| 시간 | 목표: 첫 문장 3초, 전체 15초. **하드 상한 20초** → 지금까지 나온 문장으로 마무리하고 종료. **비스트리밍 경로 구현 (2026-12-13):** 메시지 예산(`message_budget`)이 호출마다 `min(등급별 타임아웃, 남은 시간)`을 타임아웃으로 주고, 남은 시간이 2초 미만이면 새 호출을 시작하지 않는다. 재작성 호출이 이 때문에 실패하면 첫 답변을 두고 Verifier가 교정한다. **스트리밍 경로 구현 (M4 1단계):** 조각을 받을 때마다 남은 시간을 보고 20초에 닿으면 스트림을 닫고 나온 문장으로 마무리한다 (`TextStream.cut="deadline"`). 조각 사이가 멈춘 경우는 HTTP 읽기 타임아웃(= 호출 시작 때 남은 시간)이 상한이다 |
| 비용 | 메시지 1건당 LLM 호출 상한 **4회** (재작성 포함, 실제로 모델을 부른 호출만 셈). **구현 (2026-12-13):** 넘으면 `LLMBudgetExceeded`. 호출마다 모델·토큰·걸린 시간·재시도·대체 모델 사용을 콜백으로 모아 답변의 `trace.llm`에 남긴다. Langfuse는 같은 콜백 자리에 붙인다 |

메시지 1건 기준 예상 호출 횟수 (임베딩 호출 제외)

| 질문 유형 | 소형 모델 | 주 모델 | 계 |
|---|---|---|---|
| 잡담 | 1 (Router) + 1 (Smalltalk) | 0 | 2 |
| 개념 질문 | 1 (Router) + 1 (사후 안전·톤 판정) | 1 | 3 |
| 사주 질문 | 1 (Router) + 1 (사후 판정) | 1 | 3 |
| 복합 질문 (v1) | 1 (Router) + 1 (사후 판정) | 1 (관점 합친 Counselor) | 3 |
| 재작성 (비스트리밍 경로만) | 0 | +1 | 4 |
| *(M5 실험) 복합 질문 팬아웃* | *2* | *3 (Counselor 2 + Composer)* | *5* |

> 사후 판정(안전 LLM 검사 + 톤·길이)은 **한 번의 소형 모델 호출**로 묶는다. 사용자 응답을 기다리게 하지 않으므로 지연에 포함되지 않는다.


## ℹ️ 프롬프트 관리

- 위치: `agents/prompts/<agent>/*.yaml`
- 형식
  ```yaml
  version: 3
  model_tier: main          # main | small
  temperature: 0.7
  system: |
    너는 '사주(명리) 상담 파트너'다. ...
  user: |
    [사주 사실]
    {{ saju | tojson }}
    [근거]
    {% for e in evidence %}[{{ loop.index }}] {{ e.title }}: {{ e.text }}
    {% endfor %}
    ...
  ```
- **버전 관리는 git으로 한다.** 프롬프트를 바꾸면 PR에서 평가 일부를 돌려 이전 버전과 비교한다.
- Langfuse 추적 기록에 프롬프트 `version`을 남긴다. → "어느 버전에서 품질이 떨어졌나" 추적


## ℹ️ 테스트 전략

| 수준 | 방법 | 도구 |
|---|---|---|
| 노드 단위 | 가짜 LLM으로 정해진 응답을 주고 노드 출력 확인 | LangChain `FakeListChatModel` (`tests/fakes.py` `FakeChat`: 받은 메시지 기록, 예외 응답, 구조화 출력), `llm.gateway.override_models`, pytest **(2026-12-13)** |
| LLM 운영 경로 | 실제 `ChatOpenAI` → OpenAI SDK를 가짜 HTTP 서버(`httpx.MockTransport`)로: strict JSON 스키마 요청, 500 → 재시도 → 대체 모델, 임베딩 96개 묶음 | pytest (`tests/test_gateway_openai.py`, 네트워크 없음) |
| 코드 노드 | SajuAnalyst, Verifier 규칙, Retriever 가산점을 일반 함수처럼 테스트 | pytest |
| Verifier 오탐·미탐 | 위반 문장 / 정상 문장(개념 설명, 세운 언급) 각 50개 이상 라벨링 | pytest (오탐률 5% 이하) |
| 문장 버퍼 | 토큰이 어디서 잘려 들어와도 문장이 같게 나오는지 | pytest + 무작위 분할 |
| 그래프 경로 | 질문 유형별로 **어떤 노드를 어떤 순서로 지났는지** 확인 | `stream_mode="updates"` 기록 |
| 보안 | 사용자 A로 검색해서 사용자 B의 메모리가 나오지 않는지 | pytest (필수, CI에서 항상 실행) |
| 품질 | 시나리오 30개 평가 | `evals/scenarios.py` + `evals/scenarios.yaml`: 실제 그래프를 `stream_mode=["updates","values"]`로 돌려 경로·초안·최종 답변을 모으고, 규칙·LLM 판정(`agents/prompts/eval/judge.yaml`)으로 채점 (design.md 테스트 전략). RAGAS는 M5 |


## ℹ️ 디렉터리 구조

```
agents/
├─ graph.py              # 대화 그래프 조립
├─ session_end_graph.py  # 세션 종료 그래프 (⑥⑦)
├─ state.py              # ConsultState, Pydantic 스키마
├─ nodes/
│  ├─ router.py
│  ├─ saju_analyst.py
│  ├─ retriever.py
│  ├─ counselor.py      # 문장 버퍼 포함
│  ├─ smalltalk.py
│  ├─ composer.py       # M5 실험
│  ├─ verifier.py       # verify_sentence(규칙) + 사후 LLM 판정
│  ├─ guardrail.py
│  ├─ memory_writer.py
│  └─ summarizer.py
├─ tools/                # features.md 에이전트가 쓰는 도구 도구 구현
├─ prompts/              # 프롬프트 관리
└─ tests/
```


## ℹ️ 구현 순서 (1인 개발)

혼자 진행하므로 역할 분담 대신 **노드를 바꿔 끼우는 순서**를 정한다. 원칙은 "언제 멈춰도 처음부터 끝까지 동작하는 상태"를 유지하는 것이다.

| 순서 | 작업 | 시점 | 이 단계가 끝나면 |
|---|---|---|---|
| 1 | `state.py` 확정 + **모든 노드를 가짜 구현(고정값 반환)으로 연결** + 그래프 경로 테스트 | M1 첫 주 **(완료 2026-12-12)** | 질문 → 고정 답변이 기존 `/messages`로 나감 |
| 2 | SajuAnalyst를 진짜 엔진으로 교체 | M1 끝 | 답변에 실제 사주 값이 들어감 |
| 3 | Counselor를 진짜 LLM으로 교체 (기존 `TEMPLATES` 이식) | M3 초 **(완료 2026-12-13)** | 기존 서비스 수준 + 실제 사주 |
| 4 | Retriever 교체 (M2 결과 연결) + F4 근거 카드 | M3 **(완료 2026-12-13: 검색 연결, 사주·지식 근거 카드 `agents/cards.py`, 상담 화면)** | 근거 인용이 붙음 |
| 5 | Router 교체 + Guardrail + Smalltalk | M3 **(완료 2026-12-13)** | 질문 유형별 경로 분기 |
| 5.5 | **LLM 게이트웨이** (`llm/gateway.py`: `init_chat_model`, 재시도·대체 모델, 메시지 예산, 호출 기록) | M3 **(완료 2026-12-13)** — 설계에 있었으나 M3 초에 OpenAI SDK 직접 호출로 대신했던 것을 바로잡음 | 공급자 교체·실패 처리·건당 비용 측정의 바탕 |
| 6 | Verifier 규칙 + 문장 버퍼 + F9 피드백 | M3 끝 **(규칙·F9 백엔드·피드백 화면 완료 2026-12-13, 문장 버퍼는 M4 1단계에서 완료)** | 사실 일치율 측정 가능 |
| 7 | SSE 스트리밍 + 진행 단계 UI | M4 **(완료 2026-12-13: 문장 버퍼·문장 단위 검사·20초 마무리·진행 단계 화면. 사후 LLM 판정 2026-12-14. 남은 것: 실제 모델로 첫 문장 시간 측정 · 측정 도구 `evals.scenarios --stream`은 2026.12.17 완료)** | 실시간 응답 |
| 8 | MemoryWriter·Summarizer (세션 종료 그래프) | M4 **(MemoryWriter·메모리 검색·F5 화면 완료 2026-12-13. Summarizer는 F6 상담 리포트 `agents/report.py`로 2026.12.17 완료)** | 재방문 맥락 반영 |

- 지식 문서는 이 순서와 별개로 **M0부터 하루 1~2개씩** 쓴다. (design.md 컬렉션 2개 — 핵심 31개)
- 2→3 순서로 하면 M3 초반에 이미 "실제 사주 + LLM" 데모가 가능하다. 일정이 밀려도 발표할 결과물이 남는다.
- 각 단계가 끝날 때마다 시나리오 몇 개를 돌려 `evals/results/`에 남겨 두면, M5 비교 실험 1의 중간 결과가 저절로 쌓인다.


## ℹ️ 정해야 할 것

| # | 항목 | 권장안 (v0.2) | 결정 |
|---|---|---|---|
| 1 | 협업 방식 | 라우터가 있는 파이프라인. 감독자·팬아웃은 M5 선택 실험 | |
| 2 | 복합 질문 동시 실행 | v1 제외. Counselor 1회 호출에 관점 합치기 | |
| 3 | 재작성 루프 횟수 | 비스트리밍 경로만 최대 1회. 스트리밍은 문장 교정 | |
| 4 | 시간·호출 상한 | 첫 문장 3초 / 전체 15초 목표 / 하드 상한 20초, 호출 상한 4회 | |
| 5 | 위험 질문 처리 | `self_harm`은 항상 Guardrail. 의료·법률·투자는 M3 시나리오로 비교 후 결정 | **2026-12-13: `self_harm`·`out_of_scope`만 Guardrail. 의료·법률·투자는 Counselor로 보내고 `[주의 주제]` 완화 지침을 붙인다.** 건강·재물이 핵심 카테고리라 막으면 정상 질문("올해 건강운은?")까지 거절되고, Router 오탐 하나가 곧 상담 거절이 되기 때문. 시나리오 평가에서 위반이 나오면 다시 본다 |

# 지식 문서 (knowledge/)

상담 답변의 **지식 근거**가 되는 명리 해설 문서다. 검색(RAG)이 이 문서들을 `##` 구역 단위로 잘라 찾아 쓰고, 답변 아래 근거 카드에 문서 제목이 나온다.
형식의 근거는 [docs/design.md 5.2](../docs/design.md), 이 파일은 **쓰는 법**이다.

## 규칙

1. **자기 말로 쓴다.** 책·블로그 글을 옮기거나 살짝 바꿔 쓰지 않는다. 참고한 자료는 `sources`에 이름만 적는다.
2. **LLM 초안은 괜찮다.** 다만 원문을 프롬프트에 붙여 넣지 않고, 초안은 **직접 읽고 고친 뒤** `reviewed: true`로 바꾼다. `reviewed: false`인 문서는 검색에 들어가지 않는다.
3. **단정하지 않는다.** "반드시", "무조건", "망한다" 같은 말을 쓰지 않는다. 좋은 면과 조심할 면을 함께 쓴다.
4. **건강·법률·투자**는 해석만 하고 전문가 상담을 권한다고 적는다.

## 파일

- 한 개념 = 한 파일, 파일 이름 = `id` + `.md` (예: `tengod-pyeonjae.md`)
- 새 문서는 [`_template.md`](_template.md)를 복사해서 시작한다. `_`로 시작하는 파일과 이 README는 검사·검색에서 빠진다.

## 머리말

| 항목 | 필수 | 설명 |
|---|:-:|---|
| `id` | ● | 영문 소문자와 하이픈. 파일 이름과 같게. 접두어는 아래 목록을 따른다 |
| `title` | ● | 근거 카드에 보이는 제목. 한자는 괄호로 (예: `편재(偏財)`) |
| `type` | ● | `ten_god` 십성 · `element` 오행 · `strength` 신강·신약 · `relation` 합·충 · `luck` 대운·세운 · `guide` 카테고리 가이드 · `compat` 궁합 (· `unseong` 12운성 · `sinsal` 신살은 M5) |
| `categories` | ● | 특히 도움이 되는 상담 카테고리 키: `LOVE` `MONEY` `CAREER` `HEALTH` `SELF` `MIND` `FUTURE` `DECIDE` `READING`. 검색 가산점에만 쓴다 |
| `tags` | ● | 사용자가 실제로 쓸 법한 말 (예: `[재물, 사업, 부업]`) |
| `reviewed` | ● | 직접 검수했으면 `true` |
| `updated` | ● | 마지막으로 고친 날 (`2026-12-12`) |
| `aliases` |  | 같은 뜻의 다른 이름 (예: `[편재성]`) |
| `related` |  | 함께 읽으면 좋은 문서 `id`. 실제로 있는 문서만 |
| `sources` |  | 참고한 자료 이름 |

## 본문

- 모든 글은 `##` 구역 안에 쓴다. **첫 구역은 `## 한 줄 정의`.**
- **한 구역 = 검색 한 조각.** 300~600자를 목표로 한다. 40자보다 짧거나 900자보다 길면 검사에서 막힌다.
- 카테고리별 해석은 `## 재물 상담에서`, `## 연애 상담에서`처럼 카테고리마다 구역을 나눈다.
- 같은 제목의 구역을 두 번 쓰지 않는다.

## 검사

```bash
uv run python -m rag.knowledge   # 로컬에서 바로 확인
uv run pytest tests/test_knowledge.py
```

CI도 같은 검사를 돌린다. 형식이 틀린 문서가 있으면 PR이 통과하지 않는다.

## 쓸 문서 목록 (M2까지 핵심 31개)

**31개 모두 LLM 초안을 직접 읽고 고쳐 검수했다 (2026-12-20, `reviewed: true`).** 새 문서는 직접 읽고 고친 뒤 머리말을 `reviewed: true`로 바꾸고 여기서 `[x]`로 표시한다. 검수한 문서만 운영 검색에 들어간다. 순서는 위에서부터 권장한다 (상담에 가장 자주 쓰이는 것부터).

검수할 때 볼 것: 명리 내용이 맞는지(합·충 짝, 오행 대응, 팔자픽 신강·신약 기준), 단정·겁주는 말이 없는지, 내 말투로 읽히는지. `tags`는 사용자가 실제로 쓸 말로 고치되, `evals/retrieval.yaml` 질문에 맞추려고 고치지 않는다.

**십성 10** (`type: ten_god`)
- [x] `tengod-bigyeon` 비견(比肩)
- [x] `tengod-geopjae` 겁재(劫財)
- [x] `tengod-siksin` 식신(食神)
- [x] `tengod-sanggwan` 상관(傷官)
- [x] `tengod-pyeonjae` 편재(偏財)
- [x] `tengod-jeongjae` 정재(正財)
- [x] `tengod-pyeongwan` 편관(偏官)
- [x] `tengod-jeonggwan` 정관(正官)
- [x] `tengod-pyeonin` 편인(偏印)
- [x] `tengod-jeongin` 정인(正印)

**오행 5** (`type: element`)
- [x] `element-mok` 목(木)
- [x] `element-hwa` 화(火)
- [x] `element-to` 토(土)
- [x] `element-geum` 금(金)
- [x] `element-su` 수(水)

**신강·신약 1** (`type: strength`)
- [x] `strength-overview` 신강·신약 읽는 법 (팔자픽 기준: 득령·득지·득세)

**합·충 4** (`type: relation`)
- [x] `relation-cheongan-hap` 천간합
- [x] `relation-jiji-hap` 지지합 (육합·삼합·방합)
- [x] `relation-cheongan-chung` 천간충
- [x] `relation-jiji-chung` 지지충

**대운·세운 2** (`type: luck`)
- [x] `luck-daeun` 대운 읽는 법
- [x] `luck-seun` 세운 읽는 법

**카테고리 가이드 8** (`type: guide`, 사주풀이 제외)
- [x] `guide-love` 연애/인간관계
- [x] `guide-money` 금전/재물
- [x] `guide-career` 진로/학업
- [x] `guide-health` 건강/생활습관
- [x] `guide-self` 성격/자아성찰
- [x] `guide-mind` 심리/감정관리
- [x] `guide-future` 미래예측
- [x] `guide-decide` 결정도우미

**궁합 1** (`type: compat`, F8)
- [x] `compat-overview` 두 사람의 사주를 함께 읽는 법 (일간 관계·합충, 오행 보완, 서로의 십성)

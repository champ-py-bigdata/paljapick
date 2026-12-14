# 기여 가이드

## 금지사항
- **main 직접 push 금지** (브랜치 → PR → 확인 → merge commit으로 머지)
- **`.env` 커밋 금지** (`.env.example`만 사용)

## 브랜치/커밋 컨벤션
- 브랜치: `feat/<기능>`, `fix/<이슈>`, `chore/<작업>`, `docs/<문서>`
- 커밋: `feat: `, `fix: `, `chore: `, `docs: `

## PR 제목과 라벨
- **PR 제목에는 `feat(m0):` 같은 접두어를 쓰지 않는다.** 무엇이 바뀌는지 한 줄로만 쓴다. (예: `지식 문서 형식 확정과 형식 검사`)
- 접두어가 하던 일은 **라벨**로 나눈다. 종류 라벨 1개 이상 + 단계 라벨 1개.

| 종류 라벨 | 커밋 접두어 | 뜻 |
|---|---|---|
| `feat` | `feat:` | 새 기능 |
| `fix` | `fix:` | 버그 수정 |
| `design` | `feat(design):` 등 | 화면·디자인 |
| `docs` | `docs:` | 문서만 바뀜 |
| `chore` | `chore:` | 정리·설정·CI·의존성 |

| 단계 라벨 | 뜻 |
|---|---|
| `M0` ~ `M5`, `D` | 로드맵 단계 (docs/design.md 10장). `D`는 시안 적용 단계 |

- 커밋 메시지는 위 접두어 규칙을 그대로 쓴다.

## 머지와 브랜치 기록 (2026-12-12)
- **merge commit으로 머지한다** (Squash 하지 않음). 브랜치의 커밋이 main 이력에 그대로 남아 어떤 순서로 작업했는지 볼 수 있다.
- 머지 커밋 제목: `Merge pull request #N from <브랜치>` (GitHub 기본값) 그대로 둔다.
- **머지한 브랜치는 지우지 않는다.** 브랜치 이름이 작업 단위의 기록이다.
- #4~#6은 Squash로 머지됐다. 그 브랜치들은 원래 커밋으로 되살려 두었고, PR 화면에서 커밋 목록을 볼 수 있다.

## 작업 흐름
```powershell
git switch -c feat/<기능>
# 작업
git add -A
git commit -m "feat: 기능 한 줄 설명"
git push -u origin HEAD

# GitHub에서 PR 생성 → CI 통과 확인 → merge commit으로 머지 (브랜치는 지우지 않는다)
git switch main
git pull
```          # 코드블록 닫기(백틱 3개)

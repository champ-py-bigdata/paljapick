# 기여 가이드

## 금지사항
- **main 직접 push 금지** (브랜치  PR  리뷰/승인  Squash merge)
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
| `M0` ~ `M5` | 로드맵 단계 (docs/design.md 10장) |

- 커밋 메시지는 위 접두어 규칙을 그대로 쓴다. Squash merge하면 PR 제목이 커밋 제목이 되므로, 머지할 때 커밋 제목 앞에 접두어를 붙여 준다.

## 작업 흐름
```powershell
git switch -c feat/<기능>
# 작업
git add -A
git commit -m "feat: 기능 한 줄 설명"
git push -u origin HEAD

# GitHub에서 PR 생성  1명 이상 승인  Squash merge
git switch main
git pull
git branch -D feat/<기능>
git push origin --delete feat/<기능>
```          # 코드블록 닫기(백틱 3개)

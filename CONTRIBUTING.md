# 기여 가이드

## 금지사항
- **main 직접 push 금지** (브랜치  PR  리뷰/승인  Squash merge)
- **`.env` 커밋 금지** (`.env.example`만 사용)

## 브랜치/커밋 컨벤션
- 브랜치: `feat/<기능>`, `fix/<이슈>`, `chore/<작업>`, `docs/<문서>`
- 커밋: `feat: `, `fix: `, `chore: `, `docs: `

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

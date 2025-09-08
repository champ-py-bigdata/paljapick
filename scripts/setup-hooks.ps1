#!/usr/bin/env pwsh
$hook = @"
#!/usr/bin/env bash
branch=$(git rev-parse --abbrev-ref HEAD)
if [ "$branch" = "main" ]; then
  echo " main 브랜치로 직접 push 금지. PR을 사용하세요."
  exit 1
fi
"@
$hookPath = ".git/hooks/pre-push"
$hook | Set-Content -NoNewline $hookPath -Encoding UTF8
Write-Host "pre-push hook installed  $hookPath"

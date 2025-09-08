#!/usr/bin/env bash
set -e
cat > .git/hooks/pre-push << "EOF"
#!/bin/sh
branch="$(git rev-parse --abbrev-ref HEAD)"
if [ "$branch" = "main" ]; then
  echo " main 브랜치로 직접 push 금지. PR을 사용하세요."
  exit 1
fi
EOF
chmod +x .git/hooks/pre-push
echo "pre-push hook installed  .git/hooks/pre-push"
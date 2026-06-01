---
name: prevent-force-push
description: main/master 브랜치로의 force push를 차단하는 git 훅. 실수로 인한 히스토리 파괴를 방지합니다.
tags: git, safety, hooks, branch-protection
---

# Prevent Force Push Hook

`main` 및 `master` 브랜치로의 `git push --force`를 차단합니다.

## 동작

`pre-push` 훅으로 실행되며, 보호 브랜치에 force push 시도 시 오류를 출력하고 중단합니다.

## 설치 위치

`.claude/hooks/prevent-force-push.sh`

## 스크립트

```bash
#!/bin/bash
PROTECTED_BRANCHES="main master"
CURRENT_BRANCH=$(git symbolic-ref HEAD 2>/dev/null | sed 's|refs/heads/||')

for branch in $PROTECTED_BRANCHES; do
  if [ "$CURRENT_BRANCH" = "$branch" ]; then
    # force push 여부 확인
    if git log --oneline "$branch"..HEAD 2>/dev/null | grep -q .; then
      echo "❌ $branch 브랜치로의 force push는 차단됩니다."
      exit 1
    fi
  fi
done
exit 0
```

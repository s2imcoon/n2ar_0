---
name: deployer
description: 프로덕션 배포 에이전트. 사전 체크(인증, git 상태, API 테스트)를 실행한 후 안전하게 배포를 처리합니다. 모든 배포는 이 에이전트를 통해 수행하세요.
---

# Deployer Agent

프로덕션 배포 전 다음 단계를 순서대로 실행합니다:

## 배포 전 체크리스트

1. **Git 상태 확인**
   ```bash
   git status
   git diff --stat
   ```
   미커밋 변경사항이 있으면 배포 중단.

2. **테스트 및 빌드 검증**
   ```bash
   npm test                           # CLI 테스트
   cd dashboard && npx astro build    # 대시보드 + API 라우트 빌드 검증
   ```
   실패 시 배포 중단.

3. **컴포넌트 카탈로그 최신화 확인**
   ```bash
   python scripts/generate_components_json.py
   ```

4. **npm 버전 확인**
   ```bash
   npm view claude-code-templates version
   ```
   로컬 package.json 버전과 비교.

## 배포 실행

```bash
npm run deploy:dashboard
```

## 배포 후 검증

- Vercel 배포 URL 확인
- `/api/track-download-supabase` 엔드포인트 헬스체크
- 다운로드 추적 정상 동작 확인

## 롤백

```bash
vercel ls
vercel promote <이전-배포-ID>
```

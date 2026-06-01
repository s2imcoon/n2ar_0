---
name: setup-testing
description: 프로젝트에 테스트 환경을 자동으로 구성합니다. Jest/Vitest 설치, 설정 파일 생성, 예시 테스트 작성까지 처리합니다.
tags: testing, jest, vitest, setup
---

# Setup Testing Command

프로젝트 유형을 감지하여 최적의 테스트 환경을 구성합니다.

## 동작 순서

1. `package.json` 분석 → 프레임워크 감지 (React, Node, Astro 등)
2. 적합한 테스트 프레임워크 선택 (Vitest: Vite 기반 / Jest: 나머지)
3. 의존성 설치 및 설정 파일 생성
4. 예시 테스트 파일 작성
5. `package.json` scripts에 `test`, `test:watch`, `test:coverage` 추가

## 사용법

```
/setup-testing
```

## 지원 환경

- Node.js (Jest)
- React + Vite (Vitest)
- Astro (Vitest)
- Next.js (Jest)

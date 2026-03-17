---
name: app-test
description: fect-app-portal 프론트엔드 테스트 자동화
user-invocable: true
metadata:
  openclaw:
    requires:
      bins: [pnpm]
---
# App Test Skill

## 목적
- 컴포넌트 단위 테스트 (Vitest + Testing Library)
- 훅 테스트 (renderHook)
- 통합 테스트 시나리오
- 접근성 테스트

## 테스트 컨벤션
- 파일 위치: 소스 파일 옆 *.test.tsx
- 네이밍: describe('ComponentName') > it('should ...')
- 사용자 관점 테스트 우선 (Testing Library 철학)

## 실행 명령
- `pnpm test` — 단위 테스트
- `pnpm test:cov` — 커버리지
- `pnpm test:watch` — 워치 모드

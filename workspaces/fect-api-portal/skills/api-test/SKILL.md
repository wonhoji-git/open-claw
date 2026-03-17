---
name: api-test
description: fect-api-portal 테스트 자동화 (단위/통합/E2E)
user-invocable: true
metadata:
  openclaw:
    requires:
      bins: [pnpm]
---
# API Test Skill

## 목적
- 단위 테스트 작성 및 실행 (Jest)
- 통합 테스트 작성 (Supertest)
- E2E 테스트 시나리오 관리
- 테스트 커버리지 분석

## 테스트 컨벤션
- 파일 위치: 소스 파일 옆 *.spec.ts
- E2E: test/ 디렉토리
- 네이밍: describe('ClassName') > it('should ...')
- Mock: jest.mock() 또는 커스텀 provider

## 실행 명령
- `pnpm test` — 단위 테스트
- `pnpm test:e2e` — E2E 테스트
- `pnpm test:cov` — 커버리지 리포트

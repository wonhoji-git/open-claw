---
name: admin-test
description: fect-app-admin 어드민 패널 테스트 자동화
user-invocable: true
metadata:
  openclaw:
    requires:
      bins: [pnpm]
---
# Admin Test Skill

## 목적
- CRUD 컴포넌트 단위 테스트
- 권한 체크 로직 테스트
- 폼 유효성 검사 테스트
- 데이터 테이블 인터랙션 테스트

## 테스트 우선순위
1. 권한 체크 로직 (보안 관련)
2. 폼 제출/유효성 검사
3. 데이터 테이블 정렬/필터
4. 일반 UI 동작

## 실행 명령
- `pnpm test` — 단위 테스트
- `pnpm test:cov` — 커버리지

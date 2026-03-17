---
name: api-dev
description: fect-api-portal NestJS API 개발 및 코드 리뷰 지원
user-invocable: true
metadata:
  openclaw:
    requires:
      bins: [git, pnpm]
      env: [GITHUB_TOKEN]
---
# API Development Skill

## 목적
- NestJS 엔드포인트 생성/수정
- TypeORM 엔티티 및 마이그레이션 관리
- DTO/Validation 파이프 작성
- PR 리뷰 및 코드 분석
- 리팩토링 지원

## 코딩 컨벤션
- ESLint + Prettier 준수
- Conventional Commits
- 모든 변경에 테스트 포함
- DTO에 class-validator 데코레이터 필수

## 작업 프로세스
1. 요구사항 분석
2. feature/* 브랜치 생성
3. 코드 구현 + 테스트 작성
4. lint + test 통과 확인
5. PR 생성 (사용자 승인 후)

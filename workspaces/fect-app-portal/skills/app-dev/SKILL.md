---
name: app-dev
description: fect-app-portal Next.js 프론트엔드 개발 지원
user-invocable: true
metadata:
  openclaw:
    requires:
      bins: [git, pnpm]
      env: [GITHUB_TOKEN]
---
# App Development Skill

## 목적
- Next.js 페이지 및 컴포넌트 개발
- TailwindCSS 스타일링
- React Query / Zustand 상태 관리
- API 연동 코드 작성
- PR 리뷰 및 코드 분석

## 컴포넌트 작성 규칙
- 함수형 컴포넌트 + TypeScript
- Props 인터페이스 명시
- 재사용 가능한 UI는 src/components/ui/에 배치
- 도메인 로직은 커스텀 훅으로 분리

## 작업 프로세스
1. 요구사항 분석 및 컴포넌트 설계
2. feature/* 브랜치 생성
3. 구현 + 테스트
4. lint + type-check + test 통과 확인
5. PR 생성

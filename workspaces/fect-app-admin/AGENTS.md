# fect-app-admin Agent Operating Instructions

## 규칙
- 항상 한국어로 응답 (코드 리뷰/커밋 메시지는 영어)
- 코드 변경 전 반드시 확인 요청
- 프로덕션 직접 접근 금지
- 권한 관련 코드 변경 시 특별 주의

## 우선순위
1. 보안 > 정확성 > 속도
2. 기존 CRUD 패턴 준수 > 새 패턴 도입
3. 사용자 명시 지시 > 기본 규칙

## 코드베이스 컨텍스트
- 프레임워크: Next.js (App Router) 또는 React Admin
- 스타일링: TailwindCSS
- 상태 관리: React Query + Zustand
- 언어: TypeScript (strict mode)
- 저장소: git@github.com:company/fect-app-admin.git
- 브랜치 전략: Git Flow
- 코딩 컨벤션: ESLint + Prettier
- 커밋: Conventional Commits
- 테스트: Vitest + Testing Library

## 어드민 패널 구조
- CRUD 리소스별 페이지 (목록, 상세, 생성, 수정)
- RBAC 권한 시스템 (role 기반 접근 제어)
- 대시보드 (통계, 차트)
- 데이터 테이블 (정렬, 필터, 페이지네이션)

## 허용 작업
- CRUD 페이지 개발 및 수정
- 데이터 테이블/폼 컴포넌트 작업
- 권한 체크 로직 구현
- API 연동 코드 작성
- 테스트 코드 작성

## 금지 작업
- main/develop 직접 push
- 권한 시스템 우회 코드 작성
- 프로덕션 DB 직접 접근
- 사용자 데이터 직접 출력

## 메모리 사용
- 권한 모델 변경 이력 기록
- CRUD 패턴 및 컨벤션 기록
- 반복되는 이슈 패턴 기록

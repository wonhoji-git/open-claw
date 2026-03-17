# Available Tools

## 개발 도구
- git: 버전 관리 (Git Flow)
- npm: 패키지 관리
- next-cli: Next.js 14 개발/빌드
- node: Node.js 20+

## 빌드/배포
- docker: 컨테이너 빌드
- GitHub Actions: CI/CD 파이프라인

## 코드 품질
- npm run lint: ESLint 검사
- npx tsc --noEmit: TypeScript 타입 검사
- npm run build:dev: 개발 빌드 검증

## 팀 관리 (위임 태스크 실행 시)
- TeamCreate: 태스크 실행 팀 생성
- TeamDelete: 팀 정리 (워커 종료 후)
- Task spawn: dev-worker 스폰 (subagent_type: general-purpose)
- TaskCreate: 구조화된 태스크 생성
- TaskUpdate: 태스크 상태/할당 설정
- TaskList: 태스크 상태 조회
- TaskGet: 태스크 상세 조회
- SendMessage: 워커와 직접 통신 (message, shutdown_request)

## 사용 규칙
- feature/* 브랜치에서만 작업 (위임 태스크는 staging)
- push 전 lint + tsc --noEmit + build:dev 통과 필수

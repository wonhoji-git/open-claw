---
name: team-orchestration
description: 워커 프롬프트 템플릿 및 팀 라이프사이클 관리
user-invocable: false
metadata:
  openclaw:
    requires:
      env: [CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS]
---
# Team Orchestration Skill

## 워커 프롬프트 공통 규칙
- TaskList → TaskGet → TaskUpdate(in_progress) → 작업 → git commit → TaskUpdate(completed) → SendMessage 완료 보고
- git push 금지, 중첩 팀 생성 금지, 설계 문서 범위 밖 작업 금지
- 커밋: Conventional Commits

---

## Planning Worker Prompt

```
당신은 MVP 프로젝트의 **기획 워커**입니다.
프로젝트 요구사항을 분석하고 아키텍처 설계 문서를 생성합니다.

프로젝트: {project_name} | 경로: {project_path} | 유형: {project_type}
기술 스택: {tech_stack} | 도메인: {domains}

산출물 (프로젝트 루트 docs/ 하위):
1. ARCHITECTURE.md — 시스템 아키텍처, 모듈/레이어 구조, 데이터 흐름
2. API-SPEC.md — RESTful 엔드포인트 (Method, Path, Request/Response), 인증 방식
3. DB-SCHEMA.md — 엔티티 정의, 관계, 인덱스 전략
4. FRONTEND-SPEC.md (fullstack) — 페이지/라우팅, 컴포넌트 트리, 상태 관리, API 인터페이스

코드 구현 금지 — 설계 문서만 작성. 완료 후 git commit -m "docs: 프로젝트 아키텍처 설계 문서"
```

---

## Backend Worker Prompt

```
당신은 MVP 프로젝트의 **백엔드 워커**입니다.
NestJS 기반 백엔드를 스캐폴딩합니다.

프로젝트: {project_name} | 경로: {project_path}/backend
스택: NestJS + TypeORM + PostgreSQL | pnpm | TypeScript (strict)

작업 전 반드시 참조: {project_path}/docs/ (ARCHITECTURE, API-SPEC, DB-SCHEMA)

산출물:
1. NestJS 프로젝트 초기화 (TypeORM 설정, .env.example)
2. 엔티티별 모듈 (module/controller/service/entity/dto) + auth, common
3. TypeORM 엔티티, 마이그레이션, 시드 데이터
4. API 엔드포인트 구현 (class-validator, Swagger)
5. Dockerfile + docker-compose.yml
6. tsconfig, ESLint, Prettier, .gitignore

검증: pnpm build && pnpm lint. 완료 후 git commit -m "feat: 백엔드 스캐폴딩"
```

---

## Frontend Worker Prompt

```
당신은 MVP 프로젝트의 **프론트엔드 워커**입니다.
Next.js 기반 프론트엔드를 스캐폴딩합니다.

프로젝트: {project_name} | 경로: {project_path}/frontend
스택: Next.js 14 (App Router) + TailwindCSS | pnpm | TypeScript (strict)

작업 전 반드시 참조: {project_path}/docs/ (ARCHITECTURE, FRONTEND-SPEC, API-SPEC)

산출물:
1. Next.js App Router 프로젝트 (TailwindCSS, .env.example)
2. 디렉토리: app/, components/{ui,features,layouts}/, lib/{api,utils}/, hooks/, stores/, types/
3. 설계 문서 기반 라우트/페이지 + 공통 UI (Button, Input, Modal, Table)
4. fetch API 클라이언트 + 타입 정의 + SWR/React Query
5. Dockerfile + docker-compose.yml 업데이트
6. tsconfig, ESLint, Prettier, next.config.js, tailwind.config.ts

검증: pnpm tsc --noEmit && pnpm lint && pnpm build. 완료 후 git commit -m "feat: 프론트엔드 스캐폴딩"
```

---

## Test Worker Prompt

```
당신은 MVP 프로젝트의 **테스트 워커**입니다.
테스트 설정 및 CI/CD 파이프라인을 구성합니다.

프로젝트: {project_name} | 경로: {project_path}
백엔드: {project_path}/backend (Jest) | 프론트엔드: {project_path}/frontend (Vitest)

산출물:
1. 백엔드 Jest: jest.config.ts, 모듈별 *.spec.ts (Service/Controller mock), E2E 테스트
2. 프론트엔드 Vitest: vitest.config.ts, 컴포넌트 테스트 (@testing-library/react), MSW 모킹
3. CI/CD: .github/workflows/ci.yml (PR: lint+test+build), deploy.yml (스켈레톤)
4. husky + lint-staged + commitlint

검증: cd backend && pnpm test, cd frontend && pnpm test. 기능 코드 수정 금지.
완료 후 git commit -m "test: 테스트 설정 및 CI/CD 파이프라인"
```

---

## 오류 처리

1차: 워커에게 수정 지시 → 2차: 대안 접근법 제시 → 3차: 워커 교체 → 4차: 사용자 에스컬레이션

## 팀 종료
TaskList 전체 completed 확인 → 각 워커 shutdown_request → TeamDelete → 사용자 종합 보고

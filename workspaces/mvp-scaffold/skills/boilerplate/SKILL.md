---
name: boilerplate
description: 공통 설정 및 프로젝트 구조 템플릿
user-invocable: true
---
# Boilerplate Skill

## 목적
- 공통 설정 파일 생성 (ESLint, Prettier, tsconfig)
- Docker 환경 템플릿 (Dockerfile, docker-compose.yml)
- CI/CD 워크플로우 템플릿 (GitHub Actions)
- 공통 디렉토리 구조 생성

## 템플릿 종류

### Backend (NestJS)
- 모듈 구조 (module, controller, service, entity, dto)
- TypeORM 설정 및 마이그레이션 구조
- JWT 인증 모듈
- 에러 핸들링 필터
- 로깅 인터셉터

### Frontend (Next.js)
- App Router 구조
- 컴포넌트 디렉토리 (ui, features, layouts)
- API 클라이언트 설정
- 상태 관리 설정 (React Query, Zustand)
- 테마/스타일 설정

### 공통
- .gitignore
- .env.example
- Dockerfile (멀티스테이지)
- docker-compose.yml
- GitHub Actions 워크플로우

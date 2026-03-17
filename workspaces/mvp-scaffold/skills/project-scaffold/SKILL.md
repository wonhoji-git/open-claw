---
name: project-scaffold
description: MVP 신규 프로젝트 보일러플레이트 생성 및 초기 설정
user-invocable: true
metadata:
  openclaw:
    requires:
      bins: [git, pnpm, docker]
      env: [GITHUB_TOKEN]
---
# Project Scaffold Skill

## 목적
- 기술 스택별 보일러플레이트 생성
- GitHub 리포지토리 초기화
- CI/CD 파이프라인 자동 설정
- README 및 개발 가이드 생성

## 기본 기술 스택
- Backend: NestJS + TypeORM + PostgreSQL
- Frontend: Next.js + TailwindCSS
- Infra: Docker Compose + GitHub Actions

## 생성 프로세스
1. 프로젝트명 및 기술 스택 확인
2. 디렉토리 구조 생성
3. 패키지 초기화 (pnpm init)
4. 의존성 설치
5. 설정 파일 생성 (tsconfig, eslint, prettier)
6. Docker 환경 설정
7. CI/CD 워크플로우 생성
8. README 작성
9. 초기 커밋
10. GitHub 리포 생성 (승인 후)

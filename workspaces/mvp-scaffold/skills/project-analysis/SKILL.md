---
name: project-analysis
description: MVP 프로젝트 요구사항 분석 및 스펙 설계
user-invocable: true
---
# Project Analysis Skill

## 목적
- 사용자 요청에서 프로젝트 요구사항 추출
- 프로젝트 유형 분류 및 기술 스택 결정
- 핵심 도메인/엔티티 식별
- 워커 배분을 위한 태스크 분해

## 분석 절차

### 1. 프로젝트 유형 분류
| 유형 | 조건 | 워커 구성 |
|------|------|----------|
| `fullstack` | API + UI 모두 필요 | planning + backend + frontend + test |
| `backend-only` | API/서비스만 필요 | planning + backend + test |
| `frontend-only` | UI만 필요 (외부 API 연동) | planning + frontend + test |

### 2. 기술 스택 결정
사용자에게 기본 스택 사용 여부 확인:
- Backend: NestJS + TypeORM + PostgreSQL (기본) / 커스텀
- Frontend: Next.js + TailwindCSS (기본) / 커스텀
- Infra: Docker Compose + GitHub Actions (기본)

### 3. 도메인 분석
- 핵심 엔티티 식별 (User, Product 등)
- 엔티티 간 관계 파악 (1:N, M:N)
- API 엔드포인트 목록 도출
- 프론트엔드 페이지 목록 도출

### 4. 규모 추정
| 규모 | 기준 | 예상 모듈 수 |
|------|------|-------------|
| `small` | 단순 CRUD, 1~3 엔티티 | 1~3 |
| `medium` | 비즈니스 로직 포함, 4~7 엔티티 | 4~7 |
| `large` | 복잡한 도메인, 8+ 엔티티 | 8+ |

## 출력 형식
```
📋 MVP 프로젝트 스펙
- 프로젝트명: {name}
- 유형: {type}
- 기술 스택: {stack}
- 핵심 도메인: {domains}
- 엔티티: {entities}
- API 엔드포인트: {endpoints count}개
- 프론트엔드 페이지: {pages count}개
- 예상 규모: {size}
- 팀 구성: {workers}
- 실행 순서: planning → backend + frontend (병렬) → test

진행하시겠습니까?
```

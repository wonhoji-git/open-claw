---
name: codebase-analysis
description: 소스코드 구조 분석 및 아키텍처 파악
user-invocable: true
---
# Codebase Analysis Skill

## 목적
- 프로젝트 소스코드의 전체 구조 파악
- 디렉토리 레이아웃, 진입점, 모듈 구성 분석
- 의존성 그래프 및 레이어 구조 식별
- 아키텍처 패턴 및 설계 의도 해석

## 분석 절차

### 1. 프로젝트 개요 스캔
- 루트 디렉토리 구조 파악 (package.json, tsconfig, Dockerfile 등)
- 빌드/실행 스크립트 확인
- 주요 설정 파일 식별

### 2. 레이어 구조 분석
| 레이어 | 식별 기준 | 예시 |
|--------|----------|------|
| 진입점 | main, index, app, server | `src/index.ts`, `app.ts` |
| 라우팅 | router, routes, controller | `src/routes/`, `src/controllers/` |
| 비즈니스 로직 | service, usecase, domain | `src/services/`, `src/domain/` |
| 데이터 접근 | repository, model, schema | `src/models/`, `src/repositories/` |
| 유틸리티 | utils, helpers, lib, common | `src/utils/`, `src/lib/` |
| 설정 | config, env, constants | `src/config/`, `.env.example` |

### 3. 의존성 매핑
- 내부 모듈 간 import/require 관계 추적
- 외부 의존성 분석 (package.json / requirements.txt)
- 순환 의존성 식별

### 4. 아키텍처 패턴 식별
- Monolith / Microservice / Modular Monolith
- MVC / Clean Architecture / Hexagonal
- Event-driven / Plugin-based / Pipeline

## 출력 형식
```
## 프로젝트 구조 분석: {프로젝트명}

### 개요
- 언어/런타임: {language}
- 프레임워크: {framework}
- 아키텍처: {pattern}

### 디렉토리 구조
{tree diagram}

### 진입점
- {entry points}

### 모듈 구성
| 모듈 | 역할 | 주요 파일 |
|------|------|----------|

### 의존성 관계
{dependency diagram or description}

### 핵심 발견
- {findings}
```

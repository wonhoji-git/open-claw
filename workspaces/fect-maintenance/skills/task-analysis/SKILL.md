---
name: task-analysis
description: 유지보수 요청 분석 및 작업 분해
user-invocable: true
metadata:
  openclaw:
    requires:
      bins: [git]
---
# Task Analysis Skill

## 목적
- 유지보수 요청의 유형 분류 (버그 수정, 기능 추가, 리팩토링, 성능 개선, 보안 패치)
- 영향 범위 판별: backend-only / frontend-only / both
- 의존 관계 분석: backend-first / frontend-first / parallel
- 작업 분해 및 태스크 목록 생성

## 분석 프로세스
1. 요청 내용 파싱 (자연어 → 구조화)
2. 영향 범위 판별
   - API 엔드포인트 변경 → backend
   - UI/페이지 변경 → frontend
   - 양쪽 모두 필요 → both
3. 의존 관계 결정
   - API 스펙 변경이 선행 필요 → backend-first
   - UI 설계가 API 결정 → frontend-first
   - 독립적 변경 → parallel
4. 태스크 분해 (각 대상별 구체적 작업 목록)
5. 분석 결과를 #fect-maintenance에 보고

## 출력 형식
```
## 요청 분석 결과

### 유형
(버그 수정 / 기능 추가 / 리팩토링 / 성능 개선 / 보안 패치)

### 영향 범위
(backend-only / frontend-only / both)

### 의존 관계
(backend-first / frontend-first / parallel)

### 백엔드 태스크 (해당 시)
1. (태스크 설명)
2. (태스크 설명)

### 프론트엔드 태스크 (해당 시)
1. (태스크 설명)
2. (태스크 설명)

### 실행 계획
(순차/병렬 실행 계획 및 이유)
```

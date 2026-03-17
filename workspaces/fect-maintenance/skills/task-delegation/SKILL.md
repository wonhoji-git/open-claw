---
name: task-delegation
description: Team 기반 태스크 위임 및 순차/병렬 실행
user-invocable: true
metadata:
  openclaw:
    requires:
      bins: [git]
      env: [CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS]
---
# Task Delegation Skill

## 목적
- 태스크 ID 부여 (MT-YYYYMMDD-NNN)
- Team 생성 및 워커 스폰
- 구조화된 태스크 등록 및 워커 할당
- 의존 관계에 따른 순차/병렬 실행 관리

## 위임 대상
- backend-worker: fect-api-portal 코드베이스 (Spring Boot)
- frontend-worker: fect-app-portal 코드베이스 (Next.js)

## 위임 프로세스

### 1. 태스크 ID 생성
- 형식: `MT-YYYYMMDD-NNN` (NNN = 일일 순번)
- 팀 이름으로도 사용: `mt-YYYYMMDD-NNN`

### 2. 팀 생성 & 워커 스폰
```
TeamCreate("mt-YYYYMMDD-NNN")

Task spawn:
  name: "backend-worker" / "frontend-worker"
  subagent_type: general-purpose
  team_name: "mt-YYYYMMDD-NNN"
  prompt: (team-orchestration 스킬의 워커 프롬프트 템플릿 참조)
```

### 3. 태스크 등록 & 할당
```
TaskCreate:
  subject: "작업 제목 [MT-YYYYMMDD-NNN]"
  description: "상세 작업 + 수용 기준 + Git 워크플로우"

TaskUpdate:
  owner: "backend-worker" / "frontend-worker"
```

### 4. 실행 순서 관리
- **parallel**: 양쪽 워커 동시 할당
- **backend-first**: 백엔드 태스크 완료 후 프론트 태스크 할당 (addBlockedBy)
- **frontend-first**: 프론트 태스크 완료 후 백엔드 태스크 할당 (addBlockedBy)

### 5. 상태 추적
- 워커 SendMessage 자동 수신
- TaskList로 진행 상황 확인
- #fect-maintenance에 위임 완료 보고

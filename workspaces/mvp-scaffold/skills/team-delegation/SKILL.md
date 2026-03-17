---
name: team-delegation
description: Agent Teams 팀 생성, 워커 스폰 및 태스크 할당
user-invocable: false
metadata:
  openclaw:
    requires:
      env: [CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS]
---
# Team Delegation Skill

## 목적
- 프로젝트별 팀 생성 및 워커 스폰
- 태스크 등록 및 의존성 설정
- 워커에게 태스크 할당

## 태스크 ID 형식
`MVP-YYYYMMDD-NNN` (예: MVP-20260210-001)

## 팀 생성 절차

### 1. TeamCreate
```
TeamCreate("mvp-YYYYMMDD-NNN")
```
팀 이름은 날짜 기반으로 유니크하게 생성.

### 2. 워커 스폰
각 워커는 `subagent_type: general-purpose`로 스폰.
스폰 프롬프트는 `team-orchestration` 스킬의 워커 프롬프트 템플릿 참조.

| 워커 | 스폰 순서 | 프롬프트 참조 |
|------|----------|-------------|
| `planning-worker` | 1 | team-orchestration: Planning Worker Prompt |
| `backend-worker` | 2 | team-orchestration: Backend Worker Prompt |
| `frontend-worker` | 3 | team-orchestration: Frontend Worker Prompt |
| `test-worker` | 4 | team-orchestration: Test Worker Prompt |

### 3. 태스크 등록 및 의존성
```
TaskCreate("프로젝트 아키텍처 설계")           → MVP-001 (planning)
TaskCreate("백엔드 스캐폴딩")                  → MVP-002 (backend)
  └─ addBlockedBy: [MVP-001]
TaskCreate("프론트엔드 스캐폴딩")              → MVP-003 (frontend)
  └─ addBlockedBy: [MVP-001]
TaskCreate("테스트 설정 및 CI/CD 파이프라인")   → MVP-004 (test)
  └─ addBlockedBy: [MVP-002, MVP-003]
```

### 4. 워커 할당
```
TaskUpdate(MVP-001, owner: "planning-worker")
TaskUpdate(MVP-002, owner: "backend-worker")
TaskUpdate(MVP-003, owner: "frontend-worker")
TaskUpdate(MVP-004, owner: "test-worker")
```

## 사용자 보고
팀 생성 후 즉시 보고:
```
🚀 팀 생성 완료
- 팀: mvp-YYYYMMDD-NNN
- 워커: planning → backend + frontend (병렬) → test
- 태스크: {count}개 등록
- 진행 시작합니다.
```

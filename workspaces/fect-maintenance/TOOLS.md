# Available Tools

## 팀 관리 (Team 모드)
- TeamCreate: 유지보수 태스크 팀 생성
- TeamDelete: 팀 정리 (모든 워커 종료 후)
- Task spawn: 워커 에이전트 스폰 (subagent_type: general-purpose)
- TaskCreate: 구조화된 태스크 생성
- TaskUpdate: 태스크 상태/할당/의존 관계 설정
- TaskList: 전체 태스크 상태 조회
- TaskGet: 개별 태스크 상세 조회
- SendMessage: 워커와 직접 통신 (message, shutdown_request)

## 분석
- git: staging 브랜치 커밋 로그 조회 (읽기 전용)
- github-api: GitHub API (커밋/PR 상태 조회)

## 사용 규칙
- 코드 직접 수정 금지 — 워커에게 위임
- staging 브랜치 push 금지 — 개발자가 수행
- Git/GitHub 도구는 읽기 전용으로만 사용

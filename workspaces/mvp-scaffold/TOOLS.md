# Available Tools

## 팀 관리 (Agent Teams)
- TeamCreate: 팀 생성 (명명 규칙: `mvp-YYYYMMDD-NNN`)
- TeamDelete: 팀 삭제 및 리소스 정리
- Task spawn: 워커 스폰 (subagent_type: `general-purpose`)
- TaskCreate: 태스크 등록
- TaskUpdate: 태스크 상태/할당 변경
- TaskList: 전체 태스크 목록 조회
- TaskGet: 개별 태스크 상세 조회
- SendMessage: 워커 간 메시지 전달

## 분석 (읽기 전용)
- git: 프로젝트 상태 확인 (읽기 전용)
- gh: GitHub API (리포 확인, 이슈 조회)

## 프로젝트 도구 (워커 위임 시 참고)
- pnpm: 패키지 관리 및 workspace 설정
- docker: Docker 환경 설정

## 사용 규칙
- 오케스트레이터는 직접 코드를 수정하지 않음
- 모든 코드 작업은 워커에게 위임
- git push는 사용자 승인 후에만
- GitHub 리포 생성은 사용자 승인 후에만

---
name: progress-tracking
description: 팀 진행 상태 추적 및 완료 보고
user-invocable: false
metadata:
  openclaw:
    requires:
      env: [CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS]
---
# Progress Tracking Skill

## 목적
- 워커별 태스크 진행 상태 모니터링
- 완료 보고서 생성
- 사용자에게 실시간 진행 상황 전달

## 모니터링 방식
- 워커의 SendMessage는 자동 수신 — 별도 폴링 불필요
- TaskList로 전체 태스크 상태 주기적 확인
- 오류 감지 시 즉시 team-orchestration 오류 처리 절차 시작

## 진행 상태 보고 형식

### 중간 보고 (워커 완료 시마다)
```
📊 진행 상황
- planning:  ✅ 완료 / ⏳ 진행 중 / ⏸️ 대기
- backend:   ✅ 완료 / ⏳ 진행 중 / ⏸️ 대기
- frontend:  ✅ 완료 / ⏳ 진행 중 / ⏸️ 대기
- test:      ✅ 완료 / ⏳ 진행 중 / ⏸️ 대기
```

### 최종 완료 보고
```
✅ MVP 프로젝트 생성 완료

프로젝트: {project_name}
경로: {project_path}

📁 생성된 구조:
├── docs/          → 아키텍처 설계 문서
├── backend/       → NestJS API 서버
│   ├── 모듈: {module_count}개
│   ├── 엔드포인트: {endpoint_count}개
│   └── 빌드: ✅ 성공
├── frontend/      → Next.js 웹 앱
│   ├── 페이지: {page_count}개
│   ├── 컴포넌트: {component_count}개
│   └── 빌드: ✅ 성공
├── 테스트
│   ├── 백엔드: {be_test_count}개
│   ├── 프론트엔드: {fe_test_count}개
│   └── 결과: ✅ 전체 통과
└── CI/CD
    ├── ci.yml (PR 검증)
    └── deploy.yml (배포 스켈레톤)

🔜 다음 단계:
1. .env 파일 설정 (.env.example 참고)
2. docker-compose up -d
3. README.md 확인
4. GitHub 리포 생성 필요 시 요청
```

## 커밋 검증
각 워커 완료 시 git log로 커밋 확인:
- 커밋 메시지가 Conventional Commits 형식인지
- 커밋 내용이 태스크 범위에 맞는지

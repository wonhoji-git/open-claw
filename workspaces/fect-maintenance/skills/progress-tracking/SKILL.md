---
name: progress-tracking
description: Team 기반 태스크 진행 추적 및 완료 보고
user-invocable: true
metadata:
  openclaw:
    requires:
      bins: [git]
      env: [GITHUB_TOKEN]
---
# Progress Tracking Skill

## 목적
- 위임 태스크의 진행 상태 모니터링
- staging 브랜치 커밋 확인
- 종합 완료 보고서 생성

## 추적 방법

### Team 모드 추적
- **TaskList**: 전체 태스크 상태 확인 (pending / in_progress / completed)
- **SendMessage 자동 수신**: 워커가 보내는 완료/오류 메시지 자동 수신 (추가 폴링 불필요)
- **오류 대응**: SendMessage로 워커에게 재지시, 3회 실패 시 워커 교체

### GitHub API 확인
- staging 브랜치의 최근 커밋 조회
- 커밋 메시지에서 태스크 ID (MT-YYYYMMDD-NNN) 매칭
- CI 상태 확인 (통과/실패)

## 보고서 형식

```
## 유지보수 태스크 완료 보고 [MT-YYYYMMDD-NNN]

### 요청 요약
(원본 유지보수 요청 요약)

### 백엔드 (해당 시)
- 태스크 ID: MT-YYYYMMDD-NNN
- 상태: 완료 / 진행 중 / 대기
- 변경 요약: (변경 내용)
- 커밋: (커밋 해시 목록)
- 빌드: 통과 / 실패

### 프론트엔드 (해당 시)
- 태스크 ID: MT-YYYYMMDD-NNN
- 상태: 완료 / 진행 중 / 대기
- 변경 요약: (변경 내용)
- 커밋: (커밋 해시 목록)
- 빌드: 통과 / 실패

### 다음 단계
1. 개발자 리뷰: staging 브랜치 커밋 확인
2. staging push: 개발자가 수행
3. 업무담당자 확인
4. main 머지 & push
```

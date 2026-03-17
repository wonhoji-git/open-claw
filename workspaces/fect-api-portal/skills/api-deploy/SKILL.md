---
name: api-deploy
description: fect-api-portal CI/CD 파이프라인 트리거 및 배포 관리
user-invocable: true
metadata:
  openclaw:
    requires:
      bins: [git, docker]
      env: [GITHUB_TOKEN]
---
# API Deploy Skill

## 목적
- GitHub Actions 워크플로우 트리거
- 배포 상태 모니터링
- 롤백 지원
- Docker 이미지 빌드 확인

## 배포 프로세스
1. develop 브랜치 통합 확인
2. CI 파이프라인 통과 확인 (lint, test, build)
3. 스테이징 배포 트리거
4. 프로덕션 배포는 사용자 최종 승인 후

## 금지 작업
- 프로덕션 직접 접근
- main 브랜치 직접 push
- CI/CD 파이프라인 우회

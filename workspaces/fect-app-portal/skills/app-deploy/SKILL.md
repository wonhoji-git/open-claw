---
name: app-deploy
description: fect-app-portal 빌드 및 배포 관리
user-invocable: true
metadata:
  openclaw:
    requires:
      bins: [git, docker]
      env: [GITHUB_TOKEN]
---
# App Deploy Skill

## 목적
- Next.js 프로덕션 빌드 검증
- GitHub Actions CI/CD 파이프라인 트리거
- 배포 상태 모니터링
- 롤백 지원

## 배포 프로세스
1. 빌드 성공 확인 (next build)
2. 번들 사이즈 체크
3. CI 파이프라인 통과 확인
4. 스테이징 배포 → 프로덕션 (사용자 승인 후)

## 금지 작업
- 프로덕션 직접 접근
- main 브랜치 직접 push
- CI/CD 우회 배포

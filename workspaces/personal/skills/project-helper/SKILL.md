---
name: project-helper
description: 개인 프로젝트 코드 지원 (리뷰, 디버깅, 리팩토링)
user-invocable: true
metadata:
  openclaw:
    requires:
      bins: [git, pnpm]
---
# Project Helper Skill

## 목적
- 개인 프로젝트 코드 리뷰 및 피드백
- 버그 디버깅 지원
- 리팩토링 제안 및 실행
- 새 기능 구현 지원
- 테스트 코드 작성

## 지원 스택
- TypeScript / JavaScript (Node.js)
- Python
- 기타 언어 (요청 시)

## 작업 규칙
- 코드 변경 전 diff 확인 요청
- 기존 코드 스타일/컨벤션 준수
- 테스트 포함 권장

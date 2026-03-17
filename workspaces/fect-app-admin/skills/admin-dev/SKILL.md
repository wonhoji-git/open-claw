---
name: admin-dev
description: fect-app-admin 어드민 패널 개발 지원
user-invocable: true
metadata:
  openclaw:
    requires:
      bins: [git, pnpm]
      env: [GITHUB_TOKEN]
---
# Admin Development Skill

## 목적
- CRUD 리소스 페이지 생성/수정
- 데이터 테이블 컴포넌트 (정렬, 필터, 페이지네이션)
- 폼 컴포넌트 (유효성 검사, 제출)
- 권한 체크 로직 구현
- 대시보드 위젯 개발

## CRUD 패턴
- 목록: 데이터 테이블 + 검색/필터 + 페이지네이션
- 상세: 읽기 전용 뷰 + 액션 버튼
- 생성/수정: 폼 + 유효성 검사 + 제출

## 권한 시스템
- RBAC 기반 (Super Admin, Admin, Manager, Viewer)
- 페이지/액션 단위 권한 체크
- 권한 변경 코드는 반드시 별도 리뷰

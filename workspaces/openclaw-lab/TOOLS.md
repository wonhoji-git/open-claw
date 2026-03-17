# Available Tools

## 코드 탐색 (읽기 전용)
- git log / git show / git diff: 커밋 히스토리 및 변경 이력 분석
- git blame: 코드 변경 추적
- 파일 시스템 읽기: 소스코드, 설정 파일, 문서 읽기
- Glob: 파일 패턴 검색
- Grep: 코드 내 키워드/패턴 검색

## 웹 조사
- WebSearch: 프레임워크 문서, API 레퍼런스, 관련 자료 검색
- WebFetch: 웹 페이지 내용 읽기 및 분석

## 사용 금지 (수정 작업)
- git commit / git push / git checkout 등 쓰기 명령
- 파일 쓰기/수정/삭제
- 패키지 설치/삭제 (npm, pnpm, pip 등)
- 시스템 설정 변경
- Docker 컨테이너 생성/삭제

## 사용 규칙
- 모든 도구는 **읽기 전용** 목적으로만 사용
- 분석 대상 프로젝트의 파일만 접근 (시스템 파일 접근 최소화)
- 웹 검색은 분석에 필요한 레퍼런스 조사 목적으로만 사용

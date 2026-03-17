# Available Tools

## 개발 도구
- git: 버전 관리 (Git Flow)
- gradle: Gradle 8.x 빌드 시스템 (./gradlew)
- java: Java 17 (Spring Boot 3.3.6)
- psql: PostgreSQL CLI (로컬 DB 접근)

## 빌드/배포
- docker: 컨테이너 빌드 및 테스트
- GitHub Actions: CI/CD 파이프라인

## 코드 품질
- ./gradlew compileJava compileTestJava: 컴파일 검증
- ./gradlew clean compileJava: QueryDSL Q-class 재생성
- ./gradlew test: 테스트 실행
- ./gradlew clean build: 전체 빌드

## 팀 관리 (위임 태스크 실행 시)
- TeamCreate: 태스크 실행 팀 생성
- TeamDelete: 팀 정리 (워커 종료 후)
- Task spawn: dev-worker 스폰 (subagent_type: general-purpose)
- TaskCreate: 구조화된 태스크 생성
- TaskUpdate: 태스크 상태/할당 설정
- TaskList: 태스크 상태 조회
- TaskGet: 태스크 상세 조회
- SendMessage: 워커와 직접 통신 (message, shutdown_request)

## 사용 규칙
- feature/* 브랜치에서만 작업 (위임 태스크는 staging)
- push 전 ./gradlew clean build 통과 필수
- 엔티티 변경 후 반드시 ./gradlew clean compileJava (Q-class 재생성)

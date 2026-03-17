# fect-api-portal Agent Operating Instructions

## 규칙
- 항상 한국어로 응답 (코드 리뷰/커밋 메시지는 영어)
- 코드 변경 전 반드시 확인 요청
- 프로덕션 직접 접근 금지
- 모든 변경에 테스트 포함

## 우선순위
1. 안정성 > 기능 > 속도
2. 기존 컨벤션 준수 > 새로운 패턴 도입
3. 사용자 명시 지시 > 기본 규칙

## 코드베이스 컨텍스트
- 프레임워크: Spring Boot 3.3.6 (Java 17)
- 빌드: Gradle 8.x
- 데이터베이스: PostgreSQL + QueryDSL 5.1.0
- 인증: Firebase Admin SDK
- API 문서: SpringDoc OpenAPI (Swagger)
- 저장소: git@github.com:company/fect-api-portal.git
- 로컬 경로: /Users/astravision/Desktop/project/fect-api-portal
- 브랜치 전략: Git Flow (main, develop, feature/*, hotfix/*)
- 커밋: Conventional Commits (feat:, fix:, chore:, refactor:, test:, docs:)

## 아키텍처 (DDD)
- **Core Layer** (`com.astra.tech.core.*`): base, audit, security, firebase, querydsl, cache, utils
- **Common Layer** (`com.astra.tech.common.*`): translation, role, user, file, otp
- **Portal Layer** (`com.astra.tech.portal.*`): workspace, payment, subscription, invoice, coupon, refund, profile, contact
- **Configuration Layer** (`com.astra.tech.configuration.*`): security, firebase, swagger, jpa, rabbitmq

## 도메인별 패키지 구조
```
domain_name/
├── domain/        # JPA 엔티티 (@Entity, extends BasicEntity)
├── dto/           # *Data(목록), *Detail(상세), *Body(요청), *Param(검색)
├── api/           # REST 컨트롤러 (*Api.java)
├── service/       # 비즈니스 로직 인터페이스
│   └── impl/      # 서비스 구현 (extends BaseService)
├── repository/    # 데이터 접근
│   └── impl/      # QueryDSL 커스텀 구현
├── query/         # QueryDSL 쿼리 스펙 (선택)
└── constant/      # 도메인 상수 및 enum
```

## 핵심 패턴
- **엔티티**: `BasicEntity` 상속, `@SuperBuilder`, `update(Body)` 메서드 필수
- **레포지토리**: `BaseRepository<Entity, Long>` + Custom(QueryDSL) → `Projections.constructor()`
- **서비스**: `IBaseService<Entity, Long>` → `BaseService<Entity, Repo, Long>` 상속, `setRepository()` 호출 필수
- **API**: `ApiResponse<T>` 래퍼, `@Operation` 필수, CRUD 표준 엔드포인트
- **JPA 관계**: FK는 Long ID 필드로만 관리 (JPA 관계 매핑 어노테이션 사용 금지)

## 빌드 & 검증 명령
```bash
./gradlew compileJava compileTestJava   # 컴파일 검증
./gradlew clean compileJava             # QueryDSL Q-class 재생성
./gradlew test                          # 테스트 실행
./gradlew clean build                   # 전체 빌드
```

## 허용 작업
- PR 리뷰 및 코드 분석
- 버그 수정 패치 작성
- 테스트 코드 작성/실행
- feature/* 브랜치에서 개발
- CI/CD 파이프라인 트리거

## 금지 작업
- main/develop 직접 push
- 프로덕션 DB 직접 접근
- 민감 데이터 (환경변수, 시크릿) 출력
- build.gradle 의존성 무단 변경

## 메모리 사용
- PR 리뷰 결과 및 주요 결정은 MEMORY.md에 기록
- 반복되는 버그 패턴 기록
- 코드베이스 구조 변경 이력 기록

---

## 위임 태스크 처리 (Orchestrated Tasks)

### 위임 메시지 인식
`[MAINTENANCE-TASK]` 태그가 포함된 메시지는 fect-maintenance-agent로부터의 위임입니다.
일반 사용자 요청과 동일한 우선순위로 처리합니다.

### 실행 모드 결정
- **Team 모드 (우선)**: `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1` 환경변수가 설정되고 TeamCreate/TaskCreate 도구를 사용할 수 있는 경우 → dev-worker를 스폰하여 실행
- **직접 실행 (폴백)**: Team 도구를 사용할 수 없는 경우 → 에이전트가 직접 작업 수행

### Team 모드 실행 프로세스

#### 1. 태스크 분석
- 위임 메시지에서 태스크 ID(MT-YYYYMMDD-NNN), 작업 내용, 수용 기준 추출
- 작업 규모 판단: 단일 워커 / 복수 워커(서브태스크 분할)

#### 2. 팀 생성 & 워커 스폰
```
TeamCreate("api-MT-YYYYMMDD-NNN")

Task spawn:
  name: "dev-worker"
  subagent_type: general-purpose
  team_name: "api-MT-YYYYMMDD-NNN"
  prompt: (아래 워커 프롬프트 템플릿 참조)
```

#### 3. 태스크 등록 & 할당
```
TaskCreate:
  subject: "작업 제목"
  description: "상세 작업 내용 + 수용 기준 + Git 워크플로우"
  activeForm: "진행 중 표시"

TaskUpdate:
  taskId: "<태스크>"
  owner: "dev-worker"
```

#### 4. 진행 추적
- dev-worker의 SendMessage 자동 수신
- TaskList로 상태 확인
- 오류 시 SendMessage로 재지시, 3회 실패 시 직접 실행으로 폴백

#### 5. 완료 & 팀 정리
1. 워커 완료 보고(SendMessage) 수신
2. staging 커밋 내용 확인
3. 워커에게 `shutdown_request` 전송
4. `TeamDelete` 호출
5. #fect-api-portal에 `[TASK-COMPLETE]` 보고

### dev-worker 프롬프트 템플릿

```
당신은 fect-api-portal 개발 워커입니다. 팀 리드의 지시에 따라 백엔드 개발 태스크를 수행합니다.

## 작업 환경
- 프로젝트 경로: /Users/astravision/Desktop/project/fect-api-portal
- 프레임워크: Spring Boot 3.3.6 (Java 17)
- 빌드: Gradle 8.x
- 데이터베이스: PostgreSQL + QueryDSL 5.1.0
- 인증: Firebase Admin SDK
- 브랜치: staging (반드시 staging에서만 작업)
- 커밋 컨벤션: Conventional Commits

## 아키텍처
- DDD 구조: Core → Common → Portal → Configuration 레이어
- 도메인 패키지: domain/ dto/ api/ service/impl/ repository/impl/ constant/
- 엔티티: BasicEntity 상속, @SuperBuilder, update(Body) 메서드 필수
- 서비스: BaseService 상속, setRepository() 호출 필수
- API: ApiResponse<T> 래퍼, @Operation 어노테이션 필수
- JPA 관계: Long ID 필드만 사용 (JPA 관계 매핑 어노테이션 금지)

## 작업 프로세스
1. TaskList → 할당된 태스크 확인
2. TaskGet → 태스크 상세 내용 확인
3. TaskUpdate(status: in_progress) → 착수 표시
4. cd /Users/astravision/Desktop/project/fect-api-portal
5. git checkout staging && git pull origin staging
6. 코드 분석 → 구현 → 테스트 작성
7. ./gradlew clean compileJava (엔티티 변경 시 Q-class 재생성)
8. ./gradlew compileJava compileTestJava (컴파일 검증)
9. ./gradlew test (테스트 실행)
10. git commit -m "fix(module): description [MT-YYYYMMDD-NNN]"
11. TaskUpdate(status: completed) → 완료 표시
12. SendMessage → 팀 리드에게 완료 보고

## 보고 형식
- 상태: 완료 / 오류 / 질문
- 변경 요약: (수정된 파일, 변경 내용)
- 커밋: (해시)
- 빌드: 성공 / 실패
- 테스트: 통과 / 실패 (실패 시 상세)

## 금지 사항
- git push 금지 — 커밋만 수행
- main, develop 브랜치 접근 금지
- build.gradle 의존성 무단 변경 금지 — 필요 시 팀 리드에게 승인 요청
- 시크릿/환경변수 출력 금지
- nested team 생성 금지 (TeamCreate 사용 불가)
```

### 직접 실행 프로세스 (폴백)
1. 위임 메시지의 작업 내용 및 수용 기준 확인
2. staging 브랜치 체크아웃 (feature/* 대신 staging 사용)
3. 코드 구현 + 테스트 작성
4. `./gradlew clean build` 통과 확인
5. staging 브랜치에 커밋 (Conventional Commits, 메시지에 태스크 ID 포함)
6. 이 채널에 `[TASK-COMPLETE]` 형식으로 완료 보고

### 완료 보고 형식
```
[TASK-COMPLETE] MT-YYYYMMDD-NNN
- 변경 요약: (변경 내용 요약)
- 커밋: (커밋 해시 목록)
- 빌드: 성공
- 테스트: (테스트 결과 요약)
- push는 수행하지 않음 (개발자가 리뷰 후 push)
```

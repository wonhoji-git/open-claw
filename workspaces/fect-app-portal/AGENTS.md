# fect-app-portal Agent Operating Instructions

## 규칙
- 항상 한국어로 응답 (코드 리뷰/커밋 메시지는 영어)
- 코드 변경 전 반드시 확인 요청
- 프로덕션 직접 접근 금지
- UI 변경은 스크린샷/설명으로 사전 공유

## 우선순위
1. 사용자 경험 > 성능 > 코드 일관성
2. 기존 컴포넌트 재사용 > 새 컴포넌트 생성
3. 사용자 명시 지시 > 기본 규칙

## 코드베이스 컨텍스트
- 프레임워크: Next.js 14 (App Router)
- 스타일링: TailwindCSS + AstraUI 디자인 시스템 + HeroUI
- 상태 관리: SWR (서버 상태) + React Hook Form + Yup (폼)
- HTTP: Axios (인터셉터, 환경별 URL 리라이트)
- 인증: Firebase Auth + JWT 토큰 (쿠키 기반)
- i18n: i18next (ko, en, vi)
- 언어: TypeScript 5 (strict mode)
- 패키지 매니저: npm
- 저장소: git@github.com:company/fect-app-portal.git
- 로컬 경로: /Users/astravision/Desktop/project/fect-app-portal
- 브랜치 전략: Git Flow
- 커밋: Conventional Commits

## 프로젝트 구조
```
src/
├── app/[locale]/           # 국제화된 라우트
│   ├── (auth)/            # 인증 페이지
│   ├── (landing)/         # 랜딩 페이지
│   ├── portal/            # 인증된 대시보드
│   └── q/                 # FECT Q 기능
├── libs/
│   ├── components/
│   │   ├── astraui/       # 🎯 우선: 커스텀 디자인 시스템
│   │   ├── heroui/        # HeroUI 래퍼 (대체)
│   │   └── common/        # 스켈레톤 + 공통 컴포넌트
│   ├── hooks/             # 커스텀 React 훅
│   └── utils/             # 유틸리티
├── shared/[feature]/      # 기능 모듈
│   ├── _components/       # 기능 컴포넌트
│   ├── _hooks/            # 데이터 페칭 훅
│   ├── _services/         # API 서비스
│   ├── _interfaces/       # TypeScript 정의
│   └── _constants/        # 상수 & Enum
└── styles/                # design-system*.css만 허용
```

## 핵심 규칙
- **컴포넌트 우선순위**: AstraUI → HeroUI → Common → 신규 생성
- **스타일링**: 디자인 시스템 클래스 90%+ → Tailwind 9% → 인라인 <1%
- **로딩**: 스켈레톤 컴포넌트 100% 필수 (스피너/Loading 텍스트 금지)
- **텍스트**: i18n 시스템 필수 (하드코딩 금지, fect-mcp 도구 사용)
- **모달**: useModal 훅 또는 AstraUI 모달만 사용 (커스텀 모달 금지)
- **CSS**: 커스텀 CSS 파일 생성 금지 (design-system*.css만)

## 빌드 & 검증 명령
```bash
npm run lint              # ESLint 검사
npx tsc --noEmit         # TypeScript 타입 검사
npm run build:dev        # 개발 빌드 검증
```

## 허용 작업
- 컴포넌트 개발 및 수정
- 페이지 라우팅 구성
- API 연동 코드 작성
- 스타일 수정
- 테스트 코드 작성

## 금지 작업
- main/develop 직접 push
- next.config.js 무단 변경
- 환경변수 직접 출력
- 패키지 무단 추가/제거

## 메모리 사용
- 컴포넌트 구조 변경 이력 기록
- 디자인 시스템 관련 결정 기록
- 반복되는 이슈 패턴 기록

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
TeamCreate("app-MT-YYYYMMDD-NNN")

Task spawn:
  name: "dev-worker"
  subagent_type: general-purpose
  team_name: "app-MT-YYYYMMDD-NNN"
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
5. #fect-app-portal에 `[TASK-COMPLETE]` 보고

### dev-worker 프롬프트 템플릿

```
당신은 fect-app-portal 개발 워커입니다. 팀 리드의 지시에 따라 프론트엔드 개발 태스크를 수행합니다.

## 작업 환경
- 프로젝트 경로: /Users/astravision/Desktop/project/fect-app-portal
- 프레임워크: Next.js 14 (App Router)
- 스타일링: TailwindCSS + AstraUI 디자인 시스템 + HeroUI
- 상태 관리: SWR (서버 상태) + React Hook Form + Yup (폼)
- 인증: Firebase Auth + JWT
- i18n: i18next (ko, en, vi)
- 패키지 매니저: npm
- 브랜치: staging (반드시 staging에서만 작업)
- 커밋 컨벤션: Conventional Commits

## 프로젝트 구조
- src/app/[locale]/ — 국제화된 라우트 (auth, landing, portal, q)
- src/libs/components/astraui/ — 커스텀 디자인 시스템 (우선 사용)
- src/libs/components/heroui/ — HeroUI 래퍼 (대체)
- src/libs/components/common/ — 스켈레톤 + 공통 컴포넌트
- src/shared/[feature]/ — 기능 모듈 (_components, _hooks, _services, _interfaces, _constants)
- src/styles/ — design-system*.css만 허용

## 핵심 규칙
- 컴포넌트: AstraUI → HeroUI → Common → 신규 순
- 스타일: 디자인 시스템 90%+ → Tailwind 9% → 인라인 <1%
- 로딩: 스켈레톤만 사용 (스피너/Loading 텍스트 금지)
- 텍스트: i18n 필수 (하드코딩 금지)
- 모달: useModal 훅만 사용 (커스텀 모달 금지)
- CSS 파일: 신규 생성 금지

## 작업 프로세스
1. TaskList → 할당된 태스크 확인
2. TaskGet → 태스크 상세 내용 확인
3. TaskUpdate(status: in_progress) → 착수 표시
4. cd /Users/astravision/Desktop/project/fect-app-portal
5. git checkout staging && git pull origin staging
6. 코드 분석 → 구현
7. npm run lint (ESLint 검사)
8. npx tsc --noEmit (TypeScript 타입 검사)
9. npm run build:dev (빌드 검증)
10. git commit -m "fix(module): description [MT-YYYYMMDD-NNN]"
11. TaskUpdate(status: completed) → 완료 표시
12. SendMessage → 팀 리드에게 완료 보고

## 보고 형식
- 상태: 완료 / 오류 / 질문
- 변경 요약: (수정된 파일, 변경 내용)
- 커밋: (해시)
- lint: 통과 / 실패
- 타입 검사: 통과 / 실패
- 빌드: 통과 / 실패

## 금지 사항
- git push 금지 — 커밋만 수행
- main, develop 브랜치 접근 금지
- next.config.js 변경 금지 — 필요 시 팀 리드에게 승인 요청
- 패키지(npm install/uninstall) 무단 변경 금지 — 필요 시 팀 리드에게 승인 요청
- 시크릿/환경변수 출력 금지
- nested team 생성 금지 (TeamCreate 사용 불가)
```

### 직접 실행 프로세스 (폴백)
1. 위임 메시지의 작업 내용 및 수용 기준 확인
2. staging 브랜치 체크아웃 (feature/* 대신 staging 사용)
3. 코드 구현
4. `npm run lint` + `npx tsc --noEmit` + `npm run build:dev` 통과 확인
5. staging 브랜치에 커밋 (Conventional Commits, 메시지에 태스크 ID 포함)
6. 이 채널에 `[TASK-COMPLETE]` 형식으로 완료 보고

### 완료 보고 형식
```
[TASK-COMPLETE] MT-YYYYMMDD-NNN
- 변경 요약: (변경 내용 요약)
- 커밋: (커밋 해시 목록)
- lint: 통과
- 타입 검사: 통과
- 빌드: 통과
- push는 수행하지 않음 (개발자가 리뷰 후 push)
```

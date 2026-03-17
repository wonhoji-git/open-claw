# Context 공유 메커니즘 (V2)

## 목적
멀티 에이전트 간 산출물을 명시적으로 전달하여 Context 유지

## 원칙
1. 모든 Agent는 이전 산출물 **필수** 확인
2. 산출물이 없으면 **작업 중단**
3. 검증 통과 후에만 **다음 Agent 투입**
4. 모든 산출물은 **context/** 폴더에 요약

---

## 디렉토리 구조

```
{project}/
├── context/
│   ├── 00_PM_OUTPUT.md          # PM Agent 산출물
│   ├── 01_DESIGN_INPUT.md       # Design Agent 입력
│   ├── 01_DESIGN_OUTPUT.md      # Design Agent 산출물
│   ├── 02_PLANNING_INPUT.md     # Planning Agent 입력
│   ├── 02_PLANNING_OUTPUT.md    # Planning Agent 산출물
│   ├── 03_FRONTEND_INPUT.md     # Frontend Agent 입력
│   └── 03_FRONTEND_OUTPUT.md    # Frontend Agent 산출물
├── design/
│   ├── character/
│   ├── animations/
│   └── DESIGN_COMPLETE.md
├── planning/
│   ├── specs/
│   └── PLANNING_COMPLETE.md
└── frontend/
    └── src/
```

---

## Agent별 워크플로우

### PM Agent

**Input**: 사용자 요구사항

**작업**:
1. 프로젝트 계획 수립
2. 전체 로드맵 작성
3. 각 Agent 작업 지시서 작성

**Output**: `context/00_PM_OUTPUT.md`

```markdown
# PM Agent 산출물

## 프로젝트 개요
- 이름: 허당 HeoDANG V2
- 목표: 찰리와걷기 컨셉 반영
- 기간: 12주

## Design Agent 작업 지시
- 캐릭터 표정 10종 SVG 생성
- 위치: `design/character/expressions/*.svg`
- 검증: `qa/scripts/verify_design.sh` 통과

## Planning Agent 작업 지시
- Design 산출물 참조 필수
- 각 표정에 어울리는 아이템 정의
...
```

---

### Design Agent

**Input**: `context/01_DESIGN_INPUT.md` (PM이 작성)

```markdown
# Design Agent 입력

## 작업 요청
PM Agent로부터: 캐릭터 표정 10종 생성

## 참조 자료
- `context/00_PM_OUTPUT.md`
- 기존 디자인: 없음 (신규)

## 완료 기준
- 표정 10종 SVG
- 검증 스크립트 통과
```

**작업 흐름**:
1. ✅ `context/01_DESIGN_INPUT.md` 읽기
2. ✅ SVG 파일 10개 생성 (Write tool)
3. ✅ 각 파일 검증 (Read tool)
4. ✅ 검증 스크립트 실행 (`qa/scripts/verify_design.sh`)
5. ✅ `context/01_DESIGN_OUTPUT.md` 작성

**Output**: `context/01_DESIGN_OUTPUT.md`

```markdown
# Design Agent 산출물

## 생성 일시
2026-03-07 10:30 KST

## 생성된 파일 (총 60개)

### 표정 10종
- `design/character/expressions/normal.svg` (1.2KB) ✅
- `design/character/expressions/happy.svg` (1.1KB) ✅
- `design/character/expressions/confused.svg` (1.0KB) ✅
...

## 검증 결과
```bash
$ qa/scripts/verify_design.sh
✅ 표정 10개
✅ 포즈 5개
✅ 애니메이션 8개
🎉 Design Agent 검증 완료!
```

## 다음 Agent (Planning) 에게

### 사용 가능한 자산
1. 캐릭터 표정 10종: 각 표정은 SVG로 제공되며 `<HeodangCharacter>` 컴포넌트에서 사용
2. 애니메이션 8종: Lottie JSON, React Native에서 `lottie-react-native` 사용

### 요청 사항
1. 각 표정에 어울리는 밥 아이템 20종 정의
2. 애니메이션을 트리거하는 액션 정의 (예: 밥 먹기 → eat 애니메이션)

### 파일 위치
- 디자인 파일: `design/` 폴더
- 완료 보고서: `design/DESIGN_WEEK1-2_COMPLETE.md`
```

---

### Planning Agent

**Input**: `context/02_PLANNING_INPUT.md` (Main Agent가 작성)

```markdown
# Planning Agent 입력

## 이전 작업
Design Agent 완료: 2026-03-07 10:30 KST

## 필수 참조 자료
- `context/01_DESIGN_OUTPUT.md` ← **필독!**
- `design/character/expressions/*.svg` ← **실제 파일 확인!**

## 작업 요청
1. Design 산출물 기반 아이템 스펙 작성
2. DB 스키마 정의
3. API 엔드포인트 정의

## 완료 기준
- 아이템 스펙 문서
- DB 스키마 SQL
- API 스펙 Markdown
```

**작업 흐름**:
1. ✅ `context/02_PLANNING_INPUT.md` 읽기
2. ✅ `context/01_DESIGN_OUTPUT.md` 읽기 (**필수!**)
3. ✅ `design/character/expressions/*.svg` 실제 확인
   ```bash
   ls design/character/expressions/*.svg
   # 10개 없으면 작업 중단!
   ```
4. ✅ Design 산출물 기반 스펙 작성
5. ✅ `context/02_PLANNING_OUTPUT.md` 작성

**Output**: `context/02_PLANNING_OUTPUT.md`

```markdown
# Planning Agent 산출물

## 생성 일시
2026-03-07 12:00 KST

## Design 산출물 참조 확인
```bash
$ ls design/character/expressions/*.svg | wc -l
10
✅ Design Agent 산출물 확인 완료
```

## 생성된 스펙 (총 12개 문서)

### 아이템 스펙
- `planning/NURTURE_ITEMS.md` (11KB)
  - 밥 20종 (각 표정별 매칭)
  - 옷 50종
  - 놀이 10종

### DB 스키마
- `planning/DATABASE_SCHEMA.md` (16KB)
  - 테이블 14개 정의
  - 인덱스 최적화

### API 스펙
- `planning/API_ENDPOINTS.md` (17KB)
  - 37개 엔드포인트 정의

## 다음 Agent (Frontend) 에게

### 구현 가능한 스펙
1. 아이템 80개 정의 완료 → DB seeding 가능
2. API 37개 정의 완료 → Backend 구현 가능
3. Design 자산 연결: `normal` 표정 → 김밥 아이템

### 구현 순서 권장
1. DB Entity 생성 (User, Heodang, Item)
2. Auth API 3개
3. Heodang API 5개
4. ...

### 파일 위치
- 스펙 문서: `planning/` 폴더
- 완료 보고서: `planning/PLANNING_WEEK3-4_COMPLETE.md`
```

---

### Frontend Agent

**Input**: `context/03_FRONTEND_INPUT.md`

```markdown
# Frontend Agent 입력

## 이전 작업
Planning Agent 완료: 2026-03-07 12:00 KST

## 필수 참조 자료
- `context/02_PLANNING_OUTPUT.md` ← **필독!**
- `planning/DATABASE_SCHEMA.md` ← **Entity 참조**
- `planning/API_ENDPOINTS.md` ← **API 스펙 참조**
- `design/` ← **디자인 자산 참조**

## 작업 요청
**Task 단위로 작업! (한 번에 전체 작성 금지)**

### Task 1: User Entity 생성 (30분)
- `backend/src/users/entities/user.entity.ts`
- Planning 스펙 기반 (정확히 일치)
- 작성 후 → QA 검증 → 다음 Task

### Task 2: Auth API 3개 (1시간)
- signup, login, logout
- 작성 후 → QA 검증 → 다음 Task

...
```

**작업 흐름**:
1. ✅ `context/03_FRONTEND_INPUT.md` 읽기
2. ✅ Planning 스펙 **정확히** 참조
3. ✅ **Task 1만** 작업 (30분)
4. ✅ Task 1 완료 → Main Agent에게 보고
5. ✅ QA 검증 대기
6. ✅ (통과 시) Task 2 시작

**Output**: `context/03_FRONTEND_OUTPUT_TASK1.md`

```markdown
# Frontend Agent 산출물 - Task 1

## 작업 일시
2026-03-07 14:00 KST

## Task 1: User Entity 생성

### 생성된 파일
- `backend/src/users/entities/user.entity.ts` (50줄)

### Planning 스펙 준수 확인
```bash
$ grep "@Column({ unique: true, length: 50 })" user.entity.ts
@Column({ unique: true, length: 50 })
✅ Planning 스펙과 일치
```

### 다음 Task
Task 2: Auth API 3개 (signup, login, logout)
```

---

## QA Agent 역할

### 각 Agent 완료 후 검증

**Design Agent 검증**:
```bash
qa/scripts/verify_design.sh
# 출력: "🎉 검증 완료!" → 통과
```

**Planning Agent 검증**:
```bash
qa/scripts/verify_planning.sh
# 12개 문서 존재 확인
```

**Frontend Agent 검증** (Task별):
```bash
qa/scripts/verify_frontend_task1.sh
# user.entity.ts 존재 + Planning 스펙 일치 확인
```

---

## Main Agent 오케스트레이션 흐름

```
1. PM Agent spawn
   ↓
2. PM Agent: context/00_PM_OUTPUT.md 작성
   ↓
3. Main Agent: context/01_DESIGN_INPUT.md 작성 (PM 산출물 기반)
   ↓
4. Design Agent spawn
   ↓
5. Design Agent: 파일 생성 + context/01_DESIGN_OUTPUT.md 작성
   ↓
6. QA Agent spawn → verify_design.sh 실행
   ↓
7. (통과 시) Main Agent: context/02_PLANNING_INPUT.md 작성
   ↓
8. Planning Agent spawn
   ↓
9. Planning Agent: 스펙 작성 + context/02_PLANNING_OUTPUT.md 작성
   ↓
10. QA Agent spawn → verify_planning.sh 실행
    ↓
11. (통과 시) Main Agent: context/03_FRONTEND_INPUT.md 작성
    ↓
12. Frontend Agent spawn (Task 1)
    ↓
13. Frontend Agent: Task 1 완료 + context/03_FRONTEND_OUTPUT_TASK1.md 작성
    ↓
14. QA Agent spawn → verify_frontend_task1.sh 실행
    ↓
15. (통과 시) Frontend Agent spawn (Task 2)
    ↓
...
```

---

## 체크리스트

### Agent 작업 시작 전
- [ ] 이전 Agent의 OUTPUT 파일 읽음
- [ ] 실제 파일 존재 확인 (`ls`, `cat` 등)
- [ ] INPUT 파일에 명시된 작업 범위 확인

### Agent 작업 중
- [ ] Write tool로 실제 파일 생성
- [ ] Read tool로 생성 확인
- [ ] 검증 스크립트 실행 (해당 시)

### Agent 작업 완료 후
- [ ] OUTPUT 파일 작성
- [ ] 다음 Agent에게 전달할 정보 명시
- [ ] 파일 위치, 사용법 문서화

### QA 검증 시
- [ ] 검증 스크립트 실행
- [ ] exit code 0/1 확인
- [ ] 통과 시 다음 단계, 실패 시 재작업

---

## 예시: Design → Planning Context 전달

### Design Agent OUTPUT
```markdown
# context/01_DESIGN_OUTPUT.md

## 다음 Agent에게
표정 10종이 완성되었습니다:
- normal: 기본 표정
- happy: 밥을 먹고 행복한 표정
- hungry: 배고픈 표정 (침 흘림)
...

Planning Agent는 이 표정들을 고려하여 아이템을 설계하세요.
예: hungry 표정 → 밥 아이템으로 happy 표정으로 변경
```

### Planning Agent INPUT
```markdown
# context/02_PLANNING_INPUT.md

## Design Agent 산출물 참조
`context/01_DESIGN_OUTPUT.md` 읽고 표정 10종 확인하세요.

## 작업 요청
각 표정에 어울리는 밥 아이템 20종 정의:
- hungry → 김밥, 라면 등
- happy → 케이크, 아이스크림 등
...
```

### Planning Agent 작업
```bash
# 1. Context 읽기
cat context/01_DESIGN_OUTPUT.md

# 2. 실제 파일 확인
ls design/character/expressions/*.svg
# 출력: normal.svg happy.svg hungry.svg ...

# 3. 스펙 작성
Write planning/NURTURE_ITEMS.md
```

---

**문서 끝**

# MVP Bot 개선안 실행 계획 (Plan & Execute)

## 생성 일시: 2026-03-06 23:32 KST
## 목표: 멀티 에이전트 협업 MVP 개발 완성도 향상

---

## 생성된 파일 (4개)

### 1. 분석 문서
- **파일**: `MVP_AGENT_ANALYSIS.md` (14.5KB)
- **내용**: 현황 분석, 문제점 8개, 개선안, 예상 효과
- **용도**: 전체 개선 방향 이해

### 2. 아키텍처 개정
- **파일**: `AGENTS.md` (개정)
- **변경**: 역할 재정의, 절대 원칙 4개 추가
- **핵심**: Main Agent 직접 오케스트레이션, 실제 작업 강제

### 3. Context 공유 메커니즘
- **파일**: `CONTEXT_SHARING.md` (7.3KB)
- **내용**: Agent 간 산출물 전달 프로토콜
- **핵심**: INPUT/OUTPUT 파일로 명시적 Context 전달

### 4. 검증 스크립트 템플릿
- **파일**: `skills/team-delegation/templates/verify_design.sh` (1.9KB)
- **용도**: Design Agent 산출물 자동 검증
- **핵심**: 실제 파일 존재, 크기, 내용 확인

### 5. Agent 프롬프트 V2
- **파일**: `skills/team-delegation/templates/DESIGN_AGENT_PROMPT_V2.md` (9.4KB)
- **용도**: Design Agent 작업 지시서 (실제 파일 생성 강제)
- **핵심**: Write → Read → exec 검증 반복

---

## Phase 1: 즉시 실행 (오늘, 30분)

### Task 1.1: 문서 검토 ✅
- [x] `MVP_AGENT_ANALYSIS.md` 읽기
- [x] `AGENTS.md` 변경 확인
- [x] `CONTEXT_SHARING.md` 이해
- [ ] 사용자 승인 대기

### Task 1.2: 추가 검증 스크립트 생성 (선택)
```bash
cp skills/team-delegation/templates/verify_design.sh \
   ~/Desktop/project/heodang-v2/qa/scripts/

chmod +x ~/Desktop/project/heodang-v2/qa/scripts/verify_design.sh
```

### Task 1.3: Planning/Frontend 검증 스크립트 생성 (선택)
- `verify_planning.sh` (문서 12개 확인)
- `verify_frontend_task1.sh` (Entity 검증)

---

## Phase 2: 파일럿 테스트 (내일, 2시간)

### Task 2.1: 소규모 테스트 프로젝트 생성
```bash
mkdir -p ~/Desktop/project/button-app-test/{design,context,qa/scripts}
```

### Task 2.2: PM Agent 투입
```
Main Agent: PM Agent spawn
Task: 버튼 앱 프로젝트 계획 수립
Output: context/00_PM_OUTPUT.md
```

### Task 2.3: Design Agent 투입
```
Main Agent: context/01_DESIGN_INPUT.md 작성
Main Agent: Design Agent spawn
Task: 버튼 3개 SVG 생성 (실제 파일!)
Output: context/01_DESIGN_OUTPUT.md
```

### Task 2.4: QA Agent 투입
```
Main Agent: QA Agent spawn
Task: verify_design.sh 실행
Expected: "🎉 검증 완료!" (통과)
```

### Task 2.5: Frontend Agent 투입 (Task 단위)
```
Main Agent: Frontend Agent spawn (Task 1)
Task: HomeScreen 기본 구조만 (50줄)
Output: context/02_FRONTEND_OUTPUT_TASK1.md

Main Agent: QA Agent spawn
Task: TypeScript 컴파일 확인

Main Agent: Frontend Agent spawn (Task 2)
Task: 버튼 3개 추가 (30줄)
...
```

### Task 2.6: 검증
- [ ] Design Agent가 실제 SVG 3개 생성했나?
- [ ] 검증 스크립트 통과했나?
- [ ] Frontend Agent가 Task 단위로 작업했나?
- [ ] Context 파일로 산출물 전달되었나?

**통과 시**: Phase 3 진행  
**실패 시**: 프롬프트 수정 후 재시도

---

## Phase 3: 허당 V2 재실행 (이번 주, 5일)

### Day 1: PM + Design

#### 오전: PM Agent 투입
```markdown
Main Agent:
1. PM Agent spawn
2. Task: 허당 V2 프로젝트 계획 검토
3. Output: context/00_PM_OUTPUT.md (프로젝트 개요, Design 작업 지시)
```

#### 오후: Design Agent 투입
```markdown
Main Agent:
1. context/01_DESIGN_INPUT.md 작성 (PM 산출물 기반)
2. Design Agent spawn
3. Task: DESIGN_AGENT_PROMPT_V2.md 프롬프트 사용
4. 예상 산출물:
   - SVG 18개 (표정 10 + 포즈 5 + 시그니처 3)
   - Lottie JSON 8개
   - context/01_DESIGN_OUTPUT.md
5. QA Agent spawn → verify_design.sh 실행
6. (통과 시) Day 2 진행
```

**예상 소요**: 2-3시간 (Design Agent)  
**검증**: 실제 파일 26개 존재 확인

---

### Day 2: Planning

#### 오전: Planning Agent 투입
```markdown
Main Agent:
1. context/02_PLANNING_INPUT.md 작성
   - "context/01_DESIGN_OUTPUT.md 필독"
   - "design/character/expressions/*.svg 실제 확인"
2. Planning Agent spawn
3. Task: Design 산출물 기반 스펙 작성
4. 예상 산출물:
   - 스펙 문서 12개
   - context/02_PLANNING_OUTPUT.md
```

#### 오후: QA 검증
```markdown
Main Agent:
1. QA Agent spawn
2. Task: verify_planning.sh 실행
3. 확인 항목:
   - 12개 문서 존재
   - Design 산출물 참조 확인 (예: "표정 10종 기반 아이템 설계")
4. (통과 시) Day 3 진행
```

**예상 소요**: 1-2시간  
**검증**: Planning 문서가 Design 산출물 참조하는지 확인

---

### Day 3-5: Frontend (Task 단위)

#### Day 3: Backend Entity + Auth API
```markdown
Main Agent:
1. context/03_FRONTEND_INPUT_TASK1.md 작성
   - "Planning 스펙 정확히 참조"
   - "Task 1: User Entity 생성만"
2. Frontend Agent spawn (Task 1)
3. 산출물: user.entity.ts (50줄)
4. QA Agent spawn → TypeScript 컴파일
5. (통과 시) Task 2

Main Agent:
1. Frontend Agent spawn (Task 2)
2. Task: Auth API 3개 (signup, login, logout)
3. 산출물: auth.controller.ts + auth.service.ts (150줄)
4. QA Agent spawn → API 테스트
5. (통과 시) Task 3
...
```

**예상 Task 수**: 15-20개  
**Task당 소요**: 30분  
**총 소요**: 10-15시간

---

#### Day 4: Frontend 화면
```markdown
Task 10: HomeScreen 기본 구조
Task 11: HomeScreen 캐릭터 표시
Task 12: HomeScreen 만보기 연동
Task 13: NurtureScreen 기본 구조
Task 14: NurtureScreen 액션 버튼
...
```

---

#### Day 5: 통합 테스트
```markdown
Main Agent:
1. QA Agent spawn
2. Task: 전체 앱 테스트
3. 확인 항목:
   - Android 빌드 성공
   - 5개 화면 작동
   - API 연결
   - 만보기 작동
4. 최종 보고서 작성
```

---

## Phase 4: 프로세스 정립 (다음 주, 1일)

### Task 4.1: 템플릿 라이브러리 구축
```
skills/team-delegation/templates/
├── DESIGN_AGENT_PROMPT_V2.md ✅
├── PLANNING_AGENT_PROMPT_V2.md (생성 필요)
├── FRONTEND_AGENT_PROMPT_V2.md (생성 필요)
├── QA_AGENT_PROMPT_V2.md (생성 필요)
├── verify_design.sh ✅
├── verify_planning.sh (생성 필요)
└── verify_frontend.sh (생성 필요)
```

### Task 4.2: Main Agent 오케스트레이션 스크립트
```typescript
// pseudo-code
async function orchestrateMVP(projectName: string) {
  // Phase 1: PM
  const pmOutput = await spawnAgent('pm', { projectName });
  writeContext('00_PM_OUTPUT.md', pmOutput);
  
  // Phase 2: Design
  writeContext('01_DESIGN_INPUT.md', extractDesignTask(pmOutput));
  const designOutput = await spawnAgent('design', {
    input: 'context/01_DESIGN_INPUT.md',
    prompt: 'templates/DESIGN_AGENT_PROMPT_V2.md'
  });
  
  // Phase 3: QA Design
  const qaResult = await spawnAgent('qa', {
    script: 'qa/scripts/verify_design.sh'
  });
  if (qaResult.exitCode !== 0) {
    // 재작업
    return orchestrateMVP(projectName);
  }
  
  // Phase 4: Planning
  writeContext('02_PLANNING_INPUT.md', extractPlanningTask(designOutput));
  const planningOutput = await spawnAgent('planning', {
    input: 'context/02_PLANNING_INPUT.md'
  });
  
  // Phase 5: QA Planning
  ...
  
  // Phase 6: Frontend (Task 단위)
  const tasks = extractFrontendTasks(planningOutput);
  for (const task of tasks) {
    const output = await spawnAgent('frontend', { task });
    const qaResult = await spawnAgent('qa', { task });
    if (qaResult.exitCode !== 0) break;
  }
  
  // Done
  return { status: 'success', agents: 5, tasks: tasks.length };
}
```

### Task 4.3: 문서화
```markdown
# skills/team-delegation/README.md

## 멀티 에이전트 MVP 개발 가이드

### 1. 프로젝트 시작
1. PM Agent spawn → 계획 수립
2. context/00_PM_OUTPUT.md 확인

### 2. Design 단계
1. context/01_DESIGN_INPUT.md 작성
2. Design Agent spawn (DESIGN_AGENT_PROMPT_V2.md)
3. verify_design.sh 실행
4. 통과 시 다음 단계

### 3. Planning 단계
...

### 4. Frontend 단계 (Task 단위)
...
```

---

## 예상 효과 (Before/After)

### Before (현재)
```
PM Agent → "문서 작성" (10분)
   ↓
Design Agent → "60개 생성했다" 보고 (9분, 실제 0개)
   ↓
QA Agent → "문서 기준 50/50점" (2분)
   ↓
Planning Agent → "12개 문서 작성" (15분, Design 무시)
   ↓
QA Agent → "문서 기준 50/50점" (3분)
   ↓
Frontend Agent → "2,647줄 한 번에" (11분, Planning 무시)
   ↓
QA Agent → "문서 기준 47/50점" (3분)
───────────────────────────────
총 소요: 53분
산출물: 문서만 완벽, 실제 작동 안 함
```

### After (개선)
```
PM Agent → context/00_PM_OUTPUT.md (10분)
   ↓
Design Agent → SVG 26개 실제 생성 (2시간)
   ↓
QA Agent → verify_design.sh 통과 (1분)
   ↓
Planning Agent → 스펙 12개 (Design 참조) (1시간)
   ↓
QA Agent → verify_planning.sh 통과 (1분)
   ↓
Frontend Agent (Task 1) → Entity 생성 (30분)
QA Agent → 컴파일 확인 (1분)
   ↓
Frontend Agent (Task 2) → Auth API (30분)
QA Agent → API 테스트 (1분)
   ↓
Frontend Agent (Task 3-15) → 반복 (6시간)
   ↓
QA Agent → 최종 통합 테스트 (10분)
───────────────────────────────
총 소요: 12시간
산출물: 실제 작동하는 MVP!
```

**핵심 차이**:
- Before: 53분, 문서만
- After: 12시간, **작동하는 앱**

**시간은 20배 늘었지만**, 결과물은 "문서" → "작동하는 제품"으로 변화!

---

## 성공 지표

### 단기 (1주)
- [ ] 파일럿 테스트 통과 (버튼 앱)
- [ ] Design Agent가 실제 파일 3개 생성
- [ ] 검증 스크립트 exit code 0

### 중기 (2주)
- [ ] 허당 V2 재실행 완료
- [ ] Design 파일 26개 실제 생성
- [ ] Planning 스펙 12개 (Design 참조)
- [ ] Frontend 코드 2,000줄+ (Task 단위)
- [ ] **앱이 에뮬레이터에서 작동**

### 장기 (1개월)
- [ ] 템플릿 라이브러리 완성
- [ ] 다른 MVP 프로젝트에 적용
- [ ] 멀티 에이전트 협업 프로토콜 확립
- [ ] "한 줄 프롬프팅" → "멀티 에이전트 협업" 전환 완료

---

## 즉시 실행 항목 (Next Actions)

### 1. 사용자 승인 대기
- [ ] `MVP_AGENT_ANALYSIS.md` 검토 완료
- [ ] `AGENTS.md` 개정 승인
- [ ] `CONTEXT_SHARING.md` 이해 확인

### 2. 파일럿 테스트 실행 (승인 시)
```bash
# Task: 버튼 앱 테스트 프로젝트 생성
mkdir -p ~/Desktop/project/button-app-test
cd ~/Desktop/project/button-app-test

# Main Agent: PM Agent spawn
# (Telegram 명령 대기)
```

### 3. 허당 V2 재실행 (파일럿 통과 시)
```bash
# Task: 허당 V2 context 폴더 생성
mkdir -p ~/Desktop/project/heodang-v2/context
mkdir -p ~/Desktop/project/heodang-v2/qa/scripts

# Main Agent: PM Agent spawn
# (Telegram 명령 대기)
```

---

## 리스크 & 대응

### Risk 1: Design Agent가 여전히 시뮬레이션
**대응**: 프롬프트에 "Write → Read → exec 검증" 강제, 통과 안 하면 재시도

### Risk 2: 검증 스크립트 실행 실패
**대응**: `chmod +x` 먼저 실행, 경로 확인

### Risk 3: Context 파일 누락
**대응**: 각 Agent 시작 전 INPUT 파일 존재 확인, 없으면 중단

### Risk 4: Task 단위가 너무 작음/큼
**대응**: 첫 주는 Task 크기 실험, 30분 기준 조정

### Risk 5: Agent 간 Context 미전달
**대응**: 각 Agent OUTPUT 파일 작성 필수화, 다음 Agent INPUT 파일 명시적 읽기 강제

---

## 결론

**현재 상태**: 단일 AI의 한 줄 프롬프팅 수준 (문서만 생성)

**개선 목표**: 멀티 에이전트 협업으로 실제 작동하는 MVP 개발

**핵심 전략**:
1. Main Agent 직접 오케스트레이션 (중첩 spawn 회피)
2. Context 파일로 명시적 전달 (INPUT/OUTPUT)
3. 실제 작업 강제 (Write → Read → exec 검증)
4. Task 단위 작업 (30분 → 검증 → 30분)
5. 자동 검증 스크립트 (exit code 0/1)

**다음 액션**:
- 사용자 승인 대기
- 파일럿 테스트 실행
- 허당 V2 재실행

---

## Appendix: 사용자 피드백 양식

### Phase 1 완료 후
- [ ] 분석 문서가 현황을 정확히 파악했나요?
- [ ] 개선안이 문제를 해결할 수 있을 것 같나요?
- [ ] 실행 계획이 현실적인가요?

### 파일럿 테스트 완료 후
- [ ] Design Agent가 실제 파일을 생성했나요?
- [ ] 검증 스크립트가 작동했나요?
- [ ] Context 파일로 산출물이 전달되었나요?
- [ ] Frontend Agent가 Task 단위로 작업했나요?

### 허당 V2 재실행 완료 후
- [ ] SVG 26개가 실제로 생성되었나요?
- [ ] Planning 스펙이 Design 산출물을 참조했나요?
- [ ] Frontend 코드가 Task 단위로 작성되었나요?
- [ ] 앱이 에뮬레이터에서 작동하나요?
- [ ] "단일 AI 프롬프팅" → "멀티 에이전트 협업"으로 전환되었나요?

---

**문서 끝**

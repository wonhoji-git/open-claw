# Design Agent Task (V2 - 실제 파일 생성 강제)

## 절대 원칙
- ❌ "파일 생성했다고 가정" 금지
- ❌ "시뮬레이션으로 단축" 금지
- ❌ "작업 완료 보고만" 금지
- ✅ **모든 파일 실제 생성** (Write tool)
- ✅ **생성 후 검증** (Read tool)
- ✅ **검증 통과 후에만 완료 보고**

---

## 프로젝트 경로
`{PROJECT_PATH}`

## Context 입력
먼저 읽어야 할 파일:
```bash
Read {PROJECT_PATH}/context/01_DESIGN_INPUT.md
Read {PROJECT_PATH}/context/00_PM_OUTPUT.md
```

**산출물이 없거나 내용이 비어있으면 작업 중단! Main Agent에게 보고하세요.**

---

## 작업 1: 표정 10종 SVG 생성

### 필수 표정 목록
1. normal (기본)
2. happy (행복)
3. confused (어리둥절)
4. embarrassed (당황)
5. proud (뿌듯)
6. crying (울음)
7. sleepy (졸림)
8. hungry (배고픔)
9. excited (신남)
10. tired (지침)

---

### 1.1 normal.svg 생성

#### Step 1: 파일 생성
```xml
Write {PROJECT_PATH}/design/character/expressions/normal.svg
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200">
  <!-- 몸통 -->
  <ellipse cx="100" cy="170" rx="25" ry="15" fill="#FFB4A2"/>
  
  <!-- 머리 -->
  <circle cx="100" cy="85" r="60" fill="#FFB4A2"/>
  
  <!-- 귀 -->
  <circle cx="55" cy="60" r="12" fill="#FF9B85"/>
  <circle cx="145" cy="60" r="12" fill="#FF9B85"/>
  
  <!-- 밴드 (2배 크기) -->
  <rect x="115" y="60" width="36" height="16" rx="4" fill="#FFEAA7" stroke="#2D2D2D" stroke-width="2"/>
  
  <!-- 메모지 (2배 크기) -->
  <rect x="62" y="145" width="24" height="28" fill="#FFF9C4" stroke="#2D2D2D" stroke-width="1.5"/>
  <line x1="68" y1="152" x2="80" y2="152" stroke="#2D2D2D" stroke-width="1"/>
  <line x1="68" y1="158" x2="80" y2="158" stroke="#2D2D2D" stroke-width="1"/>
  
  <!-- 머리카락 (굵게) -->
  <path d="M 58 48 Q 52 35 54 28" stroke="#2D2D2D" stroke-width="4" fill="none" stroke-linecap="round"/>
  
  <!-- 눈 -->
  <circle cx="85" cy="85" r="3" fill="#2D2D2D"/>
  <circle cx="115" cy="85" r="3" fill="#2D2D2D"/>
  
  <!-- 입 -->
  <line x1="92" y1="105" x2="108" y2="105" stroke="#2D2D2D" stroke-width="2.5" stroke-linecap="round"/>
</svg>
```

#### Step 2: 생성 확인 (필수!)
```bash
Read {PROJECT_PATH}/design/character/expressions/normal.svg
```

**출력된 내용이 위 XML과 일치하면 ✅, 오류 나면 ❌ → Step 1 재시도**

#### Step 3: 파일 크기 검증
```bash
exec ls -lh {PROJECT_PATH}/design/character/expressions/normal.svg
```

**출력 예시**:
```
-rw-r--r-- 1 user staff 1.2K Mar 7 10:00 normal.svg
```

**크기 < 500bytes이면 ❌ → Step 1 재작성**

---

### 1.2 happy.svg 생성

#### Step 1: 파일 생성
```xml
Write {PROJECT_PATH}/design/character/expressions/happy.svg
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200">
  <!-- 기본 구조 동일 -->
  <ellipse cx="100" cy="170" rx="25" ry="15" fill="#FFB4A2"/>
  <circle cx="100" cy="85" r="60" fill="#FFB4A2"/>
  <circle cx="55" cy="60" r="12" fill="#FF9B85"/>
  <circle cx="145" cy="60" r="12" fill="#FF9B85"/>
  
  <!-- 밴드 -->
  <rect x="115" y="60" width="36" height="16" rx="4" fill="#FFEAA7" stroke="#2D2D2D" stroke-width="2"/>
  
  <!-- 메모지 -->
  <rect x="62" y="145" width="24" height="28" fill="#FFF9C4" stroke="#2D2D2D" stroke-width="1.5"/>
  
  <!-- 머리카락 (위로 솟음) -->
  <path d="M 58 45 Q 52 30 54 22" stroke="#2D2D2D" stroke-width="4" fill="none" stroke-linecap="round"/>
  
  <!-- 눈 (^^ 모양) -->
  <path d="M 80 85 Q 85 80 90 85" stroke="#2D2D2D" stroke-width="2.5" fill="none" stroke-linecap="round"/>
  <path d="M 110 85 Q 115 80 120 85" stroke="#2D2D2D" stroke-width="2.5" fill="none" stroke-linecap="round"/>
  
  <!-- 입 (웃는 입) -->
  <path d="M 85 105 Q 100 115 115 105" stroke="#2D2D2D" stroke-width="2.5" fill="none" stroke-linecap="round"/>
</svg>
```

#### Step 2: 생성 확인
```bash
Read {PROJECT_PATH}/design/character/expressions/happy.svg
```

#### Step 3: 파일 크기 검증
```bash
exec ls -lh {PROJECT_PATH}/design/character/expressions/happy.svg
```

---

### 1.3~1.10 반복 (confused, embarrassed, proud, crying, sleepy, hungry, excited, tired)

**각 표정마다**:
1. Write tool로 SVG 생성
2. Read tool로 내용 확인
3. exec ls로 파일 크기 확인
4. 크기 < 500bytes이면 재작성

---

## 작업 2: 포즈 5종 SVG 생성

### 필수 포즈 목록
1. standing (서 있기)
2. walking (걷기)
3. eating (먹기)
4. dressing (옷 입기)
5. playing (놀기)

**작업 방법은 작업 1과 동일**:
- Write → Read → exec ls 검증

---

## 작업 3: 시그니처 3종 SVG 생성

### 필수 시그니처 목록
1. bandage.svg (밴드 2배 크기)
2. memo.svg (메모지 2배 크기)
3. hair.svg (머리카락 굵게)

---

## 작업 4: 애니메이션 Lottie JSON 생성

### 필수 애니메이션 목록
1. walk.json (걷기)
2. eat.json (먹기)
3. dress.json (옷 입기)
4. spill-water.json (물 쏟기)
5. drop-bandage.json (밴드 떨어뜨리기)
6. trip.json (넘어지기)
7. bump-door.json (문에 부딪히기)
8. lose-memo.json (메모지 잃어버리기)

---

## 작업 5: 검증 스크립트 실행 (필수!)

**모든 파일 생성 완료 후**:

```bash
exec chmod +x {PROJECT_PATH}/qa/scripts/verify_design.sh
exec {PROJECT_PATH}/qa/scripts/verify_design.sh
```

**예상 출력**:
```
🔍 Design Agent 산출물 검증 시작...
표정 SVG 확인... ✅ PASS: 10개
포즈 SVG 확인... ✅ PASS: 5개
시그니처 SVG 확인... ✅ PASS: 3개
애니메이션 JSON 확인... ✅ PASS: 8개
파일 크기 확인... ✅ PASS: 모든 SVG 크기 적절
SVG 내용 검증... ✅ PASS: 모든 SVG viewBox 존재

🎉 Design Agent 검증 완료!
```

**검증 통과하지 못하면**:
- 오류 메시지 확인
- 해당 파일 재작성
- 다시 검증 스크립트 실행
- 통과할 때까지 반복

**검증 실패 시 절대 "완료" 보고하지 마세요!**

---

## 작업 6: 완료 보고서 작성

**검증 스크립트 통과 후에만** 작성:

```markdown
Write {PROJECT_PATH}/design/DESIGN_WEEK1-2_COMPLETE.md

# Week 1-2 Design 완료 보고

## 완료 일시
{CURRENT_DATE_TIME}

## 완료 항목
- ✅ 표정 10종 SVG (검증 완료)
  - normal.svg (1.2KB) ✅
  - happy.svg (1.1KB) ✅
  - confused.svg (1.0KB) ✅
  - embarrassed.svg (1.1KB) ✅
  - proud.svg (1.0KB) ✅
  - crying.svg (1.1KB) ✅
  - sleepy.svg (1.0KB) ✅
  - hungry.svg (1.1KB) ✅
  - excited.svg (1.1KB) ✅
  - tired.svg (1.0KB) ✅

- ✅ 포즈 5종 SVG (검증 완료)
  - standing.svg (1.0KB) ✅
  - walking.svg (1.1KB) ✅
  - eating.svg (1.0KB) ✅
  - dressing.svg (1.0KB) ✅
  - playing.svg (1.0KB) ✅

- ✅ 시그니처 3종 SVG (검증 완료)
  - bandage.svg (0.8KB) ✅
  - memo.svg (0.9KB) ✅
  - hair.svg (0.6KB) ✅

- ✅ 애니메이션 8종 Lottie JSON (검증 완료)
  - walk.json (2.5KB) ✅
  - eat.json (2.3KB) ✅
  - dress.json (2.4KB) ✅
  - spill-water.json (2.1KB) ✅
  - drop-bandage.json (2.0KB) ✅
  - trip.json (2.2KB) ✅
  - bump-door.json (2.1KB) ✅
  - lose-memo.json (2.0KB) ✅

## 검증 결과
```bash
$ qa/scripts/verify_design.sh
🎉 Design Agent 검증 완료!
   - 표정 10개 ✅
   - 포즈 5개 ✅
   - 시그니처 3개 ✅
   - 애니메이션 8개 ✅
   - 파일 크기/내용 검증 ✅
```

## 통계
- SVG 파일: 18개
- Lottie 파일: 8개
- 총 파일: 26개 (+1 완료 보고서)
- 총 용량: ~30KB

## 다음 Agent (Planning) 에게

### 사용 가능한 자산
1. **캐릭터 표정 10종**: 각 표정은 SVG로 제공되며, React Native에서 `react-native-svg`를 통해 `<HeodangCharacter>` 컴포넌트로 사용 가능
2. **캐릭터 포즈 5종**: 다양한 상황에서 사용 가능
3. **애니메이션 8종**: Lottie JSON으로 제공되며, `lottie-react-native`로 재생 가능

### 요청 사항
1. 각 표정에 어울리는 **밥 아이템 20종** 정의
   - 예: hungry 표정 → 김밥, 라면, 피자 등
   - 예: happy 표정 → 케이크, 아이스크림 등
2. 애니메이션을 트리거하는 **액션 정의**
   - 예: 밥 먹기 액션 → eat 애니메이션 재생
   - 예: 옷 입기 액션 → dress 애니메이션 재생
3. 각 표정/애니메이션과 **경험치 획득 연결**

### 파일 위치
- 표정 SVG: `design/character/expressions/*.svg`
- 포즈 SVG: `design/character/poses/*.svg`
- 시그니처 SVG: `design/character/signature/*.svg`
- 애니메이션 JSON: `design/animations/*.json`
- 완료 보고서: `design/DESIGN_WEEK1-2_COMPLETE.md`
```

---

## 작업 7: Context 출력 파일 작성

```markdown
Write {PROJECT_PATH}/context/01_DESIGN_OUTPUT.md

# Design Agent 산출물

## 생성 일시
{CURRENT_DATE_TIME}

## 생성된 파일 (총 26개)

### 표정 10종
- `design/character/expressions/normal.svg` (1.2KB) ✅
- `design/character/expressions/happy.svg` (1.1KB) ✅
- `design/character/expressions/confused.svg` (1.0KB) ✅
- `design/character/expressions/embarrassed.svg` (1.1KB) ✅
- `design/character/expressions/proud.svg` (1.0KB) ✅
- `design/character/expressions/crying.svg` (1.1KB) ✅
- `design/character/expressions/sleepy.svg` (1.0KB) ✅
- `design/character/expressions/hungry.svg` (1.1KB) ✅
- `design/character/expressions/excited.svg` (1.1KB) ✅
- `design/character/expressions/tired.svg` (1.0KB) ✅

### 포즈 5종
- `design/character/poses/standing.svg` (1.0KB) ✅
- `design/character/poses/walking.svg` (1.1KB) ✅
- `design/character/poses/eating.svg` (1.0KB) ✅
- `design/character/poses/dressing.svg` (1.0KB) ✅
- `design/character/poses/playing.svg` (1.0KB) ✅

### 시그니처 3종
- `design/character/signature/bandage.svg` (0.8KB) ✅
- `design/character/signature/memo.svg` (0.9KB) ✅
- `design/character/signature/hair.svg` (0.6KB) ✅

### 애니메이션 8종
- `design/animations/walk.json` (2.5KB) ✅
- `design/animations/eat.json` (2.3KB) ✅
- `design/animations/dress.json` (2.4KB) ✅
- `design/animations/spill-water.json` (2.1KB) ✅
- `design/animations/drop-bandage.json` (2.0KB) ✅
- `design/animations/trip.json` (2.2KB) ✅
- `design/animations/bump-door.json` (2.1KB) ✅
- `design/animations/lose-memo.json` (2.0KB) ✅

## 검증 결과
```bash
$ qa/scripts/verify_design.sh
🎉 Design Agent 검증 완료!
   - 표정 10개 ✅
   - 포즈 5개 ✅
   - 시그니처 3개 ✅
   - 애니메이션 8개 ✅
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

## 완료 기준 체크리스트

작업 완료 전 **반드시** 확인:

- [ ] 표정 SVG 10개 생성 (Write + Read 검증)
- [ ] 포즈 SVG 5개 생성 (Write + Read 검증)
- [ ] 시그니처 SVG 3개 생성 (Write + Read 검증)
- [ ] 애니메이션 JSON 8개 생성 (Write + Read 검증)
- [ ] 모든 SVG 파일 크기 > 500 bytes (exec ls 확인)
- [ ] 모든 SVG에 viewBox 존재 (Read 확인)
- [ ] **검증 스크립트 통과** (`qa/scripts/verify_design.sh`)
- [ ] 완료 보고서 작성 (`design/DESIGN_WEEK1-2_COMPLETE.md`)
- [ ] Context 출력 파일 작성 (`context/01_DESIGN_OUTPUT.md`)

**모든 체크리스트 통과 후에만 "작업 완료" 보고하세요!**

---

## 금지 사항

- ❌ "SVG 60개를 생성했습니다" (실제로 안 만들고 보고만)
- ❌ "시뮬레이션으로 단축했습니다" (절대 금지)
- ❌ 검증 스크립트 실패했는데 완료 보고
- ❌ 파일 크기 < 500bytes인데 다음 단계 진행
- ❌ Read로 확인 안 하고 Write만

**이런 행동은 즉시 작업 중단 사유입니다!**

---

**Design Agent 작업 시작하세요!**

# Design Agent 투입 - Week 1-2

**에이전트**: Design Agent
**기간**: 2026-02-26 ~ 2026-03-12 (2주)
**역할**: 허당이 V2 캐릭터 리디자인 + 애니메이션 + UI 목업 + 디자인 시스템

---

## 작업 지시

Design Agent에게 다음 작업을 할당합니다:

### Task 1: 허당이 캐릭터 리디자인 (3일)
- 찰리와걷기 스타일 반영
- 표정 10종 SVG
- 포즈 5종 SVG
- 시그니처 업그레이드 (밴드/메모지/머리카락 2배)

### Task 2: 애니메이션 제작 (4일)
- 걷기 애니메이션 (5프레임)
- 먹기 애니메이션 (5프레임)
- 입기 애니메이션 (5프레임)
- 실수 애니메이션 5종 (각 3프레임)
- 총 30개 SVG + 30개 Lottie

### Task 3: UI 목업 제작 (3일)
- Figma 화면 5개:
  1. 홈 화면 (만보기 + 캐릭터)
  2. 육성 화면 (밥/옷/놀이)
  3. 일기 화면 (UGC)
  4. 챌린지 화면 (데일리 미션)
  5. 수집 화면 (의상 갤러리)

### Task 4: 디자인 시스템 V6 (3일)
- 색상 팔레트 20개
- 타이포그래피 정의
- 컴포넌트 라이브러리 15개
- 애니메이션 가이드

---

## 산출물 위치

모든 산출물은 `heodang-v2/design/` 하위에 생성:

```
heodang-v2/design/
├── character/
│   ├── expressions/          # 표정 10종 SVG
│   ├── poses/                # 포즈 5종 SVG
│   └── signature/            # 밴드, 메모지, 머리카락
├── animations/
│   ├── walk/                 # 5프레임
│   ├── eat/                  # 5프레임
│   ├── dress/                # 5프레임
│   └── mistakes/             # 5종 × 3프레임
├── ui-mockups/
│   ├── home.png
│   ├── nurture.png
│   ├── diary.png
│   ├── challenge.png
│   └── collection.png
├── design-system/
│   ├── colors.json
│   └── figma-link.md
├── CHARACTER_DESIGN_V2.md
├── ANIMATION_GUIDE.md
├── UI_MOCKUP_GUIDE.md
└── DESIGN_SYSTEM_V6.md
```

---

## QA 평가 기준

**통과 기준**: 50/50점 만점

1. 캐릭터 매력도 (20점)
2. UI 감성 (15점)
3. 색상/타이포 일관성 (10점)
4. 시그니처 완성도 (5점)

---

## 다음 단계

Week 1-2 완료 후:
1. QA Agent 투입하여 평가 실시
2. 50/50점 통과 시 → Week 3-4 Planning Agent 투입
3. 불합격 시 → 피드백 반영하여 재작업

---

**상태**: 준비 완료 ✅
**다음**: Design Agent 스폰 대기

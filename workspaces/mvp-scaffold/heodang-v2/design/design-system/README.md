# 디자인 시스템 V6

허당 V2의 일관된 디자인 언어를 정의합니다.

## 구성 요소

### 1. 색상 팔레트 (`colors.json`)
20개 색상 정의

**Primary (밴드 색상)**
- primary-50: #FFF9E6
- primary-100: #FFECB3
- primary-500: #FFB347 (메인)
- primary-700: #FF9800
- primary-900: #E65100

**Secondary (메모지 색상)**
- secondary-50: #E3F2FD
- secondary-100: #BBDEFB
- secondary-500: #90CAF9 (메인)
- secondary-700: #42A5F5
- secondary-900: #1565C0

**Accent (머리카락 색상)**
- accent-500: #8D6E63 (메인)

**Background**
- bg-white: #FFFFFF
- bg-light: #F5F5F5
- bg-gray: #E0E0E0

**Text**
- text-dark: #212121
- text-medium: #757575
- text-light: #BDBDBD

**Semantic**
- success: #4CAF50
- warning: #FF9800
- error: #F44336
- info: #2196F3

---

### 2. 타이포그래피

**폰트**: Pretendard (또는 Noto Sans KR)

**헤드라인**
- H1: 32px, Bold, line-height 40px
- H2: 24px, Bold, line-height 32px
- H3: 20px, SemiBold, line-height 28px

**바디**
- Body1: 16px, Regular, line-height 24px
- Body2: 14px, Regular, line-height 20px

**캡션**
- Caption: 12px, Regular, line-height 16px

**버튼**
- Button: 16px, SemiBold, line-height 24px

---

### 3. 컴포넌트 라이브러리

**버튼 (3종)**
- Primary: 배경 primary-500, 텍스트 white
- Secondary: 배경 secondary-500, 텍스트 white
- Text: 배경 투명, 텍스트 primary-500

**카드 (3종)**
- Default: 배경 white, 그림자 없음
- Elevated: 배경 white, 그림자 4dp
- Outlined: 배경 white, 테두리 1px

**입력 (3종)**
- TextField: 한 줄 입력
- TextArea: 여러 줄 입력
- Checkbox: 체크박스

**피드백 (3종)**
- Toast: 하단 알림 (3초)
- Modal: 중앙 팝업
- Snackbar: 하단 알림 (액션 버튼)

**네비게이션 (2종)**
- BottomNav: 하단 5개 탭
- TopBar: 상단 타이틀 바

---

### 4. 애니메이션 가이드

**Timing**
- Duration: 200-300ms
- Easing: ease-in-out

**Transition**
- Fade: opacity 0 → 1
- Slide: translateY(20px) → 0
- Scale: scale(0.9) → 1

**Lottie 적용**
- 캐릭터 애니메이션: 60fps
- UI 인터랙션: 30fps

**60fps 최적화**
- CSS transform 사용 (translateX, translateY, scale)
- opacity 애니메이션
- will-change 속성 사용
- requestAnimationFrame 활용

---

## 파일 구조

```
design-system/
├── colors.json              # 색상 코드 JSON
├── typography.json          # 타이포그래피 정의
├── components.fig           # Figma 컴포넌트 라이브러리
└── figma-link.md            # Figma 링크
```

## 작업 진행

- [ ] colors.json
- [ ] typography.json
- [ ] components.fig
- [ ] DESIGN_SYSTEM_V6.md (상세 가이드)
- [ ] ANIMATION_GUIDE.md (애니메이션 가이드)

---

**담당**: Design Agent
**마감**: Day 11-13 (2026-03-07 ~ 2026-03-09)

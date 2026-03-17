# 허당이 인터랙션 설계 스펙
**Planning Agent 산출물**  
**작성일**: 2026-02-22  
**목표**: 터치 이벤트 + 피드백 타이밍 + 에러 처리 정의

---

## 1. 터치 이벤트 정의

### 1.1 기본 터치 이벤트

| 이벤트 | 트리거 | 지속 시간 | 피드백 | 사용 화면 |
|--------|--------|----------|--------|-----------|
| **Tap** | 손가락 떼기 | < 200ms | 스케일 0.95 → 1.0 | 모든 버튼 |
| **Long Press** | 손가락 유지 | > 500ms | 진동 + 메뉴 표시 | 상황 카드 (공유 메뉴) |
| **Swipe** | 좌우 스와이프 | > 50px | 카드 슬라이드 | 상황 카드 전환 |
| **Scroll** | 상하 스크롤 | 연속 | 스크롤 인디케이터 | 히스토리 리스트 |
| **Pinch** | 두 손가락 | - | - | ❌ 사용 안 함 |

### 1.2 터치 이벤트 우선순위

```
1. Long Press (500ms 이상)
2. Swipe (50px 이상 이동)
3. Tap (기본)
```

**충돌 방지 규칙**:
- Long Press 중에는 Swipe 비활성화
- Swipe 시작되면 Tap 취소
- 애니메이션 중에는 모든 터치 비활성화

---

## 2. 화면별 인터랙션 맵

### 2.1 홈 화면 인터랙션

```
┌─────────────────────────────────┐
│ [공유]              [설정]      │ ← Tap: 각각 화면 이동
├─────────────────────────────────┤
│                                 │
│     [허당이 캐릭터]             │ ← Tap: 표정 랜덤 변화 (Easter Egg)
│                                 │
├─────────────────────────────────┤
│  📅 2026년 2월 22일            │ ← Non-interactive
│                                 │
│ ┌─────────────────────────────┐ │
│ │  오늘의 허당 상황           │ │ ← Tap: 상세 화면
│ │                             │ │ ← Long Press: 공유 메뉴
│ │  텍스트 내용...             │ │ ← Swipe Left: 다음 상황
│ │                             │ │ ← Swipe Right: 이전 상황
│ └─────────────────────────────┘ │
│                                 │
│ [😊 공감해] [😂 웃겨] [😤 나도] │ ← Tap: 반응 선택 + 애니메이션
│                                 │
├─────────────────────────────────┤
│ [홈] [히스토리] [설정]          │ ← Tap: 탭 전환
└─────────────────────────────────┘
```

**인터랙션 규칙**:
1. 상황 카드 Tap → 상세 화면 (Modal)
2. 상황 카드 Long Press (500ms) → 공유 메뉴 (Bottom Sheet)
3. 상황 카드 Swipe Left → 다음 상황으로 교체 (애니메이션)
4. 반응 버튼 Tap → 선택 후 애니메이션 → 결과 화면

### 2.2 상황 상세 화면 인터랙션

```
┌─────────────────────────────────┐
│ [X]                             │ ← Tap: 닫기
├─────────────────────────────────┤
│                                 │
│     [허당이 표정]               │ ← Non-interactive
│                                 │
│                                 │
│   상황 텍스트 (큰 폰트)         │ ← Scroll 가능 (긴 텍스트)
│                                 │
│                                 │
│                                 │
│ [😊 공감해] [😂 웃겨] [😤 나도] │ ← Tap: 반응 선택
│                                 │
└─────────────────────────────────┘
```

**인터랙션 규칙**:
1. 닫기 버튼 Tap → 홈 화면 복귀
2. 배경 Swipe Down → 닫기 (iOS 모달 패턴)
3. 반응 버튼 Tap → 애니메이션 → 결과 화면

### 2.3 반응 결과 화면 인터랙션

```
┌─────────────────────────────────┐
│                                 │
│     [허당이 반응 애니메이션]    │ ← 0.5초 자동 재생
│                                 │
│                                 │
│   "공감해 선택!"                │
│                                 │
│                                 │
│   [공유하기]  [다음 상황]       │ ← Tap: 각각 행동
│                                 │
│   [홈으로]                      │ ← Tap: 홈 화면
└─────────────────────────────────┘
```

**인터랙션 규칙**:
1. 애니메이션 재생 중 터치 비활성화
2. 애니메이션 완료 후 버튼 활성화
3. Swipe Left → 다음 상황 (바로가기)

### 2.4 히스토리 화면 인터랙션

```
┌─────────────────────────────────┐
│ [전체] [공감해] [웃겨] [나도]   │ ← Tap: 필터 변경
├─────────────────────────────────┤
│                                 │
│ 📅 2026-02-22                   │
│ ┌─────────────────────────────┐ │
│ │ 상황 카드 1                 │ │ ← Tap: 상세 화면
│ │ 반응: 😊                   │ │ ← Swipe Left: 삭제 (옵션)
│ └─────────────────────────────┘ │
│                                 │
│ ┌─────────────────────────────┐ │
│ │ 상황 카드 2                 │ │
│ │ 반응: 😂                   │ │
│ └─────────────────────────────┘ │
│                                 │
│        (Scroll...)              │ ← Scroll: 리스트 탐색
│                                 │
└─────────────────────────────────┘
```

**인터랙션 규칙**:
1. 필터 버튼 Tap → 즉시 필터 적용 (애니메이션)
2. 카드 Tap → 상세 화면
3. 카드 Swipe Left → 삭제 확인 (선택 기능)
4. Pull to Refresh → 새 상황 확인

### 2.5 공유 옵션 시트 인터랙션

```
┌─────────────────────────────────┐
│                                 │
│     (배경 Dim 50%)              │ ← Tap: 시트 닫기
│                                 │
├─────────────────────────────────┤
│ ┌─────────────────────────────┐ │
│ │ 공유하기                    │ │ ← Handle (Swipe Down 가능)
│ ├─────────────────────────────┤ │
│ │ 📷 스크린샷 저장            │ │ ← Tap: 스크린샷 저장
│ │ 🔗 링크 복사                │ │ ← Tap: URL 복사
│ │ 💬 카톡 공유                │ │ ← Tap: 카톡 공유 시트
│ │ 📸 인스타 공유              │ │ ← Tap: 인스타 공유
│ │                             │ │
│ │ [취소]                      │ │ ← Tap: 시트 닫기
│ └─────────────────────────────┘ │
└─────────────────────────────────┘
```

**인터랙션 규칙**:
1. 배경 Tap → 시트 닫기
2. Handle Swipe Down → 시트 닫기
3. 옵션 Tap → 실행 후 시트 자동 닫기

---

## 3. 피드백 타이밍 스펙

### 3.1 터치 피드백 타임라인

```
[사용자 터치 시작]
    ↓
  0ms: onTouchStart → scale(0.95) + opacity(0.8)
    ↓
100ms: onTouchEnd → scale(1.0) + opacity(1.0)
    ↓
100ms: 터치 효과 완료
    ↓
    (이후 화면 전환 또는 애니메이션)
```

### 3.2 애니메이션 타이밍

| 애니메이션 | 지속 시간 | 타이밍 함수 | 사용 위치 |
|-----------|----------|------------|-----------|
| **버튼 Tap** | 100ms | ease-out | 모든 버튼 |
| **화면 전환** | 300ms | ease-in-out | Modal 열기/닫기 |
| **카드 스와이프** | 250ms | cubic-bezier(0.4, 0, 0.2, 1) | 상황 카드 교체 |
| **허당이 표정 변화** | 500ms | ease-in-out | 반응 결과 |
| **Bottom Sheet** | 200ms | ease-out | 공유 시트 |
| **Fade In/Out** | 150ms | linear | 오버레이 |

### 3.3 진동 피드백 (Haptic Feedback)

| 이벤트 | 진동 강도 | 플랫폼 |
|--------|----------|--------|
| 버튼 Tap | Light | iOS/Android |
| 반응 선택 | Medium | iOS/Android |
| 오류 발생 | Heavy | iOS/Android |
| Long Press | Medium | iOS/Android |
| 스와이프 완료 | Light | iOS만 |

**구현**:
```typescript
// iOS
import { impactAsync, ImpactFeedbackStyle } from 'expo-haptics';

// Light: ImpactFeedbackStyle.Light
// Medium: ImpactFeedbackStyle.Medium
// Heavy: ImpactFeedbackStyle.Heavy

// Android
import { Vibration } from 'react-native';

// Light: 10ms
// Medium: 20ms
// Heavy: 50ms
```

---

## 4. 터치 영역 상세 스펙

### 4.1 반응 버튼 (최우선 터치 영역)

```typescript
const ReactionButton = {
  // 버튼 크기
  width: 100,
  height: 48,
  borderRadius: 24, // 완전 둥근 모서리
  
  // 간격
  gap: 12, // 버튼 간 간격
  marginBottom: 120, // Safe Area 고려
  
  // 터치 영역 확장
  hitSlop: {
    top: 8,
    bottom: 8,
    left: 8,
    right: 8,
  },
  
  // 애니메이션
  pressAnimation: {
    scale: 0.95,
    duration: 100,
  },
};
```

**배치**:
```
┌─────────────────────────────────┐
│                                 │
│          (상황 카드)            │
│                                 │
│                                 │
│                                 │
│  ┌────┐  ┌────┐  ┌────┐       │
│  │😊  │  │😂  │  │😤  │       │ ← 버튼 3개
│  │공감│  │웃겨│  │나도│       │
│  └────┘  └────┘  └────┘       │
│   ↕12px   ↕12px                │ ← 간격
│                                 │
│  ↕ 120px (Safe Area)           │
└─────────────────────────────────┘
```

### 4.2 상황 카드 (스와이프 영역)

```typescript
const SituationCard = {
  // 크기
  width: '90%', // 화면의 90%
  minHeight: 300,
  maxHeight: 400,
  padding: 24,
  
  // 터치 영역
  touchable: true,
  activeOpacity: 0.9, // Tap 시
  
  // 스와이프 설정
  swipeThreshold: 50, // 50px 이상 이동 시 스와이프 인식
  swipeVelocity: 0.3, // 속도 임계값
  
  // Long Press
  longPressDelay: 500, // 500ms 유지 시 Long Press
};
```

### 4.3 네비게이션 탭 (하단 고정)

```typescript
const NavigationTab = {
  // 크기
  height: 60,
  width: '100%',
  
  // 각 탭 버튼
  tabButton: {
    width: '33.33%', // 3등분
    height: 60,
    hitSlop: {
      top: 10,
      bottom: 0,
      left: 5,
      right: 5,
    },
  },
  
  // Safe Area
  paddingBottom: 34, // iOS Home Indicator
};
```

### 4.4 허당이 캐릭터 (Easter Egg)

```typescript
const HeroDangCharacter = {
  // 크기
  width: 200,
  height: 200,
  
  // Easter Egg: 5번 연속 탭 시 특별 표정
  tapCount: 0,
  tapTimeout: 500, // 500ms 내 탭해야 카운트
  easterEggThreshold: 5,
  
  // 터치 영역 (캐릭터 영역만)
  touchable: true,
  hitSlop: {
    top: 20,
    bottom: 20,
    left: 20,
    right: 20,
  },
};
```

---

## 5. 에러 처리 인터랙션

### 5.1 네트워크 오류 화면

```
┌─────────────────────────────────┐
│                                 │
│     [허당이 당황 표정 😱]       │
│                                 │
│   인터넷 연결이 필요해요!       │
│                                 │
│   [다시 시도]                   │ ← Tap: 재시도
│   [오프라인 모드]               │ ← Tap: 캐시 데이터 보기
│                                 │
└─────────────────────────────────┘
```

**인터랙션**:
1. 자동 재시도 (3초 후 1회)
2. 재시도 버튼 Tap → 즉시 재시도
3. 오프라인 모드 Tap → 캐시된 상황 보기

**피드백**:
- 재시도 중: 버튼 비활성화 + 로딩 스피너
- 성공: 홈 화면으로 Fade In
- 실패: 진동 피드백 + 오류 메시지

### 5.2 데이터 로딩 실패

```
[로딩 중...]
    ↓ (3초 초과)
[오류 화면]
    ↓
[재시도] ← Tap
    ↓
[성공] → 홈 화면
[실패] → Fallback 상황 표시
```

**Fallback 상황**:
- 캐시된 이전 상황 보여주기
- "새 상황을 불러올 수 없어요" 배너
- 히스토리 화면으로 유도

### 5.3 애니메이션 실패 (저사양 기기)

**감지 방법**:
- FPS < 30: 애니메이션 축소
- FPS < 15: 애니메이션 끄기

**Fallback 인터랙션**:
- 애니메이션 없이 즉시 결과 표시
- 설정에서 "애니메이션 끄기" 권장 (Toast)

---

## 6. 제스처 충돌 방지

### 6.1 충돌 시나리오

**시나리오 1**: 상황 카드 Tap vs Swipe
```
1. 사용자 터치 시작
2. 50ms 대기
3. 이동 거리 > 10px → Swipe 모드
4. 이동 거리 < 10px → Tap 모드
```

**시나리오 2**: Long Press vs Scroll
```
1. 사용자 터치 시작
2. 500ms 대기 중 이동 > 5px → Scroll 모드 (Long Press 취소)
3. 500ms 대기 중 이동 < 5px → Long Press 트리거
```

**시나리오 3**: 애니메이션 중 터치
```
1. 애니메이션 시작
2. 모든 터치 이벤트 비활성화
3. 애니메이션 완료 후 활성화
```

### 6.2 구현 예시

```typescript
const useTouchGesture = () => {
  const [touchState, setTouchState] = useState<'idle' | 'tap' | 'swipe' | 'longpress'>('idle');
  const touchStart = useRef({ x: 0, y: 0, time: 0 });
  
  const onTouchStart = (e) => {
    touchStart.current = {
      x: e.nativeEvent.pageX,
      y: e.nativeEvent.pageY,
      time: Date.now(),
    };
    
    // Long Press 타이머 시작
    longPressTimer.current = setTimeout(() => {
      const moved = Math.abs(touchStart.current.x - currentX) + Math.abs(touchStart.current.y - currentY);
      if (moved < 5) {
        setTouchState('longpress');
        onLongPress();
      }
    }, 500);
  };
  
  const onTouchMove = (e) => {
    const dx = e.nativeEvent.pageX - touchStart.current.x;
    const dy = e.nativeEvent.pageY - touchStart.current.y;
    const moved = Math.abs(dx) + Math.abs(dy);
    
    // 이동 거리로 제스처 판별
    if (moved > 10) {
      clearTimeout(longPressTimer.current);
      
      if (Math.abs(dx) > Math.abs(dy)) {
        setTouchState('swipe');
      } else {
        setTouchState('scroll');
      }
    }
  };
  
  const onTouchEnd = (e) => {
    clearTimeout(longPressTimer.current);
    
    if (touchState === 'idle') {
      setTouchState('tap');
      onTap();
    }
    
    setTouchState('idle');
  };
  
  return { onTouchStart, onTouchMove, onTouchEnd };
};
```

---

## 7. 성능 최적화

### 7.1 터치 이벤트 최적화

**Throttle & Debounce**:
```typescript
// Swipe 이벤트: Throttle (16ms = 60fps)
const onSwipe = throttle((direction) => {
  // 스와이프 처리
}, 16);

// 검색 입력: Debounce (300ms)
const onSearch = debounce((query) => {
  // 검색 처리
}, 300);
```

**Passive Event Listener**:
```typescript
// Scroll 이벤트
window.addEventListener('scroll', onScroll, { passive: true });
```

### 7.2 애니메이션 최적화

**GPU 가속**:
```css
.button {
  /* ✅ GPU 가속 */
  transform: translateZ(0);
  will-change: transform, opacity;
}

/* ❌ CPU 렌더링 */
.button-bad {
  width: 100px; /* 애니메이션 X */
  left: 0; /* 애니메이션 X */
}
```

**requestAnimationFrame**:
```typescript
const animate = () => {
  requestAnimationFrame(() => {
    // 애니메이션 로직
  });
};
```

---

## 8. 플랫폼별 차이점

### 8.1 iOS vs Android

| 항목 | iOS | Android |
|------|-----|---------|
| **Back 제스처** | Swipe Right (화면 끝) | Back 버튼 |
| **Long Press 시간** | 500ms | 500ms |
| **Swipe 임계값** | 50px | 50px |
| **진동 피드백** | Haptic Engine | Vibration API |
| **Modal 닫기** | Swipe Down | Back 버튼 |
| **Pull to Refresh** | 지원 | 지원 |

### 8.2 플랫폼별 조정

**iOS**:
- Safe Area Insets 적용 (노치/홈 인디케이터)
- Swipe Back 제스처 유지
- Haptic Feedback 적극 활용

**Android**:
- Back 버튼 처리 (Modal 닫기)
- Material Design 가이드 준수
- 상태바 색상 조정

---

## 9. 접근성 인터랙션

### 9.1 VoiceOver / TalkBack

**버튼 레이블**:
```typescript
<TouchableOpacity
  accessible={true}
  accessibilityLabel="공감해 반응 선택"
  accessibilityHint="허당이가 공감 표정으로 반응합니다"
  accessibilityRole="button"
>
  <Text>😊 공감해</Text>
</TouchableOpacity>
```

**상황 카드**:
```typescript
<View
  accessible={true}
  accessibilityLabel={`오늘의 허당 상황: ${situation.content}`}
  accessibilityHint="탭하면 상세 화면으로 이동합니다"
  accessibilityRole="button"
>
  {/* 카드 내용 */}
</View>
```

### 9.2 키보드 네비게이션 (선택)

- Tab 키로 버튼 간 이동
- Enter 키로 버튼 활성화
- Esc 키로 Modal 닫기

---

## 10. Design Agent 전달 사항

### ✅ 필수 구현 요청

1. **모든 버튼**:
   - 최소 크기 44×44px
   - Tap 피드백: scale(0.95) 100ms
   - 진동 피드백 Light

2. **상황 카드**:
   - Tap: 상세 화면
   - Long Press (500ms): 공유 메뉴
   - Swipe: 다음/이전 상황
   - 제스처 충돌 방지 로직

3. **애니메이션**:
   - 모든 전환 300ms 이내
   - GPU 가속 (transform, opacity)
   - 저사양 기기 Fallback

4. **터치 영역**:
   - 반응 버튼 간격 12px
   - Safe Area 적용
   - 한 손 엄지 도달 가능

### 🔍 검증 요청

- [ ] 터치 영역 44×44px 이상인가?
- [ ] 제스처 충돌 없는가?
- [ ] 애니메이션 자연스러운가?
- [ ] 진동 피드백 적절한가?
- [ ] 에러 처리 명확한가?

---

**Planning Agent**  
**작성 완료**: 2026-02-22 14:00  
**다음 단계**: Design Agent 와이어프레임 작성

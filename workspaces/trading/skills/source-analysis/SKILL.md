---
name: source-analysis
description: 리얼 봇(live_trader_v4.py) 로직 수정 시 연관 코드 분석 및 영향도 파악. VPS 봇, 라이브 트레이더, live_trader 코드 변경 전 반드시 사용. 수정할 함수/변수/패턴과 연관된 모든 코드를 찾아 함께 수정.
---

# Source Analysis Skill

리얼 봇 로직 수정 전 연관 코드를 분석하여 누락 없이 함께 수정.

## 사용 시점

- live_trader_v4.py 수정 전
- src/strategies/*.py 수정 전
- /Volumes/trading/*.py 수정 전
- 익절/청산/트레일링 로직 변경 시

## 분석 프로세스

### 1. 수정 대상 파악

```bash
# 수정할 함수/변수/패턴 정의
TARGET="close_position\|trailing_sl\|tp_"
```

### 2. 연관 코드 검색

```bash
# 스크립트 실행
python skills/source-analysis/scripts/analyze_impact.py "패턴" /Volumes/trading/live_trader_v4.py
```

또는 직접 grep:

```bash
grep -n "패턴" /Volumes/trading/live_trader_v4.py
grep -n "패턴" /Volumes/trading/src/strategies/*.py
```

### 3. 검색 결과 분석

**필수 확인 항목:**

| 수정 대상 | 확인 필요 |
|----------|----------|
| Long 로직 | Short도 동일하게 수정? |
| L1 로직 | L2~L6도 동일하게 수정? |
| 익절 조건 | 청산 방식 (전체/개별) 확인 |
| 비교 연산자 | 방향별 의미 확인 (>=, <=) |
| close_position() | 전체 청산 vs 개별 청산 |

### 4. 함께 수정

- 발견된 **모든 연관 코드** 함께 수정
- 하나만 수정하고 끝내지 않기

## 실수 사례 (2/23)

```
문제: L3 익절 시 close_position() 호출 → 전체 청산
원인: L1~L5 모두 close_position() 사용 중인데 L3만 수정
해결: grep으로 모든 close_position() 찾아서 레벨별로 개별 청산 적용
```

```
문제: Short 트레일링 조건 >= (손실 청산)
원인: Long만 확인하고 Short는 확인 안 함
해결: grep "trailing_sl"로 Long/Short 둘 다 찾아서 수정
```

## 보고 형식

분석 완료 후 반드시 보고:

```
## 영향도 분석 결과

### 검색 패턴
- `패턴명`

### 발견된 연관 코드
| 라인 | 코드 | 수정 필요 |
|------|------|----------|
| 123 | ... | ✅/❌ |

### 수정 계획
- 라인 123: (변경 내용)
- 라인 456: (변경 내용)
```

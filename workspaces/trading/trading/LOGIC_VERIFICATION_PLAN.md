# 트레이딩 전략 로직 검증 계획서
> 작성일: 2026-02-16
> 목적: 지침(STRATEGY_CHECKLIST.md) vs 구현 코드 완전 일치 검증

---

## 1. 검증 대상 전략

| # | 전략 | 파일 | 상태 |
|---|------|------|------|
| 1 | **KTR v16** | `ktr_strategy.py` | 검증 완료 |
| 2 | **W/M 패턴** | `wm_strategy.py` | 검증 완료 |
| 3 | **Live Trader** | `live_trader_v4.py` | 검증 필요 |

---

## 2. KTR v16 전략 검증

### 2.1 단계별 로직 검증

| # | 지침 항목 | 검증 방법 | 결과 |
|---|----------|----------|------|
| 1 | 봉마감 시점 체크 | `is_tf_close()` 함수 확인 | ✅ |
| 2 | 완성 캔들 기준 | `df.iloc[-2]` 사용 확인 | ✅ |
| 3 | BB1 설정 (20,2,close) | rolling(20) + 2*std 확인 | ✅ |
| 4 | BB2 설정 (4,4,open) | rolling(4) + 4*std, open 확인 | ✅ |
| 5 | SR 탐색 (피봇) | 5봉 기준 피봇 탐색 확인 | ✅ |
| 6 | SR 허용오차 0.5% | `close * 0.005` 확인 | ✅ |
| 7 | 추세 (MA20 방향+위치) | ma > prev_ma and price > ma 확인 | ✅ |
| 8 | 3조건 방향 일치 | `bb_dir == sr_dir == trend_dir` 확인 | ✅ |
| 9 | 6구간 분할 | `num_levels = 6` 확인 | ✅ |
| 10 | 변동폭 스킵 | `start_level = 3 if ktr > ktr_long` 확인 | ✅ |
| 11 | 손절 6.5*KTR | `sl_distance = 6.5 * ktr` 확인 | ✅ |
| 12 | TP 유효성 검사 | Long: TP > entry, Short: TP < entry 확인 | ✅ |

### 2.2 발견된 불일치 및 수정

| # | 불일치 내용 | 수정 전 | 수정 후 | 상태 |
|---|------------|---------|---------|------|
| 1 | 봉마감 체크 없음 | 매 60초 체크 | `is_tf_close()` 추가 | ✅ 완료 |
| 2 | 형성중 캔들 체크 | `df.iloc[-1]` | `df.iloc[-2]` | ✅ 완료 |
| 3 | BB값 시점 불일치 | `bb.iloc[-1]` | `bb.iloc[-2]` | ✅ 완료 |

### 2.3 테스트 결과

```bash
# 과거 시그널 검증
python diagnose_signals.py -s BTCUSD --history 30

# 결과
🎯 BTCUSD H1: 과거 30봉 중 3개 시그널 발견!
```

**테스트 통과** ✅

---

## 3. W/M 패턴 전략 검증

### 3.1 단계별 로직 검증

| # | 지침 항목 | 검증 방법 | 결과 |
|---|----------|----------|------|
| 1 | M5 봉마감 시점 체크 | `is_m5_close()` 함수 확인 | ✅ |
| 2 | 완성 캔들 기준 | `df.iloc[-2]` 사용 확인 | ✅ |
| 3 | 장초반 2시간 제한 | `session_early_minutes = 120` 확인 | ✅ |
| 4 | BB1 터치 (20,2,close) | rolling(20) + 2*std 확인 | ✅ |
| 5 | BB2 터치 (4,4,open) | rolling(4) + 4*std 확인 | ✅ |
| 6 | 캔들패턴 (망치/도지) | `is_reversal_candle()` 확인 | ✅ |
| 7 | W패턴 검증 | 첫저점-반등-두번째저점 로직 확인 | ✅ |
| 8 | 손익비 0.8 이상 | `reward / risk < 0.8` 체크 확인 | ✅ |
| 9 | 단일 진입 | `get_entries()` level=1만 반환 확인 | ✅ |
| 10 | TP = MA60 | `tp_levels.get('ma60')` 확인 | ✅ |

### 3.2 발견된 불일치 및 수정

| # | 불일치 내용 | 수정 전 | 수정 후 | 상태 |
|---|------------|---------|---------|------|
| 1 | M5 봉마감 체크 없음 | 매번 체크 | `is_m5_close()` 추가 | ✅ 완료 |
| 2 | 형성중 캔들 체크 | `df.iloc[-1]` | `df.iloc[-2]` | ✅ 완료 |
| 3 | BB값 시점 불일치 | `bb.iloc[-1]` | `bb.iloc[-2]` | ✅ 완료 |
| 4 | TP 레벨 시점 | `ma60.iloc[-1]` | `ma60.iloc[-2]` | ✅ 완료 |

### 3.3 테스트

W/M 전략은 장초반 2시간만 활성 → 실시간 테스트 필요

---

## 4. Live Trader 검증

### 4.1 단계별 로직 검증

| # | 지침 항목 | 검증 방법 | 결과 |
|---|----------|----------|------|
| 1 | L1 익절 | `"_L1" in comment` → `tp_bb` | ⚠️ 확인필요 |
| 2 | L2 익절 (MA120) | `_get_ma(symbol, tf, 120)` | ✅ |
| 3 | L3 익절 (MA200) | `_get_ma(symbol, tf, 200)` | ✅ |
| 4 | L4 익절 (피봇) | `_get_pivot_levels()` | ✅ |
| 5 | TP 유효성 (MA > entry) | `ma120 > entry_price` 조건 | ✅ |
| 6 | 트레일링 50% | `trailing_lock = 0.5` | ✅ |
| 7 | 트레일링 전체 레벨 | L1~L6 모두 적용 | ✅ |
| 8 | 봉마감 시 트레일링 | `is_tf_close()` 체크 | ✅ |
| 9 | 레벨 체크 정확도 | `"_L1"` (L10 오탐 방지) | ✅ |
| 10 | 경제지표 회피 | `check_economic_events()` | ✅ |

### 4.2 문서-코드 불일치 (정리 필요)

| 레벨 | 문서 (STRATEGY_CHECKLIST.md) | 코드 (live_trader_v4.py) | 결정 필요 |
|------|------------------------------|--------------------------|----------|
| L1 | MA60 | BB (tp_bb) | **문서가 맞음** → 코드 수정? |
| L3 | BB 상단/하단 | MA200 | **코드가 맞음** → 문서 수정? |

### 4.3 Breakeven 로직 확인

| 항목 | 지침 | 구현 상태 |
|------|------|----------|
| L5 체결 감지 | comment에서 `_L5` 확인 | ⚠️ 명시적 구현 없음 |
| 평균가 계산 | 체결 레벨 가중평균 | ⚠️ 명시적 구현 없음 |
| 0.2% 도달 시 청산 | L1~L5 청산, L6 유지 | ⚠️ 명시적 구현 없음 |

**→ Breakeven 로직 구현 필요 여부 결정 필요**

---

## 5. 수정 사항 요약

### 5.1 완료된 수정

| # | 파일 | 수정 내용 | 완료일 |
|---|------|----------|--------|
| 1 | `ktr_strategy.py` | 봉마감 체크 + 완성 캔들 | 2026-02-16 |
| 2 | `ktr_strategy.py` | `is_tf_close()` 추가 | 2026-02-16 |
| 3 | `ktr_strategy.py` | `should_check_tf()` 추가 | 2026-02-16 |
| 4 | `wm_strategy.py` | 봉마감 체크 + 완성 캔들 | 2026-02-16 |
| 5 | `wm_strategy.py` | `is_m5_close()` 추가 | 2026-02-16 |
| 6 | `wm_strategy.py` | `should_check()` 추가 | 2026-02-16 |
| 7 | `diagnose_signals.py` | 완성 캔들 기준 + 과거 검증 | 2026-02-16 |

### 5.2 보류/확인 필요

| # | 파일 | 항목 | 상태 |
|---|------|------|------|
| 1 | `live_trader_v4.py` | L1 익절 (MA60 vs BB) | 확인 필요 |
| 2 | `live_trader_v4.py` | Breakeven 로직 | 구현 여부 결정 |
| 3 | `STRATEGY_CHECKLIST.md` | L3 익절 (BB vs MA200) | 문서 수정 필요 |

---

## 6. 최종 배포 파일

### 6.1 수정 완료 파일 (즉시 배포)

```
src/strategies/ktr_strategy.py    ✅ 배포됨
src/strategies/wm_strategy.py     ✅ 배포됨
diagnose_signals.py               ✅ 배포됨
```

### 6.2 변경 없음 (기존 유지)

```
live_trader_v4.py                 변경 없음
src/strategies/base.py            변경 없음
src/strategies/manager.py         변경 없음
```

### 6.3 배포 후 조치

```bash
# 1. 봇 재시작
python live_trader_v4.py

# 2. 시그널 모니터링
python diagnose_signals.py --history 20

# 3. 로그 확인
tail -f bot.log
```

---

## 7. 검증 완료 체크리스트

- [x] KTR v16 봉마감 체크 수정
- [x] KTR v16 완성 캔들 기준 수정
- [x] W/M 봉마감 체크 수정
- [x] W/M 완성 캔들 기준 수정
- [x] 진단 스크립트 수정
- [x] 과거 시그널 검증 기능 추가
- [x] 윈도우 배포 완료
- [ ] L1 익절 기준 확정 (MA60 vs BB)
- [ ] Breakeven 구현 여부 결정
- [ ] 문서 업데이트 (L3 익절)

---

## 8. 결론

**핵심 버그 (봉마감 체크) 수정 완료**

- KTR 전략: ✅ 수정됨
- W/M 전략: ✅ 수정됨
- Live Trader: 기존 유지 (전략에서 체크)

**남은 작업:**
1. L1 익절 기준 확정
2. Breakeven 로직 구현 여부 결정
3. STRATEGY_CHECKLIST.md 문서 정리

> 검증 완료: 2026-02-16 11:15 KST
